import asyncio
from typing import List
from fastapi import APIRouter, File, UploadFile, Form, Request

from middleware import get_user_id
from services.blob_service import blob_service

router = APIRouter()


@router.post("/upload")
async def upload_files(
    request: Request,
    files: List[UploadFile] = File(...),
    user_id: str = Form(None),
):
    """Upload multiple files to blob storage."""
    authenticated_user_id = get_user_id(request)
    container_name = authenticated_user_id or user_id
    if not container_name:
        raise ValueError(
            "User ID must be provided either in the request or as a form field."
        )
    await blob_service.ensure_container_exists(container_name)

    # Upload files to blob storage
    tasks = [blob_service.handle_single_upload(container_name, file) for file in files]
    results = await asyncio.gather(*tasks)

    uploaded = [r["filename"] for r in results if r["status"] == "uploaded"]
    failed = [r for r in results if r["status"] != "uploaded"]

    return {
        "uploaded": uploaded,
        "failed": failed,
        "status": "partial" if failed else "success",
        "user_id": container_name,
    }
