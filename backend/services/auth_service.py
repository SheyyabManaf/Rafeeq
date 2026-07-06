import logging
from typing import Dict, Any

import jwt
from environment import environment
from fastapi import HTTPException
from jwt import PyJWKClient

logger = logging.getLogger(__name__)


class AuthService:
    """Auth service for validating of JWT and passing user information."""

    def __init__(self):
        self.tenant_id = environment.TENANT_ID
        self.client_id = environment.CLIENT_ID
        self.azure_issuer = environment.AZURE_ISSUER

        # Check if auth is available
        self.auth_available = bool(self.tenant_id and self.client_id and self.azure_issuer)
        if not self.auth_available and not environment.AUTH_DISABLED:
            logger.warning("Azure AD authentication is not available due to missing environment variables. "
                           "Set AUTH_DISABLED=true to disable authentication checks.")

        # Initialize JWKS client for signature verification
        if self.auth_available:
            # Microsoft's JWKS endpoint for token signature verification
            self.jwks_uri = f"https://login.microsoftonline.com/{self.tenant_id}/discovery/v2.0/keys"
            self.jwks_client = PyJWKClient(
                self.jwks_uri,
                cache_keys=True,
                max_cached_keys=16,
                cache_jwk_set=True,
                lifespan=3600  # Cache keys for 1 hour
            )
            logger.info(f"Initialized JWKS client with URI: {self.jwks_uri}")
        else:
            self.jwks_client = None

    async def validate_token(self, authorization: str) -> Dict[str, Any]:
        """Validate JWT token and return user information."""
        # If auth is disabled, return a default user
        if environment.AUTH_DISABLED:
            logger.debug("Authentication is disabled, returning default user")
            return {
                "user_id": environment.DEFAULT_USER_ID,
                "email": environment.DEFAULT_USER_EMAIL,
                "name": environment.DEFAULT_USER_NAME,
                "tenant_id": environment.TENANT_ID,
                "roles": ["Rafeeq.Admin", "Rafeeq.Developer", "Rafeeq.User"],
                "scopes": [],
                "groups": [],
                "is_authenticated": True,
                "token_claims": {},
            }

        # If auth is not available but not disabled, raise an error
        if not self.auth_available:
            logger.error("Authentication is required but Azure AD is not configured properly")
            raise HTTPException(
                status_code=500,
                detail="Authentication service is not available. Contact administrator."
            )

        if not authorization or not authorization.strip():
            raise HTTPException(status_code=401, detail="Authorization header required")

        # Parse authorization header
        parts = authorization.split(" ")
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication scheme. Use 'Bearer <token>'",
            )
        if parts[1] == "null":
            raise HTTPException(
                status_code=401, detail="Authorization token cannot be 'null'"
            )

        token = parts[1]

        try:
            # Get the signing key from Microsoft's JWKS endpoint
            signing_key = self.jwks_client.get_signing_key_from_jwt(token)

            # Decode and validate JWT token with signature verification
            decoded_token = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self.client_id,
                issuer=self.azure_issuer,
                options={
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iat": True,
                    "verify_aud": True,
                    "verify_iss": True,
                    "require": ["exp", "iat", "nbf", "iss", "aud"]
                }
            )
            logger.debug("Token signature verification successful")

        except jwt.ExpiredSignatureError:
            logger.warning("Token has expired")
            raise HTTPException(status_code=401, detail="Token has expired")
        except jwt.InvalidAudienceError:
            logger.warning(f"Invalid audience. Expected: {self.client_id}")
            raise HTTPException(status_code=401, detail="Invalid token audience")
        except jwt.InvalidIssuerError:
            logger.warning(f"Invalid issuer. Expected: {self.azure_issuer}")
            raise HTTPException(status_code=401, detail="Invalid token issuer")
        except jwt.InvalidSignatureError:
            logger.warning("Invalid token signature")
            raise HTTPException(status_code=401, detail="Invalid token signature")
        except jwt.DecodeError as e:
            logger.warning(f"Token decode error: {str(e)}")
            raise HTTPException(status_code=401, detail="Malformed token")
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid token: {str(e)}")
            raise HTTPException(status_code=401, detail="Invalid token")
        except Exception as e:
            logger.error(f"Unexpected error during token validation: {str(e)}")
            raise HTTPException(status_code=401, detail="Token validation failed")

        # Extract user information
        user_id = decoded_token.get("oid") or decoded_token.get("sub")
        user_email = decoded_token.get("unique_name") or decoded_token.get("preferred_username") or decoded_token.get(
            "email")
        user_name = decoded_token.get("name") or user_email
        tenant_id = decoded_token.get("tid")
        roles = decoded_token.get("roles", [])
        groups = decoded_token.get("groups", [])

        # Validate required claims
        if not user_id:
            logger.error("Token missing required claim: user ID (oid/sub)")
            raise HTTPException(
                status_code=401, detail="Invalid token: missing user ID"
            )

        if not tenant_id:
            logger.warning("Token missing tenant ID claim")

        if tenant_id and tenant_id != self.tenant_id:
            logger.warning(f"Token tenant mismatch. Expected: {self.tenant_id}, Got: {tenant_id}")
            raise HTTPException(
                status_code=401, detail="Token from unauthorized tenant"
            )

        logger.info(f"Successfully authenticated user: {user_email or user_id}")
        
        return {
            "user_id": user_id,
            "email": user_email,
            "name": user_name,
            "tenant_id": tenant_id,
            "roles": roles,
            "scopes": decoded_token.get("scp", "").split() if decoded_token.get("scp") else [],
            "groups": groups,
            "is_authenticated": True,
            "token_claims": decoded_token,
        }


auth_service = AuthService()
