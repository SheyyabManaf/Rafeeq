import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Any, Optional

import asyncpg
from environment import environment
from models.schemas import RatingType

logger = logging.getLogger(__name__)


class DatabaseService:
    """Database service for handling PostgreSQL operations."""

    def __init__(self):
        self._connection_pool: Optional[asyncpg.Pool] = None

    async def initialize(self, min_size: int = 1, max_size: int = 10) -> None:
        """Initialize the database connection pool."""
        database_uri = environment.DATABASE_URI
        if not database_uri:
            logger.warning("DATABASE_URI environment variable is not set. Database functionality will be unavailable.")
            return

        try:
            self._connection_pool = await asyncpg.create_pool(
                dsn=database_uri,
                min_size=min_size,
                max_size=max_size,
            )
            logger.info("Database connection pool created successfully")
        except Exception as e:
            logger.error("Failed to create database pool: %s", str(e))
            logger.warning("Database functionality will be unavailable.")
            # Don't raise the exception to allow the server to start

    async def cleanup(self) -> None:
        """Close the database connection pool."""
        if self._connection_pool:
            await self._connection_pool.close()
            self._connection_pool = None
            logger.info("Database connection pool closed")

    def get_pool(self) -> asyncpg.Pool:
        """Get the database connection pool."""
        if not self._connection_pool:
            raise ValueError("Database pool not initialized. Call initialize() first.")
        return self._connection_pool

    async def get_grouped_thread_history(
        self, user_id: str, offset: int = 0, limit: int = 100
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Get thread history grouped by time periods, including shared threads."""
        pool = self.get_pool()
        grouped_threads = {
            "today": [],
            "past_7_days": [],
            "past_30_days": [],
            "archived": [],
        }

        query = """
            SELECT thread_id,
                   created_at,
                   updated_at,
                   metadata,
                   status,
                   config,
                   "values"
            FROM public.thread       
            WHERE (metadata->>'owner' = $1)
               OR (metadata->'shared_with' ? $2)
            ORDER BY updated_at DESC
            OFFSET $3 LIMIT $4;
        """

        async with pool.acquire() as connection:
            try:
                # Query for owned threads and shared threads
                rows = await connection.fetch(query, user_id, user_id, offset, limit)

                now_utc = datetime.now(timezone.utc)
                for row in rows:
                    # Parse metadata to check if thread is shared and ensure it's always an object
                    metadata = (
                        json.loads(row["metadata"])
                        if isinstance(row["metadata"], str)
                        else row["metadata"]
                    )

                    # Add sharing information to row and ensure metadata is returned as object
                    row_dict = dict(row)
                    # Replace string metadata with parsed object
                    row_dict["metadata"] = metadata

                    # Parse other JSON fields if they are strings
                    if isinstance(row_dict["config"], str):
                        row_dict["config"] = json.loads(row_dict["config"])
                    if isinstance(row_dict["values"], str):
                        row_dict["values"] = json.loads(row_dict["values"])

                    if row["updated_at"] < now_utc - timedelta(days=30):
                        grouped_threads["archived"].append(row_dict)
                    elif row["updated_at"] < now_utc - timedelta(days=7):
                        grouped_threads["past_30_days"].append(row_dict)
                    elif row["updated_at"] < now_utc - timedelta(days=1):
                        grouped_threads["past_7_days"].append(row_dict)
                    else:
                        grouped_threads["today"].append(row_dict)

            except asyncpg.PostgresError as e:
                logger.error("Database query error: %s", str(e))
                raise
            except Exception as e:
                logger.error(
                    "Unexpected error during thread history retrieval: %s", str(e)
                )
                raise

        return grouped_threads

    async def rate_message_response(
        self, thread_id: str, message_id: str, rating: str
    ) -> bool:
        """Rate a message response by updating its response_metadata."""
        pool = self.get_pool()

        # First, get the current values to update the specific message
        get_query = """
            SELECT "values"
            FROM public.thread
            WHERE thread_id = $1;
        """

        # Update query to set the modified values back
        update_query = """
            UPDATE public.thread
            SET "values" = $1,
                updated_at = NOW()
            WHERE thread_id = $2;
        """

        async with pool.acquire() as connection:
            try:
                # Get current thread values
                row = await connection.fetchrow(get_query, thread_id)
                if not row:
                    logger.error("Thread not found: %s", thread_id)
                    return False

                values = row["values"]

                # Parse JSON if it's a string
                if isinstance(values, str):
                    try:
                        values = json.loads(values)
                    except json.JSONDecodeError as e:
                        logger.error(
                            "Failed to parse values JSON for thread %s: %s",
                            thread_id,
                            str(e),
                        )
                        return False

                if not values or "messages" not in values:
                    logger.error("No messages found in thread: %s", thread_id)
                    return False

                # Find and update the specific message
                messages = values["messages"]
                message_found = False

                for message in messages:
                    if message.get("id") == message_id:
                        # Update the response_metadata with the rating
                        if "response_metadata" not in message:
                            message["response_metadata"] = {}
                        message["response_metadata"]["user_rating"] = (
                            1 if rating == RatingType.THUMBS_UP.value else -1
                        )
                        print(
                            f"Rating message {message_id} in thread {thread_id} with {rating} {message['response_metadata']['user_rating']}"
                        )
                        message_found = True
                        break

                if not message_found:
                    logger.error(
                        "Message not found: %s in thread: %s", message_id, thread_id
                    )
                    return False

                # Update the thread with modified values
                # Convert dict back to JSON string if needed
                values_to_store = values
                if isinstance(values, dict):
                    values_to_store = json.dumps(values)

                await connection.execute(update_query, values_to_store, thread_id)
                logger.info(
                    "Successfully rated message %s in thread %s with %s",
                    message_id,
                    thread_id,
                    rating,
                )
                return True

            except asyncpg.PostgresError as e:
                logger.error("Database error while rating message: %s", str(e))
                return False
            except (KeyError, TypeError, ValueError) as e:
                logger.error("Data format error while rating message: %s", str(e))
                return False

    async def share_thread_with_user(
        self,
        thread_id: str,
        owner_user_id: str,
        target_user_id: str,
        write_access: bool = False,
    ) -> bool:
        """Share a thread with another user with specified permissions."""
        pool = self.get_pool()
        target_oid = target_user_id        

        async with pool.acquire() as connection:
            try:
                # Get current thread metadata
                query = """
                    SELECT metadata FROM public.thread 
                    WHERE thread_id = $1
                """
                row = await connection.fetchrow(query, thread_id)

                if not row:
                    logger.error("Thread %s not found", thread_id)
                    return False

                metadata = (
                    json.loads(row["metadata"])
                    if isinstance(row["metadata"], str)
                    else row["metadata"]
                )

                # Check if user is the owner
                if metadata.get("owner") != owner_user_id:
                    logger.error(
                        "User %s is not the owner of thread %s",
                        owner_user_id,
                        thread_id,
                    )
                    return False

                # Add user OID to shared_with list if not already present
                shared_with = metadata.get("shared_with", [])
                if target_oid not in shared_with:
                    shared_with.append(target_oid)
                    metadata["shared_with"] = shared_with

                # Update write permissions using OID
                write_permissions = metadata.get("write_permissions", {})
                write_permissions[target_oid] = write_access
                metadata["write_permissions"] = write_permissions

                # Update the thread metadata
                update_query = """
                    UPDATE public.thread 
                    SET metadata = $1
                    WHERE thread_id = $2
                """
                await connection.execute(update_query, json.dumps(metadata), thread_id)
                logger.info(
                    "Thread %s shared with user %s (OID: %s, write: %s)",
                    thread_id,
                    target_user_id,
                    target_oid,
                    write_access,
                )

                return True

            except asyncpg.PostgresError as e:
                logger.error("Database error sharing thread: %s", str(e))
                return False
            except (json.JSONDecodeError, KeyError) as e:
                logger.error("Data format error sharing thread: %s", str(e))
                return False

    async def unshare_thread_with_user(
        self, thread_id: str, owner_user_id: str, target_user_id: str
    ) -> bool:
        """Remove thread sharing with a user (owner removing another user)."""
        pool = self.get_pool()
        target_oid = target_user_id
        
        async with pool.acquire() as connection:
            try:
                # Get current thread metadata
                query = "SELECT metadata FROM public.thread WHERE thread_id = $1"
                row = await connection.fetchrow(query, thread_id)

                if not row:
                    logger.error("Thread %s not found", thread_id)
                    return False

                metadata = (
                    json.loads(row["metadata"])
                    if isinstance(row["metadata"], str)
                    else row["metadata"]
                )

                # Check if user is the owner
                if metadata.get("owner") != owner_user_id:
                    logger.error(
                        "User %s is not the owner of thread %s",
                        owner_user_id,
                        thread_id,
                    )
                    return False

                # Remove user from shared_with list and write_permissions
                shared_with = metadata.get("shared_with", [])
                if target_oid in shared_with:
                    shared_with.remove(target_oid)
                    metadata["shared_with"] = shared_with

                write_permissions = metadata.get("write_permissions", {})
                write_permissions.pop(
                    target_oid, None
                )  # Remove if exists, ignore if not
                metadata["write_permissions"] = write_permissions

                # Update the thread metadata
                update_query = (
                    "UPDATE public.thread SET metadata = $1 WHERE thread_id = $2"
                )
                await connection.execute(update_query, json.dumps(metadata), thread_id)
                logger.info(
                    "Thread %s unshared with user %s", thread_id, target_user_id
                )

                return True

            except asyncpg.PostgresError as e:
                logger.error("Database error unsharing thread: %s", str(e))
                return False
            except (json.JSONDecodeError, KeyError) as e:
                logger.error("Data format error unsharing thread: %s", str(e))
                return False

    async def leave_shared_thread(self, thread_id: str, user_id: str) -> bool:
        """Allow a user to leave a shared thread (remove themselves)."""
        pool = self.get_pool()
        user_oid = user_id        

        async with pool.acquire() as connection:
            try:
                # Get current thread metadata
                query = "SELECT metadata FROM public.thread WHERE thread_id = $1"
                row = await connection.fetchrow(query, thread_id)

                if not row:
                    logger.error("Thread %s not found", thread_id)
                    return False

                metadata = (
                    json.loads(row["metadata"])
                    if isinstance(row["metadata"], str)
                    else row["metadata"]
                )
                shared_with = metadata.get("shared_with", [])

                # Check if user has access to this thread
                if user_oid not in shared_with:
                    logger.error(
                        "User %s does not have access to thread %s", user_id, thread_id
                    )
                    return False

                # Remove user from shared_with list and write_permissions
                shared_with.remove(user_oid)
                metadata["shared_with"] = shared_with

                write_permissions = metadata.get("write_permissions", {})
                write_permissions.pop(user_oid, None)  # Remove if exists, ignore if not
                metadata["write_permissions"] = write_permissions

                # Update the thread metadata
                update_query = (
                    "UPDATE public.thread SET metadata = $1 WHERE thread_id = $2"
                )
                await connection.execute(update_query, json.dumps(metadata), thread_id)
                logger.info("User %s left thread %s", user_id, thread_id)

                return True

            except asyncpg.PostgresError as e:
                logger.error("Database error leaving thread: %s", str(e))
                return False
            except (json.JSONDecodeError, KeyError) as e:
                logger.error("Data format error leaving thread: %s", str(e))
                return False

    async def get_thread_permissions(
        self, thread_id: str, user_id: str
    ) -> Dict[str, bool]:
        """Get user permissions for a specific thread."""
        pool = self.get_pool()

        async with pool.acquire() as connection:
            try:
                query = """
                    SELECT metadata FROM public.thread 
                    WHERE thread_id = $1
                """
                row = await connection.fetchrow(query, thread_id)

                if not row:
                    return {"read": False, "write": False}

                metadata = (
                    json.loads(row["metadata"])
                    if isinstance(row["metadata"], str)
                    else row["metadata"]
                )

                is_owner = metadata.get("owner") == user_id
                is_shared_with = user_id in metadata.get("shared_with", [])

                # Check write permissions
                write_permissions = metadata.get("write_permissions", {})
                has_write_permission = write_permissions.get(user_id, False)

                return {
                    "read": is_owner or is_shared_with,
                    "write": is_owner or (is_shared_with and has_write_permission),
                    "is_owner": is_owner,
                    "is_shared": is_shared_with and not is_owner,
                }

            except asyncpg.PostgresError as e:
                logger.error("Database error getting thread permissions: %s", str(e))
                return {"read": False, "write": False}
            except (json.JSONDecodeError, KeyError) as e:
                logger.error("Data format error getting thread permissions: %s", str(e))
                return {"read": False, "write": False}

    async def get_thread_shared_users(
        self, thread_id: str, requesting_user_id: str
    ) -> list[dict]:
        """Get list of users who have access to a thread."""
        pool = self.get_pool()
        async with pool.acquire() as connection:
            try:
                query = """
                    SELECT metadata 
                    FROM public.thread 
                    WHERE thread_id = $1
                """

                row = await connection.fetchrow(query, thread_id)
                if not row:
                    logger.warning("Thread %s not found", thread_id)
                    return []

                metadata = (
                    json.loads(row["metadata"])
                    if isinstance(row["metadata"], str)
                    else row["metadata"]
                )

                # Check if requesting user has access to this thread
                owner_id = metadata.get("owner")
                shared_with = metadata.get("shared_with", [])

                if (
                    requesting_user_id != owner_id
                    and requesting_user_id not in shared_with
                ):
                    logger.warning(
                        "User %s does not have access to thread %s",
                        requesting_user_id,
                        thread_id,
                    )
                    return []

                shared_users = []

                # Add owner
                if owner_id:
                    shared_users.append(
                        {
                            "user_id": owner_id,
                            "read": True,
                            "write": True,
                            "is_owner": True,
                        }
                    )

                # Add shared users (with individual permissions)
                write_permissions = metadata.get("write_permissions", {})
                for user_id in shared_with:
                    has_write = write_permissions.get(user_id, False)
                    shared_users.append(
                        {
                            "user_id": user_id,
                            "read": True,
                            "write": has_write,
                            "is_owner": False,
                        }
                    )

                return shared_users

            except asyncpg.PostgresError as e:
                logger.error("Database error getting shared users: %s", str(e))
                return []
            except (json.JSONDecodeError, KeyError) as e:
                logger.error("Data format error getting shared users: %s", str(e))
                return []


# Global database service instance
database_service = DatabaseService()
