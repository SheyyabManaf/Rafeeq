import asyncio
import logging
import os
import time
from typing import Dict, Any

from azure.storage.blob import BlobServiceClient
from environment import environment
from fastapi import UploadFile
from opentelemetry import trace

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class BlobService:
    """Azure blob service for handling file uploads."""

    def __init__(self):
        self.blob_service_client = None
        if not environment.BLOB_CONNECTION_STRING:
            logger.warning("BLOB_CONNECTION_STRING is not set. Blob storage functionality will be unavailable.")
            return

        try:
            self.blob_service_client = BlobServiceClient.from_connection_string(
                environment.BLOB_CONNECTION_STRING
            )
        except Exception as e:
            logger.error("Failed to initialize blob service: %s", str(e))
            logger.warning("Blob storage functionality will be unavailable.")

    async def ensure_container_exists(self, container_name: str) -> None:
        """Ensure that a blob container exists, create if it doesn't."""
        if not self.blob_service_client:
            logger.warning("Blob service client is not initialized. Cannot ensure container exists.")
            return

        try:
            container_client = self.blob_service_client.get_container_client(
                container_name
            )
            await asyncio.to_thread(container_client.create_container)
        except Exception:
            pass  # already exists

    async def handle_single_upload(
        self, user_id: str, file: UploadFile
    ) -> Dict[str, Any]:
        """Handle upload of a single file to blob storage."""
        result: Dict[str, Any] = {"filename": file.filename}

        if not self.blob_service_client:
            result["status"] = "failed"
            result["reason"] = "Blob service is not available"
            return result

        if not user_id:
            result["status"] = "failed"
            result["reason"] = "User ID is required"
            return result

        if not file.filename:
            result["status"] = "failed"
            result["reason"] = "Filename is required"
            return result

        container_name = user_id
        blob_path = file.filename

        try:
            # Check file size
            file_size = os.fstat(file.file.fileno()).st_size
            if file_size > 100 * 1024 * 1024:  # 100MB limit
                result["status"] = "failed"
                result["reason"] = "File too large"
                return result

            # Get blob client
            container_client = self.blob_service_client.get_container_client(
                container_name
            )
            await self.ensure_container_exists(container_name)
            blob_client = container_client.get_blob_client(blob_path)

            # Upload with tracing
            with tracer.start_as_current_span("upload_to_blob"):
                start_time = time.time()

                try:
                    await asyncio.wait_for(
                        asyncio.to_thread(
                            lambda: blob_client.upload_blob(
                                file.file,
                                overwrite=True,
                                metadata={"owner": user_id},
                            )
                        ),
                        timeout=environment.BLOB_UPLOAD_TIMEOUT,
                    )
                except asyncio.TimeoutError:
                    result["status"] = "failed"
                    result["reason"] = "Upload timed out"
                    return result
                except Exception:
                    logger.exception("Blob upload error for %s", file.filename)
                    result["status"] = "failed"
                    result["reason"] = "Upload failed"
                    return result

                elapsed = round(time.time() - start_time, 4)

            logger.info("Uploaded %s in %ss", file.filename, elapsed)

            result["status"] = "uploaded"
            result["time"] = elapsed
            return result

        except Exception:
            logger.exception("Unexpected error with file %s", file.filename)
            result["status"] = "failed"
            result["reason"] = "Unknown error"
            return result


# Global blob service instance
blob_service = BlobService()
