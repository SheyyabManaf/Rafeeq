from enum import Enum
from typing import Optional

from pydantic import BaseModel


class RatingType(str, Enum):
    """Rating types for message responses."""

    THUMBS_UP = "thumbs_up"
    THUMBS_DOWN = "thumbs_down"


class IndexingStatus(str, Enum):
    """Indexing status for agents."""

    INDEXING = "indexing"
    READY = "ready"
    FAILED = "failed"


class RateMessageRequest(BaseModel):
    """Request model for rating a message response."""

    thread_id: str
    message_id: str
    rating: RatingType
    agent_name: Optional[str] = None


class RateMessageResponse(BaseModel):
    """Response model for rating a message response."""

    success: bool
    message: str
    thread_id: str
    message_id: str
    rating: RatingType


class ShareThreadRequest(BaseModel):
    """Request model for sharing a thread with another user."""

    thread_id: str
    target_user_id: str
    write_access: bool = False  # Default to read-only


class ShareThreadResponse(BaseModel):
    """Response model for thread sharing operations."""

    success: bool
    message: str
    thread_id: str
    target_user_id: Optional[str] = None


class ThreadPermissionsResponse(BaseModel):
    """Response model for thread permissions."""

    thread_id: str
    user_id: str
    read: bool
    write: bool
    is_owner: bool
    is_shared: bool


class User(BaseModel):
    """User model."""

    email: str
    oid: str  # Object ID from Azure AD
    display_name: Optional[str] = None
    job_title: Optional[str] = None
    department: Optional[str] = None
    manager_name: Optional[str] = None


class SharedUser(BaseModel):
    """Shared user model with permissions."""
    
    email: str
    oid: str
    read: bool = True
    write: bool = False
    is_owner: bool = False


class ThreadSharedUsersResponse(BaseModel):
    """Response model for thread shared users."""
    
    thread_id: str
    shared_users: list[SharedUser]


class UsersResponse(BaseModel):
    """Response model for users listing."""

    users: list[User]


class ErrorResponse(BaseModel):
    """Error response model."""

    success: bool = False
    message: str
    error_code: Optional[str] = None
