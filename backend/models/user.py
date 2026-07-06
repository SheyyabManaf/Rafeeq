from datetime import datetime
from typing import Optional

from pydantic import BaseModel
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Index, func, ForeignKey
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    """User table for MySQL."""

    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    oid = Column(String(255), unique=True, index=True, nullable=False)  # Azure AD Object ID
    sub = Column(String(255), unique=True, index=True, nullable=False)  # Azure AD Subject
    fullname = Column(String(255), nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    settings = relationship("UserSettings", back_populates="user", uselist=False, cascade="all, delete-orphan")


class UserSettings(Base):
    """User settings table for MySQL."""

    __tablename__ = "user_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_oid = Column(String(255), ForeignKey("users.oid"), unique=True, index=True, nullable=False)
    agent_persistence = Column(Boolean, default=False, nullable=False)
    agent_discovery = Column(Boolean, default=False, nullable=False)
    dark_mode = Column(Boolean, default=False, nullable=False)
    start_up_screen = Column(String(255), default="home", nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    user = relationship("User", back_populates="settings")


class GraphUser(Base):
    """Cached user directory from Graph API."""

    __tablename__ = "graph_users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    oid = Column(String(255), unique=True, index=True, nullable=False)
    email = Column(String(255), index=True, nullable=True)
    user_principal_name = Column(String(255), index=True, nullable=True)
    display_name = Column(String(255), index=True, nullable=True)
    job_title = Column(String(255), nullable=True)
    department = Column(String(255), index=True, nullable=True)
    company_name = Column(String(255), nullable=True)
    office_location = Column(String(255), nullable=True)
    account_enabled = Column(Boolean, nullable=True)
    user_type = Column(String(50), nullable=True)  # Member or Guest
    source = Column(String(50), index=True, nullable=True)  # app_assignment, group:GroupName
    manager_oid = Column(String(255), nullable=True)
    manager_name = Column(String(255), nullable=True)
    last_synced_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("ix_graph_users_dept_name", "department", "display_name"),
    )


class MessageRating(Base):
    """Message ratings table for tracking thumbs up/down feedback."""

    __tablename__ = "message_ratings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    thread_id = Column(String(255), nullable=False, index=True)
    message_id = Column(String(255), nullable=False)
    user_id = Column(String(255), nullable=False, index=True)
    agent_name = Column("agent_name", String(100), nullable=True)
    rating = Column(Integer, nullable=False)  # 1 = thumbs_up, -1 = thumbs_down
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("ix_message_ratings_thread_msg", "thread_id", "message_id"),
        Index("ix_message_ratings_unique", "thread_id", "message_id", "user_id", unique=True),
    )


class GraphUserCreate(BaseModel):
    """Schema for upserting a graph user."""
    oid: str
    email: Optional[str] = None
    user_principal_name: Optional[str] = None
    display_name: Optional[str] = None
    job_title: Optional[str] = None
    department: Optional[str] = None
    company_name: Optional[str] = None
    office_location: Optional[str] = None
    account_enabled: Optional[bool] = None
    user_type: Optional[str] = None
    source: Optional[str] = None
    manager_oid: Optional[str] = None
    manager_name: Optional[str] = None


class GraphUserResponse(GraphUserCreate):
    """Graph user response schema (extends create with DB fields)."""
    id: int
    last_synced_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Pydantic schemas
class UserCreate(BaseModel):
    """Create user schema."""
    email: str
    oid: str
    sub: str
    fullname: str


class UserUpdate(BaseModel):
    """Update user schema."""
    email: Optional[str] = None
    fullname: Optional[str] = None


class UserSettingsBase(BaseModel):
    """Base user settings schema."""
    agent_persistence: bool = False
    agent_discovery: bool = True
    dark_mode: bool = False
    start_up_screen: str = "home"


class UserSettingsUpdate(UserSettingsBase):
    """Update user settings schema."""
    pass


class UserSettingsResponse(UserSettingsBase):
    """User settings response schema."""
    user_oid: str
    updated_at: datetime

    class Config:
        from_attributes = True


class UserResponse(BaseModel):
    """User response schema."""
    id: int
    email: str
    oid: str
    sub: str
    fullname: str
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# Exceptions
class UserNotFoundError(Exception):
    """User not found."""
    pass


class UserAlreadyExistsError(Exception):
    """User already exists."""
    pass
