import json
import logging
import os
import re
import uuid

import msal
from fastapi import Request
from httpx import ConnectError
from langgraph_sdk import get_client
from middleware import get_user_info, get_user_token
from opentelemetry import trace
from services.graph_iam_service import graph_service
from services.registry_service import agent_registry, a2a_client
from services.sharepoint_service import SharePointService
from services.simple_assistant_service import get_simple_assistant_service
from utils.api.assistant_builder import assistant_builder_client
from utils.encryption.encryption import encrypt, decrypt

# Setup logging
logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

# Connect to LangGraph server
simple_assistant_client = get_client(
    url=os.getenv("SIMPLE_ASSISTANT_ENDPOINT", "http://localhost:8124")
)


def sanitize_runtime_assistant_name(name: str | None) -> str:
    """Normalize assistant runtime name to OpenAI-safe message name format."""
    raw = (name or "").strip()
    normalized = re.sub(r"\s+", "_", raw)
    normalized = re.sub(r"[<|\\/>]", "_", normalized)
    normalized = re.sub(r"_+", "_", normalized).strip("_")
    return normalized or "assistant"


def get_simple_assistant_auth_headers(user_token: str) -> dict:
    """Create Authorization headers for assistant-builder calls using OBO token when configured."""
    scope = os.getenv("SIMPLE_ASSISTANT_API_URI", "").strip()
    tenant_id = os.getenv("TENANT_ID", "").strip()
    client_id = os.getenv("CLIENT_ID", "").strip()
    client_secret = os.getenv("CLIENT_SECRET", "").strip()

    if not scope or not tenant_id or not client_id or not client_secret:
        logger.warning("SIMPLE_ASSISTANT_API_URI or auth settings missing; forwarding caller token to assistant service")
        return {"Authorization": f"Bearer {user_token}"}

    try:
        app = msal.ConfidentialClientApplication(
            client_id=client_id,
            client_credential=client_secret,
            authority=f"https://login.microsoftonline.com/{tenant_id}",
        )
        result = app.acquire_token_on_behalf_of(
            user_assertion=user_token,
            scopes=[scope],
        )

        access_token = result.get("access_token")
        if not access_token:
            error_desc = result.get("error_description") or result.get("error") or "unknown error"
            raise RuntimeError(f"OBO token acquisition failed: {error_desc}")

        return {"Authorization": f"Bearer {access_token}"}
    except Exception as exc:
        logger.error(f"Failed to acquire OBO token for assistant service: {exc}")
        raise


def normalize_a2a_scope(scope_or_client_id: str | None) -> str:
    """Normalize client id/scope input to a valid token scope for A2A auth."""
    raw = (scope_or_client_id or "").strip()
    if not raw:
        return "api://default/.default"
    if raw.startswith("api://"):
        return raw
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw if raw.endswith("/.default") else f"{raw.rstrip('/')}/.default"
    return f"api://{raw}/.default"


def normalize_a2a_server_url(server_url: str | None) -> str:
    """Normalize server URL to avoid duplicate/mismatch due to spaces or trailing slash."""
    return (server_url or "").strip().rstrip("/")


def acquire_obo_token_for_scope(user_token: str, scope: str) -> str:
    """Acquire OBO token for the requested scope using backend app credentials."""
    tenant_id = os.getenv("TENANT_ID", "").strip()
    client_id = os.getenv("CLIENT_ID", "").strip()
    client_secret = os.getenv("CLIENT_SECRET", "").strip()

    if not tenant_id or not client_id or not client_secret:
        raise RuntimeError("Missing TENANT_ID/CLIENT_ID/CLIENT_SECRET for OBO flow")

    app = msal.ConfidentialClientApplication(
        client_id=client_id,
        client_credential=client_secret,
        authority=f"https://login.microsoftonline.com/{tenant_id}",
    )

    result = app.acquire_token_on_behalf_of(
        user_assertion=user_token,
        scopes=[scope],
    )
    access_token = result.get("access_token")
    if not access_token:
        error_desc = result.get("error_description") or result.get("error") or "unknown error"
        raise RuntimeError(f"OBO token acquisition failed: {error_desc}")
    return access_token


def _matches_agent_type(agent: dict, agent_type: str | None) -> bool:
    if not agent_type or agent_type == "all":
        return True

    simple_assistant = str(agent.get("simple_assistant", "")).lower() == "true"
    if agent_type == "simple":
        return simple_assistant
    if agent_type == "a2a":
        return not simple_assistant
    return True


async def _get_type_filtered_page(
    limit: int,
    offset: int,
    q: str | None,
    agent_type: str,
    public_only: bool = False,
) -> dict:
    unpaged_results = await agent_registry.get_agents(public_only=public_only, q=q)
    filtered = []
    async for agent in unpaged_results:
        if _matches_agent_type(agent, agent_type):
            filtered.append(extract_agent_data(agent))

    return {
        "agents": filtered[offset:offset + limit],
        "total": len(filtered),
        "limit": limit,
        "offset": offset,
    }


def extract_agent_data(agent: dict) -> dict:
    logger.debug(f"Extracting data for agent: {agent.get('name')}")
    
    metadata = agent.get("metadata", {})
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except Exception:
            metadata = {}
    owner = {}
    if isinstance(metadata, dict):
        owner = metadata.get("owner", {})
    
    public_status = agent.get("public", "false") 
    if public_status is None and isinstance(metadata, dict):
        public_status = metadata.get("public", "false")
    if public_status is None:
        public_status = "false"
    
    indexing_status = _extract_indexing_status(agent, metadata)
    
    shared_users = []
    shared_groups = []
    if isinstance(metadata, dict):
        shared_users = metadata.get("shared_users", [])
        shared_groups = metadata.get("shared_groups", [])
    
    greeting = agent.get("greeting", "")
    if not greeting and isinstance(metadata, dict):
        greeting = metadata.get("greeting", "")
    
    return {
        "name": agent.get("name"),
        "description": agent.get("description", "No description available"),
        "greeting": greeting,
        "assistant_id": agent.get("assistant_id"),
        "simple_assistant": agent.get("simple_assistant"),
        "owner_id": agent.get("owner_id"),
        "creator": owner.get('email', "unknown"),
        "public": public_status,
        "indexing_status": indexing_status,
        "metadata": {
            "shared_users": shared_users,
            "shared_groups": shared_groups,
        },
    }


def extract_mine_tab_agent_data(agent: dict) -> dict:
    """Extract minimal agent data for Mine tab."""
    metadata = agent.get("metadata", {})
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except Exception:
            metadata = {}

    indexing_status = _extract_indexing_status(agent, metadata)
    greeting = agent.get("greeting", "")
    if not greeting and isinstance(metadata, dict):
        greeting = metadata.get("greeting", "")

    owner = metadata.get("owner", {}) if isinstance(metadata, dict) else {}

    return {
        "name": agent.get("name"),
        "description": agent.get("description", "No description available"),
        "greeting": greeting,
        "owner_id": agent.get("owner_id"),
        "creator": owner.get('email', "unknown"),
        "simple_assistant": agent.get("simple_assistant"),
        "assistant_id": agent.get("assistant_id"),
        "server_url": agent.get("server_url", ""),
        "indexing_status": indexing_status,
    }


def _extract_indexing_status(agent: dict, metadata: dict) -> str:
    raw_status = agent.get("indexing_status")
    if raw_status is None and isinstance(metadata, dict):
        raw_status = metadata.get("indexing_status")

    if raw_status in {"indexing", "ready", "failed"}:
        return raw_status

    is_simple_assistant = str(
        agent.get("simple_assistant") or metadata.get("simple_assistant", "false")
    ).lower() == "true"

    return "indexing" if is_simple_assistant else "ready"


def _get_agent_card_metadata(agent_card: dict | None) -> dict:
    metadata = agent_card.get("metadata", {}) if agent_card else {}
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except Exception:
            metadata = {}

    return metadata if isinstance(metadata, dict) else {}


def _get_stored_indexing_status(agent_card: dict | None) -> str | None:
    raw_status = _get_agent_card_metadata(agent_card).get("indexing_status")
    if raw_status in {"indexing", "ready", "failed"}:
        return raw_status
    return None


def _get_agent_status_context(agent_card: dict | None) -> tuple[bool, str | None]:
    metadata = _get_agent_card_metadata(agent_card)

    is_simple_assistant = str(
        (agent_card or {}).get("simple_assistant") or metadata.get("simple_assistant", "false")
    ).lower() == "true"
    owner_id = (agent_card or {}).get("owner_id") or metadata.get("owner", {}).get("id")

    return is_simple_assistant, owner_id


async def _get_simple_assistant_indexing_status(
    assistant_id: str,
    owner_id: str | None,
    simple_assistant_service,
) -> str | None:
    if not owner_id:
        return None

    try:
        indexing_complete = await simple_assistant_service.is_indexing_complete(
            assistant_id=assistant_id,
            owner_id=owner_id,
        )
        return "ready" if indexing_complete else "indexing"
    except Exception as completion_error:
        logger.warning(
            "Per-assistant indexing check failed for %s: %s",
            assistant_id,
            completion_error,
        )
        return None


async def _reconcile_simple_assistant_ready_status(
    assistant_id: str,
    agent_card: dict | None,
    current_status: str | None,
    simple_assistant_service=None,
) -> str | None:
    if current_status != "indexing":
        return current_status

    simple_assistant_flag, owner_id = _get_agent_status_context(agent_card)
    if not simple_assistant_flag:
        return current_status

    service = simple_assistant_service or get_simple_assistant_service()
    next_status = await _get_simple_assistant_indexing_status(
        assistant_id=assistant_id,
        owner_id=owner_id,
        simple_assistant_service=service,
    )

    if next_status and next_status != current_status:
        await _persist_indexing_status(assistant_id, next_status)
        return next_status

    return current_status


def _get_global_indexer_status(simple_assistant_service) -> str:
    indexer_status = simple_assistant_service.indexer_client.get_indexer_status(
        simple_assistant_service.index_name
    )
    last_result = indexer_status.last_result

    if not last_result or last_result.status == "inProgress":
        return "indexing"
    if last_result.status in ["transientFailure", "persistentFailure"]:
        return "failed"
    if last_result.status == "success":
        return "ready"

    logger.warning(
        "Unknown global indexer status '%s' for %s; treating as indexing",
        last_result.status,
        simple_assistant_service.index_name,
    )
    return "indexing"


async def _persist_indexing_status(assistant_id: str, status: str):
    """Update the indexing_status in the agent's blob card."""
    try:
        agent_card = await agent_registry.get_agent_by_id(assistant_id)
        if not agent_card:
            return

        metadata = agent_card.get("metadata", {})
        if isinstance(metadata, str):
            metadata = json.loads(metadata)

        if metadata.get("indexing_status") == status:
            return

        metadata["indexing_status"] = status
        agent_card["metadata"] = metadata

        results = []
        await agent_registry.update_agent_card(agent_card, results)

        if results and results[0].get("status_code") == 200:
            try:
                agent_registry.indexer_client.run_indexer(agent_registry.container_name)
            except Exception as indexer_error:
                logger.warning(
                    "Failed to trigger registry indexer after status update for %s: %s",
                    assistant_id,
                    indexer_error,
                )
            logger.info("Persisted indexing_status='%s' for agent %s", status, assistant_id)
        else:
            logger.warning("Failed to persist indexing_status for agent %s: %s", assistant_id, results)
    except Exception as e:
        logger.error("Error persisting indexing_status for %s: %s", assistant_id, e)


def validate_assistant_config(config: dict):
    """Validate the assistant configuration."""
    logger.debug(f"Validating assistant config: {config.get('name', 'unnamed')}")
    missing_fields = []

    if not config.get("greeting"):
        missing_fields.append("greeting")

    if not config.get("nicknames"):
        missing_fields.append("nicknames")

    if not config.get("cci"):
        missing_fields.append("cci")
    elif config.get("cci") not in ["yellow", "green", "red", "non-confidential"]:
        logger.warning(
            f"Invalid cci value: {config.get('cci')} for assistant: {config.get('name', 'unnamed')}"
        )
        return False, {
            "status": "failed",
            "reason": f"Invalid cci value: {config.get('cci')}. Allowed values are: yellow, green, red, non-confidential",
        }

    if not config.get("name"):
        missing_fields.append("name")

    if not config.get("description"):
        missing_fields.append("description")

    is_database_assistant = config.get("db_type") in ("mssql", "snowflake", "mysql")
    is_simple_assistant = config.get("db_type") is None
    system_prompt_missing = config.get("system_prompt") in (None, "")
    if is_simple_assistant and system_prompt_missing:
        missing_fields.append("system prompt")

    if config.get("db_type") == "snowflake":
        snowflake = config.get("snowflake")
        if not isinstance(snowflake, dict):
            return False, {"status": "failed", "reason": "snowflake configuration is required when db_type is 'snowflake'"}
        auth_type = snowflake.get("auth_type", "password")
        if auth_type not in ("password", "keypair", "oauth"):
            return False, {"status": "failed", "reason": f"Invalid snowflake auth_type: '{auth_type}'. Allowed values: password, keypair, oauth"}
        for field in ("snowflake_account", "snowflake_database"):
            if not snowflake.get(field):
                missing_fields.append(field)
        if auth_type == "password":
            for field in ("snowflake_username", "snowflake_password"):
                if not snowflake.get(field):
                    missing_fields.append(field)
        elif auth_type == "keypair":
            for field in ("snowflake_username", "snowflake_private_key"):
                if not snowflake.get(field):
                    missing_fields.append(field)
    elif config.get("db_type") == "mssql":
        mssql = config.get("mssql")
        if not isinstance(mssql, dict):
            return False, {"status": "failed", "reason": "mssql configuration is required when db_type is 'mssql'"}
        for field in ("mssql_database", "mssql_connection_string"):
            if not mssql.get(field):
                missing_fields.append(field)
    elif config.get("db_type") == "mysql":
        mysql = config.get("mysql")
        if not isinstance(mysql, dict):
            return False, {"status": "failed", "reason": "mysql configuration is required when db_type is 'mysql'"}
        for field in ("mysql_database", "mysql_connection_string"):
            if not mysql.get(field):
                missing_fields.append(field)

    if missing_fields:
        logger.warning(
            f"Missing fields in assistant config: {', '.join(missing_fields)} for assistant: {config.get('name', 'unnamed')}"
        )
        schema = {
            "name": "Assistant name",
            "description": "Assistant description",
            "system_prompt": "System prompt for the assistant",
            "greeting": "Greeting message",
            "nicknames": ["List of nicknames"],
            "cci": "Confidentiality classification (allowed values: yellow, green, red, non-confidential)",
            "note": "Author and manager information are automatically populated from your authenticated profile",
        }

        return False, {
            "status": "failed",
            "reason": f"Missing required fields: {', '.join(missing_fields)}",
            "schema": schema,
        }

    logger.debug(f"Assistant config validation successful for: {config.get('name', 'unnamed')}")
    return True, None


def encrypt_assistant_config(config: dict) -> dict:
    """Encrypt sensitive credential fields."""
    snowflake = config.get("snowflake")
    if isinstance(snowflake, dict):
        if snowflake.get("snowflake_password"):
            snowflake["snowflake_password"] = encrypt(snowflake["snowflake_password"])
        if snowflake.get("snowflake_private_key"):
            snowflake["snowflake_private_key"] = encrypt(snowflake["snowflake_private_key"])
        if snowflake.get("snowflake_private_key_passphrase"):
            snowflake["snowflake_private_key_passphrase"] = encrypt(snowflake["snowflake_private_key_passphrase"])

    mssql = config.get("mssql")
    if isinstance(mssql, dict) and mssql.get("mssql_connection_string"):
        mssql["mssql_connection_string"] = encrypt(mssql["mssql_connection_string"])

    mysql = config.get("mysql")
    if isinstance(mysql, dict) and mysql.get("mysql_connection_string"):
        mysql["mysql_connection_string"] = encrypt(mysql["mysql_connection_string"])

    return config


def decrypt_assistant_config(config: dict) -> dict:
    """Decrypt sensitive credential fields."""
    snowflake = config.get("snowflake")
    if isinstance(snowflake, dict):
        if snowflake.get("snowflake_password"):
            snowflake["snowflake_password"] = decrypt(snowflake["snowflake_password"])
        if snowflake.get("snowflake_private_key"):
            snowflake["snowflake_private_key"] = decrypt(snowflake["snowflake_private_key"])
        if snowflake.get("snowflake_private_key_passphrase"):
            snowflake["snowflake_private_key_passphrase"] = decrypt(snowflake["snowflake_private_key_passphrase"])

    mssql = config.get("mssql")
    if isinstance(mssql, dict) and mssql.get("mssql_connection_string"):
        mssql["mssql_connection_string"] = decrypt(mssql["mssql_connection_string"])

    mysql = config.get("mysql")
    if isinstance(mysql, dict) and mysql.get("mysql_connection_string"):
        mysql["mysql_connection_string"] = decrypt(mysql["mysql_connection_string"])

    return config


def add_auth_and_manager_info(config: dict, user_name: str, user_email: str, user_id: str) -> dict:
    """Add authentication and manager information to the assistant configuration."""
    logger.debug("Adding author and manager information to config")

    config["author"] = {
        "name": user_name,
        "email": user_email,
    }

    manager_info = config.get("manager") or {}
    manager_name = manager_info.get("name", "")
    manager_email = manager_info.get("email", "")

    if not manager_name or not manager_email:
        logger.debug("Manager information not provided, attempting to fetch from Graph API")
        try:
            graph_manager = graph_service.get_user_manager(user_email)
            if graph_manager and graph_manager.get("name") and graph_manager.get("email"):
                manager_name = graph_manager.get("name")
                manager_email = graph_manager.get("email")
                logger.info(f"Successfully retrieved manager from Graph API: {manager_name}")
            else:
                logger.debug("No valid manager found in Graph API, setting manager to null")
                manager_name = None
                manager_email = None
        except Exception as e:
            logger.warning(f"Failed to fetch manager from Graph API: {e}. Setting manager to null")
            manager_name = None
            manager_email = None

    config["manager"] = {
        "name": manager_name or None,
        "email": manager_email or None,
    }

    if "bu" not in config or not config["bu"]:
        config["bu"] = None
        logger.debug("BU not provided, setting to None")

    if "cci" not in config and "CCI" not in config:
        config["cci"] = "green"
        logger.debug(f"CCI not provided, setting default: {config['cci']}")

    return config


async def check_assistant_exists_in_langgraph(
    assistant_name: str,
    auth_headers: dict | None = None,
) -> tuple[bool, list]:
    """Check if an assistant with the given name already exists in the LangGraph server."""
    logger.debug("Checking if assistant exists in LangGraph server")

    try:
        all_assistants = []
        offset = 0
        page_size = 100
        while True:
            page = await simple_assistant_client.assistants.search(
                limit=page_size, offset=offset, headers=auth_headers,
            )
            all_assistants.extend(page)
            if len(page) < page_size:
                break
            offset += page_size

        existing_assistants = [assistant["name"] for assistant in all_assistants]
        logger.debug(f"Found {len(existing_assistants)} existing assistants")

        assistant_name_lower = sanitize_runtime_assistant_name(assistant_name).lower()
        existing_assistants_lower = [sanitize_runtime_assistant_name(name).lower() for name in existing_assistants]
        exists = assistant_name_lower in existing_assistants_lower

        return exists, existing_assistants

    except ConnectError as e:
        logger.error(f"Failed to connect to LangGraph server: {str(e)}")
        raise Exception(f"Failed to connect to LangGraph server: {str(e)}")
    except Exception as e:
        logger.error(f"Failed to retrieve existing assistants: {str(e)}")
        raise Exception(f"Failed to retrieve existing assistants: {str(e)}")


def create_assistant_metadata(config: dict, user_name: str, user_email: str, user_id: str, assistant_name: str,
                              sharepoint_url: str = None) -> dict:
    """Create metadata object for the assistant."""
    logger.debug("Creating metadata for the assistant")

    manager_info = config.get("manager") or {}
    manager_name = manager_info.get("name")
    manager_email = manager_info.get("email")

    sharepoint_sites = []
    if sharepoint_url:
        sharepoint_sites.append(sharepoint_url)

    metadata = {
        "bu": config.get("bu"),
        "greeting": config.get("greeting", "hello"),
        "nicknames": config.get("nicknames", [assistant_name]),
        "simple_assistant": "true",
        "public": config.get("public", "false"),
        "cci": config.get("cci", config.get("CCI", "green")),
        "shared_users": config.get("shared_users", []),
        "shared_groups": config.get("shared_groups", []),
        "sharepoint_sites": sharepoint_sites,
        "owner": {
            "name": user_name,
            "email": user_email,
            "id": user_id,
        },
        "manager": {
            "name": manager_name or None,
            "email": manager_email or None,
        },
        "indexing_status": "indexing",
    }

    return metadata


async def create_assistant_in_langgraph(
        assistant_id: str,
        assistant_name: str,
        config: dict,
        metadata: dict,
        graph_id: str = "Simple Assistant",
        auth_headers: dict | None = None,
) -> dict:
    """Create the assistant in the LangGraph server."""
    logger.info(f"Creating assistant in LangGraph server: {assistant_name}")

    runtime_name = sanitize_runtime_assistant_name(assistant_name)
    config['name'] = runtime_name
    try:
        assistant = await simple_assistant_client.assistants.create(
            graph_id=graph_id,
            config={
                "configurable": config,
            },
            name=runtime_name,
            metadata=metadata,
            assistant_id=assistant_id,
            headers=auth_headers,
        )

        logger.info(f"Successfully created assistant in LangGraph server: {assistant_id}")
        return assistant

    except Exception as e:
        logger.error(f"Failed to create assistant in LangGraph server: {str(e)}")
        raise


async def register_assistant_in_registry(
        assistant_id: str,
        assistant_name: str,
        config: dict,
        metadata: dict,
        user_id: str,
        results: list
) -> None:
    """Register the assistant in the agent registry."""
    logger.info("Registering assistant in the registry")

    agent_card = {
        "name": assistant_name,
        "description": config.get("description", f"Simple assistant created by {user_id}"),
        "greeting": config.get("greeting", ""),
        "assistant_id": assistant_id,
        "server_url": os.getenv("SIMPLE_ASSISTANT_ENDPOINT"),
        "owner_id": user_id,
        "metadata": metadata,
    }

    await agent_registry.upload_agent_card(agent_card, results, overwrite=True)

    logger.info("Triggering indexer for agent registration")
    try:
        agent_registry.indexer_client.run_indexer(agent_registry.container_name)
        logger.info("Indexer triggered successfully")
    except Exception as e:
        logger.error(f"Failed to trigger indexer: {str(e)}")
        for r in results:
            r["indexer_warning"] = f"Failed to trigger indexer: {str(e)}"


async def process_sharepoint_files_background(
        sharepoint_url: str,
        assistant_id: str,
        user_id: str,
        user_token: str,
        sharepoint_files: list[str] = None,
        allowed_extensions: set[str] | None = None,
        max_file_size_bytes: int | None = None,
):
    """Background task to download files from SharePoint and upload to blob storage."""
    try:
        logger.info(f"Starting background SharePoint file processing for assistant {assistant_id}")

        if not sharepoint_files:
            logger.info(f"No file IDs provided for assistant {assistant_id} — skipping SharePoint processing.")
            return

        sharepoint_service = await SharePointService.create(
            user_token=user_token,
            sharepoint_url=sharepoint_url,
            allowed_extensions=allowed_extensions,
            max_file_size_bytes=max_file_size_bytes,
        )

        results = await sharepoint_service.download_and_upload_to_blob(
            assistant_id=assistant_id,
            user_id=user_id,
            file_ids=sharepoint_files,
            sharepoint_url=sharepoint_url,
        )

        successful = results.get("successful", 0)
        failed = results.get("failed", 0)

        logger.info(
            f"Background SharePoint processing complete for assistant {assistant_id}: "
            f"{successful} successful, {failed} failed"
        )

        if successful > 0:
            try:
                logger.info(f"Triggering all indexers for assistant {assistant_id} after SharePoint file upload")
                simple_assistant_service = get_simple_assistant_service()
                simple_assistant_service._run_both_indexers()
                logger.info(f"All indexers triggered successfully for assistant {assistant_id}")
            except Exception as indexer_error:
                logger.error(f"Failed to trigger indexers for assistant {assistant_id}: {str(indexer_error)}")

    except Exception as e:
        logger.error(f"Background SharePoint processing failed for assistant {assistant_id}: {str(e)}")


async def delete_blob_files_background(
        assistant_id: str,
        owner_id: str,
        filenames: list[str],
        concurrency: int = 10,
) -> None:
    """Background task to soft-delete a batch of blob files for a Simple Assistant."""
    import asyncio

    logger.info(f"Starting background blob batch delete for assistant {assistant_id}: {len(filenames)} item(s)")

    try:
        simple_assistant_service = get_simple_assistant_service()

        async def expand_file_paths(ids: list[str]) -> tuple[list[str], list[str]]:
            base_prefix = f"{owner_id}/{assistant_id}/"
            file_paths: list[str] = []
            empty_folder_ids: list[str] = []
            for item_id in ids:
                if item_id.endswith("/"):
                    folder_prefix = f"{base_prefix}{item_id}"
                    found_any = False
                    async for blob in simple_assistant_service.async_container_client.list_blobs(
                        name_starts_with=folder_prefix,
                        include=["metadata"],
                    ):
                        metadata = blob.metadata or {}
                        if metadata.get("isDeleted", "false").lower() != "true":
                            found_any = True
                            file_paths.append(blob.name.replace(base_prefix, "", 1))
                    if not found_any:
                        empty_folder_ids.append(item_id)
                else:
                    file_paths.append(item_id)
            return file_paths, empty_folder_ids

        file_filenames, empty_folder_ids = await expand_file_paths(filenames)

        if not file_filenames and not empty_folder_ids:
            logger.info(f"Background blob batch delete: nothing to delete for assistant {assistant_id}")
            return

        async def delete_one(filename: str) -> tuple[str, dict]:
            async with semaphore:
                result = await simple_assistant_service.delete_file(
                    assistant_id=assistant_id,
                    owner_id=owner_id,
                    filename=filename,
                    run_indexer=False,
                )
                return filename, result

        semaphore = asyncio.Semaphore(concurrency)
        outcomes = await asyncio.gather(
            *[delete_one(fn) for fn in file_filenames], return_exceptions=True
        )

        # Trigger indexers once after batch delete
        try:
            simple_assistant_service._run_both_indexers()
            logger.info(f"Indexer triggered after batch delete for assistant {assistant_id}")
        except Exception as e:
            logger.warning(f"Failed to trigger indexer after batch delete for assistant {assistant_id}: {e}")

        successful = 0
        failed = 0
        for item in outcomes:
            if isinstance(item, Exception):
                failed += 1
                logger.error(f"Background blob batch delete error for assistant {assistant_id}: {item}")
            else:
                filename, result = item
                if result.get("status") == "deleted":
                    successful += 1
                else:
                    failed += 1
                    logger.warning(
                        f"Background blob batch delete: could not delete '{filename}' for assistant {assistant_id}: "
                        f"{result.get('reason', result.get('status', 'unknown'))}"
                    )

        logger.info(
            f"Background blob batch delete complete for assistant {assistant_id}: "
            f"{successful} successful, {len(empty_folder_ids)} empty folders, {failed} failed"
        )

    except Exception as e:
        logger.error(f"Background blob batch delete failed for assistant {assistant_id}: {str(e)}")


async def get_assistant_owner_id(assistant_id: str, headers: dict = None) -> str:
    """Helper to get the actual owner_id from an assistant's metadata."""
    assistant = await simple_assistant_client.assistants.get(assistant_id=assistant_id, headers=headers)
    return assistant.get("metadata", {}).get("owner", {}).get("id")


async def create_a2a_agent_card(server_url: str, request: Request, scope: str):
    """Create an A2A agent card from a server URL."""
    server_url = normalize_a2a_server_url(server_url)
    user_id, user_email, user_name = get_user_info(request)
    logger.info(f"Creating agent cards from server: {server_url} for owner: {user_id}")

    try:
        scope = normalize_a2a_scope(scope)
        logger.info(f"Constructed scope: {scope}")

        user_token = None
        try:
            user_token = get_user_token(request)
        except Exception as e:
            logger.warning(f"Could not get user token: {e}")

        auth_type = await a2a_client.determine_auth_type(server_url, user_token, scope)
        logger.info(f"Determined authentication type for {server_url}: {auth_type}")

        if auth_type == "app":
            try:
                managed_token = await a2a_client.get_managed_identity_token(scope)
                agent_card = await a2a_client.get_card(server_url, managed_token)
            except Exception as e:
                logger.warning(f"Failed to fetch with managed identity, trying without auth: {e}")
                agent_card = await a2a_client.get_card(server_url)
        elif auth_type == "user":
            try:
                if not user_token:
                    raise RuntimeError("Missing user token for user-level A2A auth")
                obo_token = acquire_obo_token_for_scope(user_token, scope)
                agent_card = await a2a_client.get_card(server_url, obo_token)
            except Exception as e:
                logger.warning(f"Failed to fetch with user auth, trying managed identity: {e}")
                try:
                    managed_token = await a2a_client.get_managed_identity_token(scope)
                    agent_card = await a2a_client.get_card(server_url, managed_token)
                except Exception as managed_error:
                    logger.warning(f"Managed identity fallback failed, trying without auth: {managed_error}")
                    agent_card = await a2a_client.get_card(server_url)
        else:
            agent_card = await a2a_client.get_card(server_url)
        
        card_dict = json.loads(agent_card.json())

        assistant_id = str(uuid.uuid4())
        card_dict["assistant_id"] = assistant_id
        card_dict["server_url"] = server_url

        if "url" in card_dict:
            del card_dict["url"]

        try:
            graph_manager = graph_service.get_user_manager(user_email)
            if graph_manager and graph_manager.get("name") and graph_manager.get("email"):
                manager_name = graph_manager.get("name")
                manager_email = graph_manager.get("email")
                logger.info(f"Successfully retrieved manager from Graph API for A2A agent: {manager_name}")
            else:
                logger.debug("No valid manager found in Graph API for A2A agent, setting manager to null")
                manager_name = None
                manager_email = None
        except Exception as e:
            logger.warning(f"Failed to fetch manager from Graph API for A2A agent: {e}. Setting manager to null")
            manager_name = None
            manager_email = None

        card_dict["greeting"] = ""
        card_dict["metadata"] = {
            "owner": {
                "id": user_id,
                "name": user_name,
                "email": user_email
            },
            "manager": {
                "name": manager_name or None,
                "email": manager_email or None
            },
            "bu": "General",
            "cci": "green",
            "simple_assistant": "false",
            "users": "null",
            "public": "false",
            "greeting": "",
            "auth_type": auth_type,
            "app_id_url": scope
        }

        logger.debug(
            f"Processed card for agent: {card_dict.get('name', 'unknown')} with auth_type: {auth_type}"
        )

        return card_dict
    except KeyError as ke:
        error_msg = f"Missing required field in agent card: {str(ke)}"
        logger.error(f"Error creating agent card from server {server_url}: {error_msg}")
        raise ValueError(error_msg)
    except Exception as e:
        logger.error(f"Error creating agent card from server {server_url}: {str(e)}")
        raise
