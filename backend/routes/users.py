from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Path, status

from middleware import require_admin, get_user_id
from models.schemas import User, UsersResponse
from models.user import (
    UserCreate,
    UserResponse as UserResponseDB,
    GraphUserResponse,
    UserAlreadyExistsError,
    UserSettingsUpdate,
    UserSettingsResponse,
)
from services.graph_sync_service import graph_sync_service
from services.mysql_service import mysql_service

router = APIRouter()

# HARDCODED_USERS is intentionally empty in this public version.
# In a real deployment, populate this via your identity provider or remove entirely.
HARDCODED_USERS = []


def _graph_user_to_schema(gu: GraphUserResponse) -> User:
    """Convert a GraphUserResponse to the API User schema."""
    return User(
        email=gu.email or gu.user_principal_name or "",
        oid=gu.oid,
        display_name=gu.display_name,
        job_title=gu.job_title,
        department=gu.department,
        manager_name=gu.manager_name,
    )


def _display_name_from_email(email: str) -> str:
    """Derive a human-readable name from an email address."""
    return (
        email.split("@")[0]
        .replace("_", " ")
        .replace(".", " ")
        .title()
    )


async def get_all_users() -> list[User]:
    """Get all users from graph cache, MySQL first-login, and hardcoded fallback."""
    users_dict: dict[str, User] = {}

    # 1. Graph-cached users (primary, richest data)
    try:
        if mysql_service.is_ready:
            for gu in await mysql_service.list_graph_users(limit=50000):
                user = _graph_user_to_schema(gu)
                if gu.oid and user.email:
                    users_dict[gu.oid] = user
    except Exception:
        pass

    # 2. First-login MySQL users (fill gaps)
    db_users_found = False
    try:
        if mysql_service.is_ready:
            for db_user in await mysql_service.list_users(limit=1000):
                if db_user.oid not in users_dict:
                    users_dict[db_user.oid] = User(
                        email=db_user.email,
                        oid=db_user.oid,
                        display_name=db_user.fullname,
                    )
                    db_users_found = True
    except Exception:
        pass

    # 3. Hardcoded fallback (dev/test) — only when no DB users exist
    if not db_users_found:
        for hc in HARDCODED_USERS:
            if hc.oid not in users_dict:
                users_dict[hc.oid] = hc

    return list(users_dict.values())


@router.get("/users", response_model=UsersResponse)
async def get_users():
    """Get list of all users."""
    return UsersResponse(users=await get_all_users())


@router.get("/users/settings", response_model=UserSettingsResponse)
async def get_user_settings(request: Request):
    """Get the current user's settings."""
    try:
        user_oid = get_user_id(request)
        return await mysql_service.get_user_settings(user_oid)
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to get user settings: {str(e)}"
        ) from e


@router.get("/users/{user_id}", response_model=User)
async def get_user(
        user_id: str = Path(
            ...,
            # Azure AD OIDs are UUIDs; this prevents collisions with static routes like /users/settings.
            pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
        )
):
    """Get individual user information by OID."""
    # Ensure "settings" is NEVER captured as a user_id by this route.
    if user_id == "settings":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    # Try graph cache first (richest data)
    try:
        if mysql_service.is_ready:
            gu = await mysql_service.get_graph_user(oid=user_id)
            if gu:
                user = _graph_user_to_schema(gu)
                user.display_name = user.display_name or user.email
                return user
    except Exception:
        pass

    # Fallback to merged user list
    all_users = await get_all_users()
    user = next((u for u in all_users if u.oid == user_id), None)
    if user:
        user.display_name = user.display_name or _display_name_from_email(user.email)
        return user

    # Unknown user — return minimal placeholder
    return User(
        oid=user_id,
        email="unknown@example.com",
        display_name="Unknown User",
    )


@router.post("/users/register", response_model=UserResponseDB)
async def register_user(user_data: UserCreate):
    """Register a new user in the database."""
    try:
        return await mysql_service.create_user(user_data)
    except UserAlreadyExistsError as exc:
        raise HTTPException(status_code=409, detail="User already exists") from exc
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to register user: {str(e)}"
        ) from e


@router.post("/users/sync")
async def trigger_graph_sync(request: Request, background_tasks: BackgroundTasks, _: None = Depends(require_admin)):
    """Manually trigger a Graph user sync (requires admin role)."""
    if not graph_sync_service.is_enabled:
        raise HTTPException(status_code=400, detail="Graph sync is not enabled")
    if graph_sync_service._lock.locked():
        return {"status": "already_running", "message": "A sync is already in progress", "users_synced": graph_sync_service._last_sync_count}
    background_tasks.add_task(graph_sync_service.sync)
    return {"status": "started", "message": "Graph sync started in background", "users_synced": graph_sync_service._last_sync_count}


@router.post("/users/settings", response_model=UserSettingsResponse)
async def update_user_settings(request: Request, settings: UserSettingsUpdate):
    """Update the current user's settings."""
    try:
        user_oid = get_user_id(request)
        return await mysql_service.update_user_settings(user_oid, settings)
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to update user settings: {str(e)}"
        ) from e
