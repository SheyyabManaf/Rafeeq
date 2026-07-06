import logging
from datetime import datetime
from typing import List, Optional

from environment import environment
from models.user import (
    Base,
    User,
    GraphUser,
    MessageRating,
    UserCreate,
    UserUpdate,
    UserResponse,
    UserSettings,
    UserSettingsUpdate,
    UserSettingsResponse,
    GraphUserCreate,
    GraphUserResponse,
    UserNotFoundError,
    UserAlreadyExistsError,
)
from sqlalchemy import delete as sa_delete, func as sa_func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

logger = logging.getLogger(__name__)


class MySQLService:
    """Minimal MySQL service for Azure production."""

    def __init__(self):
        self._session_factory = None
        self._engine = None

    async def initialize(self):
        """Initialize SQLAlchemy with Azure MySQL."""
        connection_string = environment.MYSQL_URI
        if not connection_string:
            logger.warning("MYSQL_URI environment variable is not set. MySQL functionality will be unavailable.")
            return

        if connection_string.startswith("mysql://"):
            connection_string = connection_string.replace(
                "mysql://", "mysql+aiomysql://", 1
            )

        try:
            connect_args = {}
            if "azure.com" in connection_string:
                connect_args["ssl"] = True
            
            self._engine = create_async_engine(
                connection_string,
                connect_args=connect_args,
                pool_pre_ping=True,
                pool_recycle=3600,
                pool_size=5,
                max_overflow=10,
            )

            self._session_factory = async_sessionmaker(self._engine, expire_on_commit=False)

            # Create tables
            async with self._engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

            logger.info("MySQL service initialized")
        except Exception as e:
            logger.error("Failed to initialize MySQL service: %s", str(e))
            logger.warning("MySQL functionality will be unavailable.")
            # Don't raise the exception to allow the server to start

    async def cleanup(self):
        """Cleanup resources."""
        if self._engine:
            await self._engine.dispose()

    @property
    def is_ready(self) -> bool:
        """Check if service is ready."""
        return self._session_factory is not None

    # User operations
    async def create_user(self, user_data: UserCreate) -> UserResponse:
        """Create user."""
        if not self._session_factory:
            raise ValueError("MySQL service not initialized")
        async with self._session_factory() as session:
            try:
                user = User(**user_data.model_dump())
                session.add(user)
                await session.commit()
                await session.refresh(user)
                return UserResponse.model_validate(user)
            except IntegrityError as e:
                raise UserAlreadyExistsError("User already exists") from e

    async def get_user(
        self,
        *,
        user_id: Optional[int] = None,
        email: Optional[str] = None,
        oid: Optional[str] = None,
    ) -> UserResponse:
        """Get user by ID, email, or OID."""
        if not self._session_factory:
            raise ValueError("MySQL service not initialized")
        async with self._session_factory() as session:
            if user_id:
                user = await session.get(User, user_id)
                identifier = f"ID {user_id}"
            elif email:
                result = await session.execute(select(User).where(User.email == email))
                user = result.scalar_one_or_none()
                identifier = f"email {email}"
            elif oid:
                result = await session.execute(select(User).where(User.oid == oid))
                user = result.scalar_one_or_none()
                identifier = f"OID {oid}"
            else:
                raise ValueError("Must provide user_id, email, or oid")

            if not user:
                raise UserNotFoundError(f"User with {identifier} not found")
            return UserResponse.model_validate(user)

    async def update_user(self, user_id: int, user_data: UserUpdate) -> UserResponse:
        """Update user."""
        if not self._session_factory:
            raise ValueError("MySQL service not initialized")
        async with self._session_factory() as session:
            user = await session.get(User, user_id)
            if not user:
                raise UserNotFoundError(f"User {user_id} not found")

            for field, value in user_data.model_dump(exclude_unset=True).items():
                setattr(user, field, value)

            try:
                await session.commit()
                await session.refresh(user)
                return UserResponse.model_validate(user)
            except IntegrityError as e:
                raise UserAlreadyExistsError("Email already exists") from e

    async def delete_user(self, user_id: int) -> None:
        """Delete user."""
        if not self._session_factory:
            raise ValueError("MySQL service not initialized")
        async with self._session_factory() as session:
            user = await session.get(User, user_id)
            if not user:
                raise UserNotFoundError(f"User {user_id} not found")

            await session.delete(user)
            await session.commit()

    async def list_users(self, offset: int = 0, limit: int = 100) -> List[UserResponse]:
        """List users."""
        if not self._session_factory:
            raise ValueError("MySQL service not initialized")
        async with self._session_factory() as session:
            result = await session.execute(
                select(User).offset(offset).limit(min(limit, 1000))
            )
            users = result.scalars().all()
            return [UserResponse.model_validate(user) for user in users]

    async def health_check(self) -> dict:
        """Health check."""
        try:
            await self.list_users(limit=1)
            return {"status": "healthy", "service": "mysql"}
        except Exception as e:
            return {"status": "unhealthy", "service": "mysql", "error": str(e)}

    # Graph user operations
    async def upsert_graph_users(
        self,
        users: List[GraphUserCreate],
        *,
        synced_at: Optional[datetime] = None,
    ) -> int:
        """Bulk upsert graph users. Returns count of upserted records."""
        if not self._session_factory or not users:
            return 0
        now = synced_at or datetime.utcnow()
        count = 0
        async with self._session_factory() as session:
            for user_data in users:
                result = await session.execute(
                    select(GraphUser).where(GraphUser.oid == user_data.oid)
                )
                existing = result.scalar_one_or_none()
                if existing:
                    for field, value in user_data.model_dump(exclude_unset=True).items():
                        setattr(existing, field, value)
                    existing.last_synced_at = now
                else:
                    gu = GraphUser(**user_data.model_dump(), last_synced_at=now)
                    session.add(gu)
                count += 1
            await session.commit()
        return count

    async def list_graph_users(
        self,
        search: Optional[str] = None,
        limit: int = 1000,
        offset: int = 0,
    ) -> List[GraphUserResponse]:
        """List cached graph users with optional search."""
        if not self._session_factory:
            return []
        async with self._session_factory() as session:
            query = select(GraphUser)
            if search:
                pattern = f"%{search}%"
                query = query.where(
                    (GraphUser.display_name.ilike(pattern))
                    | (GraphUser.email.ilike(pattern))
                    | (GraphUser.user_principal_name.ilike(pattern))
                )
            query = query.order_by(GraphUser.display_name).offset(offset).limit(min(limit, 50000))
            result = await session.execute(query)
            users = result.scalars().all()
            return [GraphUserResponse.model_validate(u) for u in users]

    async def get_graph_user(self, oid: str) -> Optional[GraphUserResponse]:
        """Get single graph user by OID."""
        if not self._session_factory:
            return None
        async with self._session_factory() as session:
            result = await session.execute(
                select(GraphUser).where(GraphUser.oid == oid)
            )
            user = result.scalar_one_or_none()
            return GraphUserResponse.model_validate(user) if user else None

    async def delete_stale_graph_users(self, before: "datetime") -> int:
        """Delete graph users not synced since given time. Returns count deleted."""
        if not self._session_factory:
            return 0
        async with self._session_factory() as session:
            result = await session.execute(
                sa_delete(GraphUser).where(GraphUser.last_synced_at < before)
            )
            await session.commit()
            return result.rowcount

    async def get_graph_users_count(self) -> int:
        """Get count of graph users."""
        if not self._session_factory:
            return 0
        async with self._session_factory() as session:
            result = await session.execute(
                select(sa_func.count()).select_from(GraphUser)
            )
            return result.scalar() or 0

    # User settings operations
    async def get_user_settings(self, user_oid: str) -> UserSettingsResponse:
        """Get user settings by user OID."""
        if not self._session_factory:
            raise ValueError("MySQL service not initialized")
        async with self._session_factory() as session:
            result = await session.execute(
                select(UserSettings).where(UserSettings.user_oid == user_oid)
            )
            settings = result.scalar_one_or_none()
            if not settings:
                # Return default settings if not found
                return UserSettingsResponse(
                    user_oid=user_oid,
                    agent_persistence=False,
                    agent_discovery=False,
                    dark_mode=False,
                    start_up_screen="home",
                    updated_at=datetime.now(),
                )
            return UserSettingsResponse.model_validate(settings)

    async def update_user_settings(
            self, user_oid: str, settings_data: UserSettingsUpdate
    ) -> UserSettingsResponse:
        """Update or create user settings."""
        if not self._session_factory:
            raise ValueError("MySQL service not initialized")
        async with self._session_factory() as session:
            # Check if settings exist
            result = await session.execute(
                select(UserSettings).where(UserSettings.user_oid == user_oid)
            )
            settings = result.scalar_one_or_none()

            if settings:
                # Update existing
                for field, value in settings_data.model_dump().items():
                    setattr(settings, field, value)
            else:
                # Create new
                settings = UserSettings(
                    user_oid=user_oid, **settings_data.model_dump()
                )
                session.add(settings)

            await session.commit()
            await session.refresh(settings)
            return UserSettingsResponse.model_validate(settings)

    # Message rating operations
    async def upsert_message_rating(
        self,
        thread_id: str,
        message_id: str,
        user_id: str,
        rating: int,
        agent_name: Optional[str] = None,
    ) -> bool:
        """Upsert a message rating. Returns True on success."""
        if not self._session_factory:
            raise ValueError("MySQL service not initialized")
        async with self._session_factory() as session:
            result = await session.execute(
                select(MessageRating).where(
                    MessageRating.thread_id == thread_id,
                    MessageRating.message_id == message_id,
                    MessageRating.user_id == user_id,
                )
            )
            existing = result.scalar_one_or_none()
            if existing:
                existing.rating = rating
                if agent_name is not None:
                    existing.agent_name = agent_name
            else:
                entry = MessageRating(
                    thread_id=thread_id,
                    message_id=message_id,
                    user_id=user_id,
                    rating=rating,
                    agent_name=agent_name,
                )
                session.add(entry)
            await session.commit()
            return True

    async def get_thread_ratings(
        self, thread_id: str
    ) -> List[dict]:
        """Get all ratings for a thread."""
        if not self._session_factory:
            return []
        async with self._session_factory() as session:
            result = await session.execute(
                select(MessageRating).where(
                    MessageRating.thread_id == thread_id
                )
            )
            rows = result.scalars().all()
            return [
                {
                    "message_id": r.message_id,
                    "user_id": r.user_id,
                    "agent_name": r.agent_name,
                    "rating": r.rating,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                }
                for r in rows
            ]

    async def export_ratings(self, agent_name: Optional[str] = None) -> List[dict]:
        """Export all ratings (admin only). Optionally filter by agent_name."""
        if not self._session_factory:
            return []
        async with self._session_factory() as session:
            query = select(MessageRating)
            if agent_name:
                query = query.where(MessageRating.agent_name == agent_name)
            result = await session.execute(
                query.order_by(MessageRating.created_at.desc())
            )
            rows = result.scalars().all()
            return [
                {
                    "thread_id": r.thread_id,
                    "message_id": r.message_id,
                    "user_id": r.user_id,
                    "agent_name": r.agent_name,
                    "rating": r.rating,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                }
                for r in rows
            ]


mysql_service = MySQLService()
