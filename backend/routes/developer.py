import json
import logging
import os
import uuid
from typing import List

from fastapi import APIRouter, Body, Depends, Request, File, UploadFile, Form, HTTPException
from fastapi.responses import Response
from langgraph_sdk import get_client
from middleware import require_developer, get_user_info, get_user_token
from routes._common import (
    validate_assistant_config,
    check_assistant_exists_in_langgraph,
    create_assistant_in_langgraph,
    register_assistant_in_registry,
    get_simple_assistant_auth_headers,
)
from services.graph_iam_service import graph_service
from services.simple_assistant_service import get_simple_assistant_service

logger = logging.getLogger(__name__)

# Connect to LangGraph server
simple_assistant_client = get_client(
    url=os.getenv("SIMPLE_ASSISTANT_ENDPOINT", "http://localhost:8124")
)

router = APIRouter(dependencies=[Depends(require_developer)])


def create_developer_assistant_metadata(
        config: dict, user_name: str, user_email: str, user_id: str, assistant_name: str
) -> dict:
    """
    Create metadata object for the assistant using provided user information.
    This is used by the developer endpoint to create metadata with custom user info.

    Args:
        config: The assistant configuration dictionary
        user_name: Name of the user (from config, not from request)
        user_email: Email of the user (from config, not from request)
        user_id: ID of the user (from config, not from request)
        assistant_name: Name of the assistant

    Returns:
        Metadata dictionary for the assistant
    """
    logger.debug("Creating metadata for developer assistant registration")

    # Get manager information from config if provided, otherwise use owner info
    manager_info = config.get("manager", {})
    manager_name = manager_info.get("name", user_name)
    manager_email = manager_info.get("email", user_email)

    metadata = {
        "bu": config.get("bu"),
        "greeting": config.get("greeting", "hello"),
        "nicknames": config.get("nicknames", [assistant_name]),
        "simple_assistant": "true",
        "public": config.get("public", "false"),
        "cci": config.get("cci", config.get("CCI", "green")),
        "shared_users": config.get("shared_users", []),
        "shared_groups": config.get("shared_groups", []),
        "owner": {
            "name": user_name,
            "email": user_email,
            "id": user_id,
        },
        "manager": {
            "name": manager_name,
            "email": manager_email,
        },
        "indexing_status": "indexing",
    }

    return metadata


@router.post("/developer/simple_assistant/register")
async def register_simple_assistant_dev(request: Request, config: dict = Body(...)):
    """
    Developer endpoint to register a simple assistant with custom user information.
    This endpoint bypasses automatic author/manager population and uses user information
    provided in the config file instead.
    
    Requires developer role to access.
    
    Args:
        request: Request object to verify developer role
        config: Configuration dictionary for the assistant, must include:
            - config.user_name: Name of the user to register as owner
            - config.user_email: Email of the user to register as owner
            - config.user_id: ID of the user to register as owner
            
    Returns:
        Dictionary with registration results
    """
    results = []

    # Extract config and user info from request body
    assistant_config = config.get("config")
    user_name = config.get("user_name")
    user_email = config.get("user_email")
    user_id = config.get("user_id")

    # Validate required user fields
    if not user_name or not user_email or not user_id:
        logger.warning("Missing required user fields in developer registration request")
        return Response(
            content=json.dumps({
                "status": "failed",
                "reason": "Missing required fields: user_name, user_email, and user_id must be provided in the request body"
            }),
            status_code=400,
            media_type="application/json"
        )

    logger.info(
        f"Developer registering simple assistant: {assistant_config.get('name', 'unnamed')} for owner: {user_id}"
    )

    user_token = get_user_token(request)
    assistant_auth_headers = get_simple_assistant_auth_headers(user_token)

    # Step 1: Validate assistant config
    is_valid, error_response = validate_assistant_config(assistant_config)
    if not is_valid:
        logger.warning(
            f"Assistant configuration validation failed: {error_response.get('reason', 'Unknown reason') if error_response else 'Unknown error'}"
        )
        return error_response

    # Step 2: BYPASSED - Not adding auth and manager info automatically
    # The config should already contain any needed author/manager information

    # Step 3: Check if assistant exists in langgraph server
    assistant_name = assistant_config.get("name")
    try:
        exists, existing_assistants = await check_assistant_exists_in_langgraph(
            assistant_name,
            auth_headers=assistant_auth_headers,
        )
        if exists:
            logger.error(f"Assistant with name '{assistant_name}' already exists")
            return Response(
                content=json.dumps({
                    "status": "failed",
                    "reason": f"Assistant with name '{assistant_name}' already exists in server"
                }),
                status_code=409,
                media_type="application/json"
            )
    except Exception as e:
        error_msg = str(e)
        if "Failed to connect to LangGraph server" in error_msg:
            return Response(
                content=json.dumps({
                    "status": "failed",
                    "reason": error_msg
                }),
                status_code=503,
                media_type="application/json"
            )
        return {
            "status": "failed",
            "reason": error_msg,
        }

    # Step 4: Create the metadata object using provided user information
    metadata = create_developer_assistant_metadata(
        assistant_config, user_name, user_email, user_id, assistant_name
    )
    graph_id = "Database Assistant" if assistant_config.get("db_type") else "Simple Assistant"

    # Step 5: Create the assistant in the langgraph server
    try:
        assistant_id = str(uuid.uuid4())
        assistant = await create_assistant_in_langgraph(
            assistant_id=assistant_id,
            assistant_name=assistant_name,
            config=assistant_config,
            metadata=metadata,
            graph_id=graph_id,
            auth_headers=assistant_auth_headers,
        )
    except Exception as e:
        logger.error(f"Failed to create assistant: {str(e)}")
        raise

    # Step 6: Register the agent in the registry
    await register_assistant_in_registry(
        assistant_id=assistant_id,
        assistant_name=assistant_name,
        config=assistant_config,
        metadata=metadata,
        user_id=user_id,
        results=results
    )

    # Add assistant details to results
    logger.info(f"Developer assistant registration complete: {assistant_id}")
    results.append(
        {
            "assistant_id": assistant_id,
            "name": assistant_name,
            "status": "created",
            "version": assistant.get("version", "1.0"),
            "indexing_status": "indexing",
        }
    )

    return results


@router.post("/developer/simple_assistant/{assistant_id}/files/upload")
async def upload_assistant_files_dev(
        request: Request,
        assistant_id: str,
        files: List[UploadFile] = File(...),
        owner_id: str = Form(...),
        run_indexer: str = Form("true")
):
    """
    Developer endpoint to upload files for a Simple Assistant.
    
    Unlike the regular upload endpoint, this allows developers to upload files
    for assistants they don't own. However, the provided owner_id must match
    the assistant's actual owner_id.
    
    Requires developer role to access.
    
    Args:
        request: Request object (for user info)
        assistant_id: ID of the assistant
        files: List of files to upload
        owner_id: Owner ID provided by the developer (must match assistant's owner)
        run_indexer: Whether to run the indexer after uploading files (default: "true")
        
    Returns:
        Dictionary with upload results
    """
    user_id, user_email, user_name = get_user_info(request)
    user_token = get_user_token(request)
    auth_headers = get_simple_assistant_auth_headers(user_token)
    logger.info(f"Developer {user_id} uploading {len(files)} files for assistant {assistant_id}, owner {owner_id}")

    # Validate that the provided owner_id matches the assistant's actual owner_id
    try:
        assistant = await simple_assistant_client.assistants.get(assistant_id=assistant_id, headers=auth_headers)
        assistant_owner_id = assistant.get("metadata", {}).get("owner", {}).get("id")

        if not assistant_owner_id:
            logger.error(f"Assistant {assistant_id} has no owner_id in metadata")
            raise HTTPException(status_code=404, detail="Assistant owner information not found")

        if assistant_owner_id != owner_id:
            logger.warning(
                f"Developer {user_id} provided owner_id {owner_id} but assistant {assistant_id} is owned by {assistant_owner_id}"
            )
            raise HTTPException(
                status_code=403,
                detail=f"Provided owner_id does not match assistant's owner."
            )

        logger.info(f"Owner validation passed: provided owner_id {owner_id} matches assistant owner")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to validate assistant ownership: {str(e)}")
        raise HTTPException(status_code=404, detail="Assistant not found")

    results = []

    try:
        simple_assistant_service = get_simple_assistant_service()
        await simple_assistant_service.upload_files(
            assistant_id=assistant_id,
            owner_id=owner_id,
            files=files,
            results=results,
            run_indexer=run_indexer
        )

        success_count = sum(1 for r in results if r.get("status") == "uploaded")
        failed_count = len(results) - success_count

        logger.info(f"Developer upload complete: {success_count} success, {failed_count} failed")

        return {
            "status": "complete",
            "total": len(results),
            "successful": success_count,
            "failed": failed_count,
            "results": results
        }

    except Exception as e:
        logger.error(f"Developer upload failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")


@router.get("/developer/users/search")
async def search_users_by_name(q: str = ""):
    """Search Azure AD users by display name."""
    q = q.strip()
    if len(q) < 2:
        raise HTTPException(status_code=400, detail="Query must be at least 2 characters")

    try:
        users = graph_service.search_users_by_name(q)
        return {"status": "success", "count": len(users), "users": users}
    except Exception as e:
        logger.error(f"Failed to search users for '{q}': {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {e}")


@router.get("/developer/users/{email}/manager")
async def get_user_manager(email: str):
    """Get a user's manager from Microsoft Graph."""
    try:
        manager = graph_service.get_user_manager(email)
        if not manager:
            raise HTTPException(status_code=404, detail=f"No manager found for '{email}'")
        return {"status": "success", "email": email, "manager": manager}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get manager for '{email}': {e}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve manager: {e}")


@router.get("/developer/groups/{group_name}/members")
async def get_group_members(group_name: str):
    """
    Developer endpoint to get group member information by providing a group name.
    
    Uses the GraphService class to query Microsoft Graph API for group members.
    
    Requires developer role to access.
    
    Args:
        group_name: The display name of the Azure AD group
        
    Returns:
        Dictionary with group member information including email, oid, and name
    """
    logger.info(f"Developer requesting members for group: {group_name}")

    try:
        members = graph_service.get_group_members(group_name)

        logger.info(f"Retrieved {len(members)} members from group '{group_name}'")

        return {
            "status": "success",
            "group_name": group_name,
            "member_count": len(members),
            "members": members
        }

    except Exception as e:
        logger.error(f"Failed to get group members for '{group_name}': {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve group members: {str(e)}"
        )


@router.get("/developer/users/by-email/{email}")
async def get_user_oid_by_email(email: str):
    """
    Developer endpoint to get the OID (Object ID) of a user by providing an email.
    
    Uses the GraphService class to query Microsoft Graph API for user information.
    
    Requires developer role to access.
    
    Args:
        email: The email address or userPrincipalName of the user
        
    Returns:
        Dictionary with user's OID, email, and name
    """
    logger.info(f"Developer requesting OID for email: {email}")

    try:
        user_info = graph_service.get_user_by_email(email)

        if not user_info:
            logger.warning(f"User with email '{email}' not found")
            raise HTTPException(
                status_code=404,
                detail=f"User with email '{email}' not found"
            )

        oid = user_info.get("id")
        name = user_info.get("displayName")
        user_email = user_info.get("mail") or user_info.get("userPrincipalName")

        logger.info(f"Retrieved OID for email '{email}': {oid}")

        return {
            "status": "success",
            "email": user_email,
            "oid": oid,
            "name": name
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get OID for email '{email}': {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve user OID: {str(e)}"
        )
