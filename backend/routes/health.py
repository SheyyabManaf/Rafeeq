from fastapi import APIRouter
from services.database_service import database_service
from services.mysql_service import mysql_service
from models.user import UserCreate, UserUpdate

router = APIRouter()


@router.get("/health")
def health():
    """Health check endpoint."""
    return {"status": "ok"}


@router.get("/health/database")
async def health_database():
    """Database health check endpoint for both PostgreSQL and MySQL."""

    # Check PostgreSQL
    postgres_status = "unknown"
    try:
        pool = database_service.get_pool()
        if pool:
            async with pool.acquire() as connection:
                result = await connection.fetchval("SELECT 1")
                postgres_status = "healthy" if result == 1 else "unhealthy"
    except Exception:
        postgres_status = "unhealthy"

    # Check MySQL
    mysql_result = await mysql_service.health_check()
    mysql_status = mysql_result["status"]

    overall_status = (
        "healthy"
        if postgres_status == "healthy" and mysql_status == "healthy"
        else "degraded"
    )

    return {
        "status": overall_status,
        "databases": {"postgresql": postgres_status, "mysql": mysql_status},
    }


@router.get("/health/mysql")
async def health_mysql():
    """mysql health check"""
    if not mysql_service.is_ready:
        return {
            "service": "mysql",
            "status": "not_ready",
            "message": "MySQL service not initialized",
        }

    try:
        mysql_result = await mysql_service.health_check()
        return mysql_result
    except Exception as e:
        return {
            "service": "mysql",
            "status": "unhealthy",
            "message": f"MySQL error: {str(e)}",
        }

# Test endpoints
@router.get("/health/users")
async def health_users():
    if not mysql_service.is_ready:
        return {
            "service": "users",
            "status": "not_ready",
            "message": "MySQL service not initialized",
        }

    try:
        users = await mysql_service.list_users(limit=10)
        return {
            "service": "users",
            "status": "healthy",
            "message": "User data accessible",
            "sample_users": users,
        }
    except Exception as e:
        return {
            "service": "users",
            "status": "unhealthy",
            "message": f"User data error: {str(e)}",
        }


@router.post("/health/test/users")
async def test_create_user(user_data: UserCreate):
    if not mysql_service.is_ready:
        return {"status": "error", "message": "MySQL service not initialized"}
    
    try:
        user = await mysql_service.create_user(user_data)
        return {"status": "success", "user": user}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.get("/health/test/users")
async def test_list_users(offset: int = 0, limit: int = 100):
    if not mysql_service.is_ready:
        return {"status": "error", "message": "MySQL service not initialized"}
    
    try:
        users = await mysql_service.list_users(offset=offset, limit=limit)
        return {"status": "success", "count": len(users), "users": users}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.get("/health/test/users/{user_id}")
async def test_get_user(user_id: int):
    if not mysql_service.is_ready:
        return {"status": "error", "message": "MySQL service not initialized"}
    
    try:
        user = await mysql_service.get_user(user_id=user_id)
        return {"status": "success", "user": user}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.put("/health/test/users/{user_id}")
async def test_update_user(user_id: int, user_data: UserUpdate):
    if not mysql_service.is_ready:
        return {"status": "error", "message": "MySQL service not initialized"}
    
    try:
        user = await mysql_service.update_user(user_id, user_data)
        return {"status": "success", "user": user}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.delete("/health/test/users/{user_id}")
async def test_delete_user(user_id: int):
    if not mysql_service.is_ready:
        return {"status": "error", "message": "MySQL service not initialized"}
    
    try:
        await mysql_service.delete_user(user_id)
        return {"status": "success", "message": f"User {user_id} deleted"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# Debug endpoints
@router.get("/health/debug/mysql-config")
async def debug_mysql_config():
    """Debug endpoint: Show MySQL configuration (sanitized)."""
    from environment import environment
    
    mysql_uri = environment.MYSQL_URI or ""
    
    # Sanitize the connection string to hide password
    sanitized_uri = mysql_uri
    if "@" in sanitized_uri and ":" in sanitized_uri:
        # Hide password in format: mysql://user:password@host
        parts = sanitized_uri.split("@")
        if len(parts) == 2:
            user_pass = parts[0].split("://")
            if len(user_pass) == 2:
                protocol = user_pass[0]
                user = user_pass[1].split(":")[0] if ":" in user_pass[1] else user_pass[1]
                sanitized_uri = f"{protocol}://{user}:****@{parts[1]}"
    
    return {
        "mysql_uri_set": bool(mysql_uri),
        "mysql_uri_sanitized": sanitized_uri if mysql_uri else "NOT_SET",
        "mysql_service_ready": mysql_service.is_ready,
        "has_engine": mysql_service._engine is not None,
        "has_session_factory": mysql_service._session_factory is not None,
    }


@router.get("/health/debug/mysql-raw-query")
async def debug_mysql_raw_query():
    """Debug endpoint: Execute a raw SELECT 1 query."""
    if not mysql_service._engine:
        return {
            "status": "error",
            "message": "MySQL engine not initialized",
            "is_ready": mysql_service.is_ready,
        }
    
    try:
        from sqlalchemy import text
        async with mysql_service._engine.connect() as conn:
            result = await conn.execute(text("SELECT 1 as test"))
            row = result.fetchone()
            return {
                "status": "success",
                "query": "SELECT 1",
                "result": row[0] if row else None,
                "message": "Raw query executed successfully"
            }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e),
            "error_type": type(e).__name__,
        }


@router.get("/health/debug/mysql-tables")
async def debug_mysql_tables():
    """Debug endpoint: Check if users table exists."""
    if not mysql_service._engine:
        return {
            "status": "error",
            "message": "MySQL engine not initialized",
        }
    
    try:
        from sqlalchemy import text
        async with mysql_service._engine.connect() as conn:
            # Check if users table exists
            result = await conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_schema = DATABASE() AND table_name = 'users'"
            ))
            count = result.scalar()
            table_exists = (count or 0) > 0
            
            # Get all tables
            result = await conn.execute(text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = DATABASE()"
            ))
            tables = [row[0] for row in result.fetchall()]
            
            return {
                "status": "success",
                "users_table_exists": table_exists,
                "all_tables": tables,
                "table_count": len(tables),
            }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e),
            "error_type": type(e).__name__,
        }


@router.get("/health/debug/mysql-connection")
async def debug_mysql_connection():
    """Debug endpoint: Test MySQL connection with detailed error info."""
    from environment import environment
    
    mysql_uri = environment.MYSQL_URI
    
    if not mysql_uri:
        return {
            "status": "error",
            "message": "MYSQL_URI environment variable not set",
            "checks": {
                "env_var_set": False,
                "engine_created": False,
                "connection_test": False,
            }
        }
    
    checks: dict = {
        "env_var_set": True,
        "engine_created": mysql_service._engine is not None,
        "session_factory_created": mysql_service._session_factory is not None,
        "connection_test": False,
        "table_creation": False,
    }
    
    errors = []
    
    # Try to connect
    if mysql_service._engine:
        try:
            from sqlalchemy import text
            async with mysql_service._engine.connect() as conn:
                result = await conn.execute(text("SELECT VERSION()"))
                version = result.scalar()
                checks["connection_test"] = True
                checks["mysql_version"] = str(version) if version else "unknown"
        except Exception as e:
            errors.append({
                "step": "connection_test",
                "error": str(e),
                "error_type": type(e).__name__,
            })
    
    # Check if tables were created
    if checks["connection_test"]:
        try:
            from sqlalchemy import text
            async with mysql_service._engine.connect() as conn:
                result = await conn.execute(text(
                    "SELECT COUNT(*) FROM information_schema.tables "
                    "WHERE table_schema = DATABASE()"
                ))
                table_count = result.scalar()
                checks["table_creation"] = (table_count or 0) > 0
                checks["table_count"] = int(table_count) if table_count else 0
        except Exception as e:
            errors.append({
                "step": "table_check",
                "error": str(e),
                "error_type": type(e).__name__,
            })
    
    return {
        "status": "success" if checks["connection_test"] else "error",
        "checks": checks,
        "errors": errors,
        "is_ready": mysql_service.is_ready,
    }