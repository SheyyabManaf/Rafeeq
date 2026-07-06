import logging
from typing import Optional

from fastapi import APIRouter, Query, Request, HTTPException

from middleware import get_user_id, require_admin
from models.user import UserNotFoundError
from routes.users import HARDCODED_USERS
from services.database_service import database_service
from services.mysql_service import mysql_service
from models.schemas import (
    RateMessageRequest,
    RateMessageResponse,
    ShareThreadRequest,
    ShareThreadResponse,
    ThreadPermissionsResponse,
    ThreadSharedUsersResponse,
    SharedUser,
)
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/threads/history")
async def get_thread_history_from_db(
    request: Request,
    user_id: str = Query(None, description="Ignored – always uses the authenticated user's ID"),
    offset: int = Query(
        0, ge=0, le=10000, description="Offset for pagination of threads"
    ),
    limit: int = Query(
        100, ge=1, le=1000, description="Maximum number of threads to return"
    ),
):
    authenticated_user_id = get_user_id(request)

    grouped_threads = await database_service.get_grouped_thread_history(
        user_id=authenticated_user_id, offset=offset, limit=limit
    )
    return {
        "data": grouped_threads,
        "user_id": authenticated_user_id,
        "offset": offset,
        "limit": limit,
    }


@router.post("/threads/rate-message", response_model=RateMessageResponse)
async def rate_message_response(request: Request, rate_request: RateMessageRequest):
    """Rate a thread message response with thumbs up or thumbs down."""
    user_id = get_user_id(request)
    rating_value = 1 if rate_request.rating.value == "thumbs_up" else -1

    if not mysql_service.is_ready:
        raise HTTPException(status_code=503, detail="Rating service unavailable")

    try:
        await mysql_service.upsert_message_rating(
            thread_id=rate_request.thread_id,
            message_id=rate_request.message_id,
            user_id=user_id,
            rating=rating_value,
            agent_name=rate_request.agent_name,
        )
    except Exception as e:
        logger.error("Failed to save rating: %s", str(e))
        raise HTTPException(status_code=500, detail="Failed to save rating") from e

    return RateMessageResponse(
        success=True,
        message=f"Message rated {rate_request.rating.value}",
        thread_id=rate_request.thread_id,
        message_id=rate_request.message_id,
        rating=rate_request.rating,
    )


@router.get("/threads/ratings/export")
async def export_ratings(request: Request, agent_name: Optional[str] = Query(None)):
    """Export all message ratings (admin only). Optionally filter by agent_name."""
    require_admin(request)
    if not mysql_service.is_ready:
        raise HTTPException(status_code=503, detail="Rating service unavailable")
    ratings = await mysql_service.export_ratings(agent_name=agent_name)
    return {"ratings": ratings}


@router.get("/threads/{thread_id}/ratings")
async def get_thread_ratings(thread_id: str):
    """Get all ratings for a thread."""
    if not mysql_service.is_ready:
        return {"ratings": []}
    ratings = await mysql_service.get_thread_ratings(thread_id)
    return {"ratings": ratings}


@router.post("/threads/share", response_model=ShareThreadResponse)
async def share_thread(request: Request, share_request: ShareThreadRequest):
    """Share a thread with another user with optional write access."""
    owner_user_id = get_user_id(request)

    success = await database_service.share_thread_with_user(
        thread_id=share_request.thread_id,
        owner_user_id=owner_user_id,
        target_user_id=share_request.target_user_id,
        write_access=share_request.write_access,
    )

    if not success:
        raise HTTPException(
            status_code=404, detail="Thread not found or user not authorized"
        )

    access_type = "read/write" if share_request.write_access else "read-only"
    return ShareThreadResponse(
        success=True,
        message=f"Thread shared with user {share_request.target_user_id} ({access_type} access)",
        thread_id=share_request.thread_id,
        target_user_id=share_request.target_user_id,
    )


@router.delete("/threads/{thread_id}/unshare")
async def unshare_thread(
    thread_id: str,
    target_user_id: str,
    request: Request,
):
    """Remove sharing of a thread with a specific user."""
    try:
        current_user_id = get_user_id(request)

        # Check if user is trying to remove themselves (self-removal)
        is_self_removal = current_user_id == target_user_id

        if is_self_removal:
            # Allow users to remove themselves from threads they have access to
            success = await database_service.leave_shared_thread(
                thread_id, current_user_id
            )
        else:
            # Only thread owner can remove other users
            success = await database_service.unshare_thread_with_user(
                thread_id, current_user_id, target_user_id
            )

        if success:
            return {"success": True, "message": "Thread unshared successfully"}
        else:
            raise HTTPException(
                status_code=404, detail="Thread not found or user not authorized"
            )

    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/threads/{thread_id}/permissions", response_model=ThreadPermissionsResponse
)
async def get_thread_permissions(request: Request, thread_id: str):
    """Get user permissions for a specific thread."""
    user_id = get_user_id(request)

    permissions = await database_service.get_thread_permissions(
        thread_id=thread_id,
        user_id=user_id,
    )

    return ThreadPermissionsResponse(
        thread_id=thread_id,
        user_id=user_id,
        read=permissions.get("read", False),
        write=permissions.get("write", False),
        is_owner=permissions.get("is_owner", False),
        is_shared=permissions.get("is_shared", False),
    )


@router.get(
    "/threads/{thread_id}/shared-users", response_model=ThreadSharedUsersResponse
)
async def get_thread_shared_users(request: Request, thread_id: str):
    """Get list of users who have access to a thread."""
    requesting_user_id = get_user_id(request)

    shared_users_data = await database_service.get_thread_shared_users(
        thread_id=thread_id,
        requesting_user_id=requesting_user_id,
    )

    # Convert user OIDs to user objects with permissions
    shared_users = []
    unresolved_user_ids = []
    for user_data in shared_users_data:
        user_id = user_data["user_id"]
        user_obj = None
        # 1. Try graph-cached users first (richest data, covers most users)
        try:
            if mysql_service.is_ready:
                graph_user = await mysql_service.get_graph_user(oid=user_id)
                if graph_user and (graph_user.email or graph_user.user_principal_name):
                    user_obj = graph_user
                    user_obj.email = graph_user.email or graph_user.user_principal_name
        except (SQLAlchemyError, ValueError) as exc:
            logger.warning(
                "Graph user lookup failed while resolving shared users for thread %s and user %s: %s",
                thread_id,
                user_id,
                str(exc),
            )
        # 2. Try first-login MySQL users table
        if not user_obj:
            try:
                user_obj = await mysql_service.get_user(oid=user_id)
            except UserNotFoundError:
                pass
            except (SQLAlchemyError, ValueError) as exc:
                logger.warning(
                    "MySQL user lookup failed while resolving shared users for thread %s and user %s: %s",
                    thread_id,
                    user_id,
                    str(exc),
                )
        # 3. Hardcoded fallback
        if not user_obj:
            user_obj = next(
                (u for u in HARDCODED_USERS if u.oid == user_id),
                None,
            )

        if user_obj:
            shared_users.append(
                SharedUser(
                    email=user_obj.email,
                    oid=user_obj.oid,
                    read=user_data["read"],
                    write=user_data["write"],
                    is_owner=user_data["is_owner"],
                )
            )
        else:
            unresolved_user_ids.append(user_id)
            logger.warning(
                "Shared user could not be resolved for thread %s. requesting_user_id=%s shared_user_id=%s is_owner=%s write=%s",
                thread_id,
                requesting_user_id,
                user_id,
                user_data["is_owner"],
                user_data["write"],
            )

    if unresolved_user_ids:
        logger.warning(
            "Returning partial shared users list for thread %s. requesting_user_id=%s resolved=%s total=%s unresolved_user_ids=%s",
            thread_id,
            requesting_user_id,
            len(shared_users),
            len(shared_users_data),
            unresolved_user_ids,
        )

    return ThreadSharedUsersResponse(thread_id=thread_id, shared_users=shared_users)
