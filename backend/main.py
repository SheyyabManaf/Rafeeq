import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from opentelemetry import trace

from middleware import setup_middleware
from routes import health, upload, threads, collection, users
from routes import registry, developer
from services.database_assistant_service import database_assistant_service
from services.database_service import database_service
from services.graph_sync_service import graph_sync_service
from services.mysql_service import mysql_service
from services.rag_service import rag_service
from services.simple_assistant_service import SimpleAssistantFileService
from tracing import init_tracer

# Setup logging
root_logger = logging.getLogger()
if not root_logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
root_logger.setLevel(logging.INFO)

# Suppress verbose Azure SDK HTTP request/response logs
# logging.getLogger("azure.core.pipeline.policies.http_logging_policy").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
tracer = trace.get_tracer(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Application lifespan - handles startup and shutdown events."""
    # Startup
    logger.info("Starting up Rafeeq Backend API")
    await database_service.initialize()
    await rag_service.initialize()

    try:
        await mysql_service.initialize()
        logger.info("MySQL service initialized successfully")
    except Exception as e:
        logger.warning("MySQL service initialization failed (continuing without MySQL): %s", str(e))

    # Initialize Simple Assistant File Service (ensures indexer exists)
    try:
        SimpleAssistantFileService()
        logger.info("Simple Assistant File Service initialized successfully")
    except Exception as e:
        logger.warning("Simple Assistant File Service initialization failed: %s", str(e))

    # Initialize Database Assistant Service (ensures database assistant index exists)
    await database_assistant_service.initialize()

    # Start graph user sync (non-blocking background task)
    graph_sync_service.start_periodic()

    yield

    # Shutdown
    logger.info("Shutting down Rafeeq Backend API")
    graph_sync_service.stop_periodic()
    await database_service.cleanup()
    await mysql_service.cleanup()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    api = FastAPI(title="Rafeeq Backend API", lifespan=lifespan)

    # Initialize OpenTelemetry tracing with FastAPI instrumentation
    init_tracer(api)

    # Setup middleware
    setup_middleware(api)

    # API ENDPOINTS
    api.include_router(health.router, tags=["health"])
    api.include_router(upload.router, tags=["upload files"])
    api.include_router(threads.router, tags=["threads"])
    api.include_router(collection.router, tags=["collection"])
    api.include_router(users.router, tags=["users"])
    api.include_router(registry.router, tags=["registry"])
    api.include_router(developer.router, tags=["developer"])

    # Front Door compatibility endpoints
    api.include_router(health.router, prefix="/backend", tags=["health"])
    api.include_router(upload.router, prefix="/backend", tags=["upload files"])
    api.include_router(threads.router, prefix="/backend", tags=["threads"])
    api.include_router(collection.router, prefix="/backend", tags=["collection"])
    api.include_router(users.router, prefix="/backend", tags=["users"])
    api.include_router(registry.router, prefix="/backend", tags=["registry"])
    api.include_router(developer.router, prefix="/backend", tags=["developer"])

    return api


app = create_app()

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8081)
