import json
import logging
from typing import Callable

import jwt
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry import trace
from starlette.middleware.base import BaseHTTPMiddleware

from environment import environment
from services.auth_service import auth_service

logger = logging.getLogger(__name__)


class AuthMiddleware(BaseHTTPMiddleware):
    """Middleware for validating authentication tokens and adding user context."""

    UNAUTHENTICATED_ROUTES = {
        "/health",
        "/health/database",
        "/health/users",
        "/health/mysql",
        "/health/mysql/test",
        "/health/test/users",
        "/health/debug/mysql-config",
        "/health/debug/mysql-raw-query",
        "/health/debug/mysql-tables",
        "/health/debug/mysql-connection",
        "/health/debug/mysql-azure-requirements",
        "/docs",
        "/redoc",
        "/openapi.json",
    }

    UNAUTHENTICATED_PATTERNS = [
        # Allow PATCH requests to train-model callback endpoint (called by assistant-builder service)
        ("PATCH", "/registry/simple-assistant/", "/train-model"),
        # Greeting images are served publicly (UUID filenames prevent guessing)
        ("GET", "/registry/greeting-images/", ""),
    ]

    def _is_unauthenticated_pattern(self, method: str, path: str) -> bool:
        """Check if the request matches an unauthenticated pattern."""
        for allowed_method, prefix, suffix in self.UNAUTHENTICATED_PATTERNS:
            if method == allowed_method and path.startswith(prefix) and path.endswith(suffix):
                return True
        return False

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request and validate authentication if required."""
        request_path = request.url.path
        normalized_path = request_path
        if request_path.startswith("/backend/"):
            normalized_path = request_path[len("/backend") :]

        # Skip authentication for unauthenticated routes
        # This allows public access to health checks and API documentation
        if normalized_path in self.UNAUTHENTICATED_ROUTES:
            return await call_next(request)
        
        # Skip authentication for dynamic unauthenticated patterns
        if self._is_unauthenticated_pattern(request.method, normalized_path):
            return await call_next(request)

        # Skip authentication for CORS preflight requests
        if request.method == "OPTIONS":
            return await call_next(request)

        authorization = request.headers.get("Authorization")
        if not authorization:
            return Response(
                content=json.dumps({"detail": "Authorization header missing"}),
                status_code=401,
                media_type="application/json",
            )

        try:
            user_info = await auth_service.validate_token(authorization)
        except HTTPException as exc:
            return Response(
                content=json.dumps({"detail": exc.detail}),
                status_code=exc.status_code,
                media_type="application/json",
            )
        except (jwt.ExpiredSignatureError, jwt.InvalidTokenError, ValueError) as exc:
            logger.warning("Authentication error: %s", str(exc))
            return Response(
                content=json.dumps({"detail": "Authentication failed"}),
                status_code=401,
                media_type="application/json",
            )

        # Here we pass the user to the request state
        request.state.user = user_info
        # Store the raw token for OBO flow scenarios (e.g., SharePoint access)
        # Extract the bearer token from "Bearer <token>"
        token = authorization.split(" ")[1] if " " in authorization else authorization
        request.state.user_token = token
        logger.debug("Authenticated user: %s", user_info.get("email", "unknown"))
        return await call_next(request)


class UserContextMiddleware(BaseHTTPMiddleware):
    """Middleware for adding user context to traces and logging requests."""

    async def dispatch(self, request: Request, call_next):
        # Get the current span created by FastAPIInstrumentor
        current_span = trace.get_current_span()
        user_email = "unauthenticated"

        # Add user context from request state if available (set by AuthMiddleware)
        if (
            hasattr(request.state, "user")
            and request.state.user
            and request.state.user.get("user_id")
        ):
            user_email = request.state.user.get("email") or "unknown"
            user_id = request.state.user.get("user_id") or "unknown"
        else:
            user_email = "unauthenticated"
            user_id = "unknown"

            # Add user attributes to the current span
            # Ensure we never pass None values to span attributes
            if current_span.is_recording():
                current_span.set_attribute("user", user_email)
                current_span.set_attribute("user_id", user_id)

        # Log the request with user context
        logger.info(
            "Request: %s %s - User: %s",
            request.method,
            request.url.path,
            user_email,
        )

        response = await call_next(request)

        # Log the response
        logger.info(
            "Response: %s for %s %s",
            response.status_code,
            request.method,
            request.url.path,
        )

        return response


def setup_middleware(app: FastAPI) -> None:
    """Setup middleware for the FastAPI application."""
    app.add_middleware(
        CORSMiddleware,
        allow_origins=environment.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(AuthMiddleware)
    app.add_middleware(UserContextMiddleware)


def get_user_id(request: Request) -> str:
    """Extract the user ID from the request state."""
    user_id = request.state.user.get("user_id")
    if not user_id:
        raise ValueError("User ID not found in request state")
    return user_id


def get_user_email(request: Request) -> str:
    """Extract the user email from the request state."""
    user_email = request.state.user.get("email")
    if not user_email:
        raise ValueError("User email not found in request state")
    return user_email


def get_user_name(request: Request) -> str:
    """Extract the user name from the request state."""
    user_email = get_user_email(request)
    user_name = (
        request.state.user.get("name")
        or request.state.user.get("preferred_username")
        or user_email.split("@")[0]
    )
    if not user_name:
        raise ValueError("User name not found in request state")
    return user_name


def get_user_info(request: Request) -> tuple[str, str, str]:
    """Return a dictionary of user information from the request.

    Keys:
      - user_id: Unique identifier of the user
      - email: Email address of the user
      - name: Display name derived from 'name', 'preferred_username', or email local-part
    """
    if not hasattr(request.state, "user") or not request.state.user:
        raise ValueError("User information not found in request state")

    user = request.state.user
    user_id = user.get("user_id")
    email = user.get("email")
    name = (
        user.get("name")
        or user.get("preferred_username")
        or (email.split("@")[0] if email else None)
    )

    if not user_id:
        raise ValueError("User ID not found in request state")
    if not email:
        raise ValueError("User email not found in request state")
    if not name:
        raise ValueError("User name not found in request state")

    return user_id, email, name


def get_user_token(request: Request) -> str:
    """Extract the user's bearer token from the request state.

    This token can be used for On-Behalf-Of (OBO) flows to access
    other Microsoft services like SharePoint.

    Returns:
        The raw bearer token (without "Bearer " prefix)
    """
    if not hasattr(request.state, "user_token"):
        raise ValueError("User token not found in request state")

    token = request.state.user_token
    if not token:
        raise ValueError("User token is empty in request state")

    return token


def get_user_roles(request: Request) -> list[str]:
    """Extract user roles from the request state."""
    if not hasattr(request.state, "user") or not request.state.user:
        return []
    return request.state.user.get("roles", [])


def is_admin(request: Request) -> bool:
    """Check if the current user has admin role.
    
    Dynamically checks if any role in the token contains "admin" (case-insensitive).
    This works with various admin role naming conventions (e.g., Rafeeq_admins, 
    Rafeeq.Admin, etc.) without hardcoding specific role names.
    """
    roles = get_user_roles(request)
    # Check if any role contains "admin" (case-insensitive)
    return any("admin" in role.lower() for role in roles)


def require_admin(request: Request) -> None:
    """Require admin role for the current request."""
    if not is_admin(request):
        raise HTTPException(
            status_code=403, detail="Admin role required to access this resource"
        )


def is_developer(request: Request) -> bool:
    """Check if the current user has developer role.
    
    Checks if any role in the token contains "Rafeeq.Developer" or admin role.
    Admins also have developer privileges.
    """
    if is_admin(request):
        return True
    roles = get_user_roles(request)
    return any("Rafeeq.Developer" in role for role in roles)


def require_developer(request: Request) -> None:
    """Require developer role for the current request."""
    if not is_developer(request):
        raise HTTPException(
            status_code=403, detail="Developer role required to access this resource"
        )
