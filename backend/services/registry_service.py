import asyncio
import base64
import json
import logging
import os
import re
import time
from uuid import uuid4

import httpx
# A2A
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.types import Message, Part, Role, TextPart
from a2a.utils.message import get_message_text
from azure.core.exceptions import HttpResponseError
from azure.core.exceptions import ResourceExistsError
from azure.core.exceptions import ResourceNotFoundError
from azure.identity import DefaultAzureCredential
from azure.search.documents.aio import SearchClient
from azure.search.documents.indexes import SearchIndexerClient, SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchIndex,
    SimpleField,
    SearchableField,
    SearchField,
    SearchIndexerDataSourceConnection,
    SearchIndexerDataContainer,
    SearchIndexer,
    SearchIndexerDataSourceType,
    SearchIndexerSkillset,
    InputFieldMappingEntry,
    OutputFieldMappingEntry,
    FieldMapping,
    FieldMappingFunction,
    HighWaterMarkChangeDetectionPolicy,
    NativeBlobSoftDeleteDeletionDetectionPolicy,
    SemanticConfiguration,
    SemanticPrioritizedFields,
    SemanticField,
    SearchFieldDataType,
    AzureOpenAIEmbeddingSkill,
    VectorSearchProfile,
    VectorSearch,
    HnswAlgorithmConfiguration,
    SemanticSearch,
    IndexingParameters,
    IndexingParametersConfiguration,
    AzureOpenAIVectorizer,
    AzureOpenAIVectorizerParameters
)
from azure.storage.blob import BlobServiceClient
from environment import environment
from openai import AzureOpenAI
from opentelemetry import trace

# Configure logging to show INFO level messages
# logging.basicConfig(level=logging.INFO)
# logger = logging.getLogger(__name__)  # Get a logger instance


logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

class AgentRegistry:
    def __init__(self):
        if not environment.BLOB_CONNECTION_STRING:
            raise ValueError("BLOB_CONNECTION_STRING is not set")

        # Blob storage
        self.BLOB_UPLOAD_TIMEOUT = float(os.getenv("BLOB_UPLOAD_TIMEOUT", 30))
        self.blob_service_client = BlobServiceClient.from_connection_string(
            environment.BLOB_CONNECTION_STRING
        )
        self.container_name = self.index_name = "rag-agent-registry"
        self.container_client = self.blob_service_client.get_container_client(self.container_name)

        # AI Search
        self.AI_search_endpoint = os.getenv("AZURE_SEARCH_ENDPOINT", "")
        self.indexer_client = SearchIndexerClient(self.AI_search_endpoint, DefaultAzureCredential())
        self.index_client = SearchIndexClient(self.AI_search_endpoint, DefaultAzureCredential())
        self.search_client = SearchClient(endpoint=self.AI_search_endpoint,
                                     index_name=self.container_name,
                                     credential=DefaultAzureCredential()
                                     )

        # Embedding config
        self.azure_openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
        self.azure_openai_embedding_deployment = "openaiADA"
        self.embedding_client = AzureOpenAI(azure_ad_token_provider=DefaultAzureCredential(),
                                       azure_deployment=self.azure_openai_embedding_deployment)
        self.embedding_model_name = "text-embedding-ada-002"
        self.azure_openai_embedding_dimensions = 1536

        self.vector_search = VectorSearch(algorithms=[
            HnswAlgorithmConfiguration(
                name="rag-agent-registry-Hnsw"
            )
        ], profiles=[
            VectorSearchProfile(
                name="rag-agent-registry-HnswProfile",
                algorithm_configuration_name="rag-agent-registry-Hnsw",
                vectorizer_name="rag-agent-registry-Vectorizer"
            )
        ], vectorizers=[
            AzureOpenAIVectorizer(
                vectorizer_name="rag-agent-registry-Vectorizer",
                parameters=AzureOpenAIVectorizerParameters(
                    resource_url=self.azure_openai_endpoint,
                    deployment_name=self.azure_openai_embedding_deployment,
                    model_name=self.embedding_model_name,
                )
            )
        ])

        semantic_config = SemanticConfiguration(
            name="agent-registry-semantic-config",
            prioritized_fields=SemanticPrioritizedFields(
                title_field=SemanticField(field_name="name"),
                content_fields=[SemanticField(field_name="description")]
                # add SemanticField(field_name="system_prompt") if system prompt is needed
            )
        )
        self.semantic_search = SemanticSearch(configurations=[semantic_config])

        self.create_agent_registry()

    def indexer_exists(self) -> bool:
        try:
            self.indexer_client.get_indexer(self.container_name)
            return True
        except ResourceNotFoundError:
            return False

    def create_agent_registry(self):

        # Create container for registry
        try:
            self.container_client.create_container()
        except Exception as e:
            pass  ##TODO add better catch handling

        # if self.indexer_exists():
        #     print("Indexer already exists")

        # Create data source
        try:
            data_source = SearchIndexerDataSourceConnection(
                name=self.container_name,
                type=SearchIndexerDataSourceType.AZURE_BLOB,
                connection_string=os.getenv("BLOB_CONNECTION_STRING"),
                container=SearchIndexerDataContainer(name=self.container_name),
                # Policy to detect changes based on the blob's ETag
                data_change_detection_policy=HighWaterMarkChangeDetectionPolicy(
                    high_water_mark_column_name="metadata_storage_last_modified"
                ),
                # Policy to detect deletions based on the 'isDeleted' metadata field
                data_deletion_detection_policy=NativeBlobSoftDeleteDeletionDetectionPolicy()
            )
            self.indexer_client.create_or_update_data_source_connection(data_source)
            logger.info("Registry datasource created or updated")
        except Exception as e:
            logger.error("Failed to create registry datasource: %s", str(e))
            return None  ##TODO add better catch handling

        # Create index
        try:
            index = SearchIndex(
                name=self.container_name,
                fields=[
                    SimpleField(name="id", type="Edm.String", key=True, filterable=True),
                    SearchableField(name="name", type="Edm.String"),
                    SearchableField(name="nickname", type=SearchFieldDataType.Collection(SearchFieldDataType.String)),
                    SearchableField(name="description", type="Edm.String"),
                    # SearchableField(name="system_prompt", type="Edm.String"),
                    SearchField(name="nameVector", type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                                searchable=True, vector_search_dimensions=self.azure_openai_embedding_dimensions,
                                vector_search_profile_name="rag-agent-registry-HnswProfile"),
                    SearchField(name="descriptionVector",
                                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                                searchable=True, vector_search_dimensions=self.azure_openai_embedding_dimensions,
                                vector_search_profile_name="rag-agent-registry-HnswProfile"),
                    # SearchField(name="systemPromptVector",
                    #             type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                    #             searchable=True, vector_search_dimensions=self.azure_openai_embedding_dimensions,
                    #             vector_search_profile_name="rag-agent-registry-HnswProfile"),
                    SimpleField(name="metadata", type="Edm.String", filterable=False, sortable=False,
                                facetable=False),
                    SimpleField(name="assistant_id", type="Edm.String", filterable=True, sortable=False,
                                facetable=False),
                    SimpleField(name="simple_assistant", type="Edm.String", filterable=False, sortable=False,
                                facetable=False),
                    SimpleField(name="owner_id", type="Edm.String", filterable=True, sortable=False,
                                facetable=False),
                    SimpleField(name="users", type=SearchFieldDataType.Collection(SearchFieldDataType.String),
                                filterable=True),
                    SimpleField(name="server_url", type="Edm.String", filterable=False, sortable=False,
                                facetable=False),
                    SimpleField(name="public", type="Edm.String", filterable=True, sortable=False, facetable=False),
                    SimpleField(name="auth_type", type="Edm.String", filterable=True, sortable=False, facetable=False),
                    SimpleField(name="app_id_url", type="Edm.String", filterable=True, sortable=False, facetable=False),
                    SimpleField(name="isDeleted", type="Edm.Boolean"),
                    SimpleField(name="metadata_storage_name", type="Edm.String", filterable=False, sortable=False,
                                facetable=False),  # path to blob
                ],
                vector_search=self.vector_search,
                semantic_search=self.semantic_search
            )
            if self.indexer_exists():
                logger.info("Registry indexer already exists; updating index")
                self.index_client.create_or_update_index(index)
            else:
                self.index_client.create_index(index)
                logger.info("Registry index created")
        except Exception as e:
            logger.error("Failed to create registry index: %s", str(e))
            return None  ##TODO add better catch handling

        # create skills
        try:
            skills = [
                AzureOpenAIEmbeddingSkill(
                    resource_url=self.azure_openai_endpoint,
                    name="nameEmbeddingSkill",
                    description="Vectorize name",
                    context="/document/name",
                    inputs=[InputFieldMappingEntry(name="text", source="/document/name")],
                    outputs=[OutputFieldMappingEntry(name="embedding", target_name="nameVector")],
                    model_name=self.embedding_model_name,
                    deployment_name=self.azure_openai_embedding_deployment
                ),
                AzureOpenAIEmbeddingSkill(
                    resource_url=self.azure_openai_endpoint,
                    name="descriptionEmbeddingSkill",
                    description="Vectorize description",
                    context="/document/description",
                    inputs=[InputFieldMappingEntry(name="text", source="/document/description")],
                    outputs=[OutputFieldMappingEntry(name="embedding", target_name="descriptionVector")],
                    model_name=self.embedding_model_name,
                    deployment_name=self.azure_openai_embedding_deployment
                ),
                # AzureOpenAIEmbeddingSkill(
                #     resource_url=self.azure_openai_endpoint,
                #     name="systemPromptEmbeddingSkill",
                #     description="Vectorize system prompt",
                #     context="/document/system_prompt",
                #     inputs=[InputFieldMappingEntry(name="text", source="/document/system_prompt")],
                #     outputs=[OutputFieldMappingEntry(name="embedding", target_name="systemPromptVector")],
                #     model_name=self.embedding_model_name,
                #     deployment_name=self.azure_openai_embedding_deployment
                # ),
            ]

            skill_set = SearchIndexerSkillset(
                name=self.container_name,
                description="RAG skillset for agent registry",
                skills=skills
            )
            self.indexer_client.create_or_update_skillset(skill_set)
            logger.info("Registry skillset created or updated")
        except Exception as e:
            logger.error("Failed to create registry skillset: %s", str(e))
            return None  ##TODO add better catch handling

        # update indexer
        try:
            indexer = SearchIndexer(
                name=self.container_name,
                data_source_name=self.container_name,
                target_index_name=self.container_name,
                skillset_name=self.container_name,
                parameters=IndexingParameters(
                    configuration=IndexingParametersConfiguration(parsing_mode="json", query_timeout=None)),
                field_mappings=[
                    FieldMapping(source_field_name="metadata_storage_name", target_field_name="id",
                                 mapping_function=FieldMappingFunction(name="base64Encode")),
                    FieldMapping(source_field_name="metadata_storage_name", target_field_name="metadata_storage_name"),
                    FieldMapping(source_field_name="name", target_field_name="name"),
                    FieldMapping(source_field_name="description", target_field_name="description"),
                    FieldMapping(source_field_name="assistant_id", target_field_name="assistant_id"),
                    FieldMapping(source_field_name="server_url", target_field_name="server_url"),
                    FieldMapping(source_field_name="/metadata/simple_assistant", target_field_name="simple_assistant"),
                    # FieldMapping(source_field_name="owner_id", target_field_name="owner_id"),
                    FieldMapping(source_field_name="/metadata/owner/id", target_field_name="owner_id"),
                    FieldMapping(source_field_name="/metadata/shared_users", target_field_name="users"),
                    FieldMapping(source_field_name="/metadata/public", target_field_name="public"),
                    FieldMapping(source_field_name="/metadata/nicknames", target_field_name="nickname"),
                    FieldMapping(source_field_name="/metadata/auth_type", target_field_name="auth_type"),
                    FieldMapping(source_field_name="/metadata/app_id_url", target_field_name="app_id_url"),
                    FieldMapping(source_field_name="metadata", target_field_name="metadata"),
                    FieldMapping(source_field_name="isDeleted", target_field_name="isDeleted"),
                ],
                output_field_mappings=[
                    FieldMapping(source_field_name="/document/description/descriptionVector",
                                 target_field_name="descriptionVector"),
                    FieldMapping(source_field_name="/document/name/nameVector", target_field_name="nameVector"),
                    # FieldMapping(source_field_name="/document/system_prompt/systemPromptVector",
                    #              target_field_name="systemPromptVector"),
                ]
            )
            self.indexer_client.create_or_update_indexer(indexer)
            logger.info("Registry indexer created or updated")
        except Exception as e:
            logger.error("Failed to create registry indexer: %s", str(e))

        logger.info("Registry initialization completed")
        return None

    async def wait_for_indexer_completion(self, indexer_name, timeout=60, interval=5):
        elapsed = 0
        while elapsed < timeout:
            status = self.indexer_client.get_indexer_status(indexer_name)
            last_result = status.last_result
            if last_result and last_result.status in ["success", "transientFailure", "persistentFailure"]:
                return last_result.status
            await asyncio.sleep(interval)
            elapsed += interval
        return "timeout"

    def sanitize_metadata(self, metadata: dict) -> dict:
        """
        Sanitizes metadata by flattening nested dictionaries and converting values to strings.
        Removes null values and 'null' strings.
        Encodes Unicode characters to ensure compatibility with Azure Blob Storage metadata.

        Args:
            metadata (dict): The metadata dictionary to sanitize

        Returns:
            dict: Sanitized metadata dictionary with flattened structure and ASCII-safe string values
        """
        def encode_value(value):
            """Encode a value to be ASCII-safe for Azure Blob Storage metadata."""
            if value is None or value == "null":
                return None
            
            str_value = str(value)
            
            # Check for control characters (newlines, carriage returns) or non-ASCII
            needs_encoding = False
            try:
                # Try to encode as ASCII first
                str_value.encode('ascii')
                # Also check for newlines and carriage returns which are not allowed in headers
                if '\n' in str_value or '\r' in str_value:
                    needs_encoding = True
            except UnicodeEncodeError:
                needs_encoding = True
            
            if needs_encoding:
                # If it contains non-ASCII characters or control characters, encode as base64
                encoded_bytes = str_value.encode('utf-8')
                base64_str = base64.b64encode(encoded_bytes).decode('ascii')
                return f"b64:{base64_str}"
            
            return str_value
        
        sanitized_metadata = {}
        # Max size for individual metadata value (Azure blob metadata has 8KB total limit)
        MAX_METADATA_VALUE_SIZE = 1023  # bytes
        
        for key, value in metadata.items():
            # Skip large fields to avoid storing them in blob metadata
            if key in ['system_prompt', 'greeting', 'sample_prompts', 'shared_users', 'shared_groups']:
                continue
            if isinstance(value, dict):
                # Flatten nested dictionaries
                for nested_key, nested_value in value.items():
                    flat_key = f"{key}_{nested_key}"
                    encoded_value = encode_value(nested_value)
                    if encoded_value is not None:
                        # Truncate if too large
                        if len(encoded_value.encode('utf-8')) > MAX_METADATA_VALUE_SIZE:
                            # Truncate to fit, leaving room for ellipsis
                            byte_limit = MAX_METADATA_VALUE_SIZE - 3
                            truncated = encoded_value.encode('utf-8')[:byte_limit].decode('utf-8', errors='ignore')
                            encoded_value = truncated + "..."
                        sanitized_metadata[flat_key] = encoded_value
            else:
                # Handle non-nested values
                encoded_value = encode_value(value)
                if encoded_value is not None:
                    # Truncate if too large
                    if len(encoded_value.encode('utf-8')) > MAX_METADATA_VALUE_SIZE:
                        # Truncate to fit, leaving room for ellipsis
                        byte_limit = MAX_METADATA_VALUE_SIZE - 3
                        truncated = encoded_value.encode('utf-8')[:byte_limit].decode('utf-8', errors='ignore')
                        encoded_value = truncated + "..."
                    sanitized_metadata[key] = encoded_value
        return sanitized_metadata

    async def upload_agent_card(self, agent_card, results, overwrite: bool = False):
        result = {}
        try:
            assistant_id = agent_card['assistant_id']
            blob_client = self.container_client.get_blob_client(f"{assistant_id}.json")
            start_time = time.time()

            # Sanitize metadata using the separate function
            sanitized_metadata = self.sanitize_metadata(agent_card['metadata'])

            try:
                await asyncio.wait_for(
                    asyncio.to_thread(
                        lambda: blob_client.upload_blob(
                            json.dumps(agent_card),
                            overwrite=overwrite,
                            metadata=sanitized_metadata,
                        )
                    ),
                    timeout=self.BLOB_UPLOAD_TIMEOUT
                )
                result["assistant_id"] = assistant_id
                result["status_code"] = 201
                result["message"] = "Agent registered successfully"
                result["time"] = str(round(time.time() - start_time, 4))
                results.append(result)

            except asyncio.TimeoutError:
                result["status_code"] = 408
                result["message"] = "Upload timed out"
                results.append(result)

        except ResourceExistsError as e:
            result["status_code"] = 409
            result["message"] = "Agent already exists with this assistant_id"
            results.append(result)
        except Exception as e:
            result["status_code"] = 500
            result["message"] = f"Failed to upload agent card: {str(e)}"
            results.append(result)

    async def update_agent_card(self, agent_card, results):
        """
        Update an existing agent card in blob storage.

        Args:
            agent_card: Dictionary containing the agent card data
            results: List to append operation results to

        Returns:
            None - results are appended to the results list
        """
        result = {}
        try:
            assistant_id = agent_card['assistant_id']
            blob_client = self.container_client.get_blob_client(f"{assistant_id}.json")
            start_time = time.time()

            # Check if blob exists
            if not await asyncio.to_thread(blob_client.exists):
                result["status_code"] = 404
                result["message"] = f"Agent card not found for assistant_id: {assistant_id}"
                results.append(result)
                logger.warning(f"Agent card not found for assistant: {assistant_id}")
                return

            # Sanitize metadata using the separate function
            sanitized_metadata = self.sanitize_metadata(agent_card['metadata'])

            try:
                # Upload with overwrite=True to update existing blob
                await asyncio.wait_for(
                    asyncio.to_thread(
                        lambda: blob_client.upload_blob(
                            json.dumps(agent_card),
                            overwrite=True,
                            metadata=sanitized_metadata,
                        )
                    ),
                    timeout=self.BLOB_UPLOAD_TIMEOUT
                )
                result["assistant_id"] = assistant_id
                result["status_code"] = 200
                result["message"] = "Agent updated successfully"
                result["time"] = str(round(time.time() - start_time, 4))
                results.append(result)
                logger.info(f"Successfully updated agent card for assistant: {assistant_id}")

            except asyncio.TimeoutError:
                result["status_code"] = 408
                result["message"] = "Update timed out"
                results.append(result)
                logger.error(f"Timeout updating agent card for assistant: {assistant_id}")

        except Exception as e:
            result["status_code"] = 500
            result["message"] = f"Failed to update agent card: {str(e)}"
            results.append(result)
            logger.error(f"Error updating agent card: {str(e)}")

    async def get_agents(self, **kwargs):
        def _escape_filter(value: str) -> str:
            return value.replace("'", "''")

        # Initialize base search parameters
        search_query = kwargs.get("q")
        search_text = search_query.strip() if isinstance(search_query, str) else ""
        search_params = {
            "search_text": search_text or "*",
            "select": ["name", 'assistant_id', 'metadata_storage_name', 'description', 'simple_assistant', 'server_url', 'owner_id', 'public', 'metadata']
        }

        if search_text:
            search_params["search_fields"] = ["name"]
            # Use prefix queries for starts-with matching on each search term.
            escaped_words = []
            for word in search_text.lower().split():
                escaped = re.sub(r'([+|"()\'\\])', r'\\\1', word)
                escaped_words.append(f"{escaped}*")
            search_params["search_text"] = " ".join(escaped_words)

        # Build filters based on provided kwargs
        filters = []

        if 'user_id' in kwargs:
            # Combined filter: agents owned by or shared with this user
            uid = _escape_filter(kwargs['user_id'])
            filters.append(f"(owner_id eq '{uid}' or users/any(u: u eq '{uid}'))")
        elif 'owner_id' in kwargs:
            filters.append(f"owner_id eq '{_escape_filter(kwargs['owner_id'])}'")
        
        if 'public_only' in kwargs and kwargs['public_only']:
            filters.append("public eq 'true'")

        if 'assistant_id' in kwargs:
            filters.append(f"assistant_id eq '{_escape_filter(kwargs['assistant_id'])}'")

        if filters:
            search_params["filter"] = " and ".join(filters)

        if 'top' in kwargs:
            search_params['top'] = kwargs['top']
        if 'skip' in kwargs:
            search_params['skip'] = kwargs['skip']
        if kwargs.get('include_total_count'):
            search_params['include_total_count'] = True

        try:
            return await self.search_client.search(**search_params)
        except HttpResponseError as e:
            # Return empty iterator-like response to the caller; they can handle no results
            self.logger.warning(f"Search service error in get_agents: {e}") if hasattr(self, 'logger') else None
            return []
        except Exception as e:
            # Preserve previous behavior of surfacing unexpected errors
            if hasattr(self, 'logger'):
                self.logger.error(f"Unexpected error in get_agents: {e}")
            raise

    async def agent_exists_in_search_index(self, assistant_id: str) -> bool:
        """Return True when the assistant document is already visible in the registry search index."""
        results = await self.get_agents(assistant_id=assistant_id, top=1)
        if not results:
            return False

        async for _ in results:
            return True

        return False

    async def get_agent_by_id(self, assistant_id: str) -> dict | None:
        """get agent card directly from blob storage by assistant_id (O(1) lookup)."""
        try:
            blob_client = self.container_client.get_blob_client(f"{assistant_id}.json")
            blob_data = await asyncio.to_thread(blob_client.download_blob)
            content = await asyncio.to_thread(blob_data.readall)
            return json.loads(content)
        except Exception:
            return None

    async def _delete_agent_card_blob(self, assistant_id: str) -> dict:
        """
        Delete agent card blob and run indexer (internal method without ownership checks).
        
        This method performs the actual deletion of the blob and runs the indexer.
        It does NOT verify ownership - that should be done by the caller.
        
        Args:
            assistant_id: The ID of the assistant whose card to delete
            
        Returns:
            A dictionary with status_code and message
        """
        blob_name = f"{assistant_id}.json"
        blob_client = self.container_client.get_blob_client(blob_name)
        
        # Delete the agent card blob
        try:
            logger.info(f"Deleting blob: {blob_name}")
            blob_client.delete_blob()
            logger.info(f"Successfully deleted agent card blob for assistant {assistant_id}")
        except ResourceNotFoundError:
            logger.warning(f"Blob not found: {blob_name}")
            return {
                "status_code": 404,
                "message": f"Agent card blob not found: {blob_name}"
            }
        
        # Run indexer to update the search index
        try:
            logger.info("Running indexer to update search index")
            self.indexer_client.run_indexer(self.container_name)
            logger.info("Waiting for indexer to complete...")
            indexer_status = await self.wait_for_indexer_completion(
                self.container_name, timeout=60, interval=2
            )
            logger.info(f"Indexer completed with status: {indexer_status}")
            
            return {
                "status_code": 200,
                "message": "Agent card deleted successfully",
                "indexer_status": indexer_status
            }
        except Exception as indexer_error:
            logger.error(f"Indexer run failed: {str(indexer_error)}")
            return {
                "status_code": 207,
                "message": f"Agent card deleted but indexer failed: {str(indexer_error)}"
            }

    async def delete_agent_card(self, assistant_id: str, user_id: str, ):
        """
        Delete an agent card from the registry with ownership verification.

        Args:
            assistant_id: The ID of the assistant to delete
            user_id: The ID of the user making the request (must be owner)

        Returns:
            A dictionary with the status code and message of the deletion
        """
        logger.info(f"Deleting agent card for assistant {assistant_id}, requested by user {user_id}")

        try:
            # Get all agents from the registry
            agents = await self.get_agents()
            agents = [agent async for agent in agents]

            # Find the agent with the matching assistant_id
            agent_found = None
            for agent in agents:
                if agent.get("assistant_id") == assistant_id:
                    agent_found = agent
                    break

            if not agent_found:
                logger.warning(f"Agent card not found for assistant {assistant_id}")
                return {
                    "status_code": 404,
                    "message": f"Agent card not found for assistant {assistant_id}"
                }

            # Verify ownership
            owner_id = agent_found.get("owner_id")
            if owner_id != user_id:
                logger.warning(
                    f"User {user_id} attempted to delete assistant {assistant_id} owned by {owner_id}"
                )
                return {
                    "status_code": 403,
                    "message": "You don't have permission to delete this agent"
                }

            # Perform the actual deletion using the helper method
            return await self._delete_agent_card_blob(assistant_id)

        except Exception as e:
            logger.error(f"Error deleting agent card: {str(e)}")
            return {
                "status_code": 500,
                "message": f"Failed to delete agent card: {str(e)}"
            }

    async def delete_a2a_server(self, server_url: str, user_id: str, is_admin: bool = False):
        """
        Delete an A2A server from the registry.

        Args:
            server_url: The URL of the A2A server to delete
            user_id: The ID of the user making the request
            is_admin: Whether the user is an admin (can delete any server)

        Returns:
            A dictionary with the status code and message of the deletion
        """
        results = []
        deleted_count = 0
        normalized_server_url = (server_url or "").strip().rstrip("/")

        try:
            # Get all agents from the registry
            # If admin, get all agents for this server; otherwise, filter by owner_id
            if is_admin:
                agents = await self.get_agents()
            else:
                agents = await self.get_agents(owner_id=user_id)
            agents = [agent async for agent in agents]

            if not agents:
                return {
                    "status_code": 403 if not is_admin else 404,
                    "message": "User is not owner of any agents on this A2A server" if not is_admin else "No agents found for this server"
                }

            # Filter agents by server_url
            for agent in agents:
                # Check if the agent belongs to the specified server_url
                agent_server_url = (agent.get('server_url') or "").strip().rstrip("/")
                if agent_server_url == normalized_server_url:
                    # Get the blob name
                    blob_name = agent.get('metadata_storage_name', '')
                    if blob_name == '':
                        results.append({
                            "agent_name": agent.get('name'),
                            "status_code": 400,
                            "message": "Agent doesn't have metadata_storage_name"
                        })
                        continue
                    blob_client = self.container_client.get_blob_client(blob_name)

                    # Delete the blob from the container
                    try:
                        blob_client.delete_blob()
                        deleted_count += 1
                        results.append({
                            "agent_name": agent.get('name'),
                            "status_code": 200,
                            "message": "Agent deleted successfully"
                        })
                    except Exception as e:
                        results.append({
                            "agent_name": agent.get('name'),
                            "status_code": 500,
                            "message": str(e)
                        })

            # Run indexer to update the search index
            if deleted_count > 0:
                try:
                    self.indexer_client.run_indexer(self.container_name)
                    indexer_status = await self.wait_for_indexer_completion(
                        self.container_name, timeout=60, interval=2
                    )
                    logger.info(f"Indexer completed with status: {indexer_status}")
                except Exception as e:
                    logger.error(f"Indexer run failed: {str(e)}")
                    results.append({
                        "indexer_status": "failed",
                        "message": f"Indexer run failed: {str(e)}"
                    })

            if deleted_count == 0:
                return {
                    "status_code": 404,
                    "message": f"No agents found for server {normalized_server_url}",
                    "results": results
                }

            return {
                "status_code": 200,
                "message": f"Successfully deleted {deleted_count} agent(s) from server {normalized_server_url}",
                "deleted_count": deleted_count,
                "results": results
            }

        except Exception as e:
            logger.error(f"Error deleting A2A server: {str(e)}")
            return {
                "status_code": 500,
                "message": f"Failed to delete A2A server: {str(e)}"
            }


class A2AClient:
    def __init__(self):
        self.httpx_client = httpx.AsyncClient(timeout=5,
                                              limits=httpx.Limits(max_connections=10,
                                                                  max_keepalive_connections=2))
        self.a2aclient = None
        self.credential = DefaultAzureCredential()

    async def connect(self, base_url: str):
        """Initialize the A2A client connection"""
        if not self.a2aclient:
            await self.create_client(base_url)

    async def get_managed_identity_token(self, scope: str = "api://default/.default") -> str:
        """Get a token using managed identity for app-level authentication.
        
        Args:
            scope: The scope/audience for the token. Defaults to a generic scope.
                   Should be set to the a2a server's application ID URI.
        
        Returns:
            The access token string
        """
        try:
            token = self.credential.get_token(scope)
            logger.info(f"Successfully obtained managed identity token for scope: {scope}")
            return token.token
        except Exception as e:
            logger.error(f"Failed to get managed identity token: {e}")
            raise

    async def get_obo_token(self, user_token: str, scope: str = "api://default/.default") -> str:
        """Get a token using OBO for user-level authentication.

        Args:
            base_url: The URL of the A2A server to authenticate against
            scope: The scope/audience for the token. Defaults to a generic scope.
                   Should be set to the a2a server's application ID URI.

        Returns:
        :param scope:
        :param user_token:
        """
        try:
            # Import here to avoid circular dependencies
            import msal

            # Get tenant and client info from environment
            tenant_id = os.getenv('TENANT_ID')
            client_id = os.getenv('CLIENT_ID')
            client_secret = os.getenv('CLIENT_SECRET')

            if not all([tenant_id, client_id, client_secret]):
                logger.warning("Missing Azure AD configuration for OBO flow test")
                return False

            # Create MSAL confidential client
            authority = f"https://login.microsoftonline.com/{tenant_id}"
            app = msal.ConfidentialClientApplication(
                client_id=client_id,
                client_credential=client_secret,
                authority=authority
            )

            # Attempt to acquire token on behalf of user
            result = app.acquire_token_on_behalf_of(
                user_assertion=user_token,
                scopes=[scope]
            )
            if 'access_token' in result:
                logger.info(f"Successfully obtained OBO token for user")
                return result
            else:
                logger.error(f"Failed to obtain OBO token for user")
        except Exception as e:
            logger.error(f"Failed to get OBO token: {e}")
            raise

    async def test_obo_flow(self, user_token: str, scope: str = "api://default/.default") -> bool:
        """Test if the a2a server supports On-Behalf-Of (OBO) flow for user-level authentication.
        
        Args:
            user_token: The user's access token to exchange via OBO
            scope: The scope for the OBO token
        
        Returns:
            True if OBO flow is supported, False otherwise
        """
        result = await self.get_obo_token(user_token, scope)

        if "access_token" in result:
            logger.info("OBO flow test successful - user-level auth supported")
            return True
        else:
            logger.info(f"OBO flow test failed: {result.get('error_description', 'Unknown error')}")
            return False

    async def get_card(self, base_url: str, auth_token: str = None):
        """Get agent card from a2a server, optionally with authentication.
        
        Args:
            base_url: The a2a server base URL
            auth_token: Optional bearer token for authentication
        
        Returns:
            The agent card
        """
        # If auth_token is provided, create a custom httpx client with auth header
        if auth_token:
            headers = {"Authorization": f"Bearer {auth_token}"}
            auth_client = httpx.AsyncClient(
                timeout=5,
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=2),
                headers=headers
            )
            resolver = A2ACardResolver(
                httpx_client=auth_client,
                base_url=base_url
            )
        else:
            resolver = A2ACardResolver(
                httpx_client=self.httpx_client,
                base_url=base_url
            )

        try:
            public_card = await resolver.get_agent_card()
            logger.info("Fetched agent public card:")
            logger.info(public_card.model_dump_json(indent=2))

            # Close the auth client if we created one
            if auth_token:
                await auth_client.aclose()

            return public_card
        except Exception as e:
            if auth_token:
                await auth_client.aclose()
            raise RuntimeError(f"Failed to fetch agent public card: {e}")

    async def determine_auth_type(self, base_url: str, user_token: str = None,
                                  scope: str = "api://default/.default") -> str:
        """Determine the authentication type supported by the a2a server.
        
        Tests in order:
        1. Try without authentication
        2. If fails, try with managed identity (app-level) authentication
        3. If app auth works and user_token provided, test OBO flow (user-level) authentication
        
        Args:
            base_url: The a2a server base URL
            user_token: Optional user token to test OBO flow
            scope: The scope to use for authentication (default: "api://default/.default")
        
        Returns:
            Authentication type: "user" (OBO supported), "app" (managed identity only), 
            or "none" (no auth required)
        """
        auth_type = "none"

        # First, try without authentication
        try:
            await self.get_card(base_url)
            logger.info("A2A server allows unauthenticated access")
            return "none"
        except Exception as e:
            logger.info(f"A2A server requires authentication (error: {str(e)[:100]})")

        # Try with managed identity token
        try:
            managed_identity_token = await self.get_managed_identity_token(scope)

            await self.get_card(base_url, managed_identity_token)
            logger.info("A2A server accepts managed identity authentication")
            return "app"
        except Exception as e:
            # Check if it's an authentication-related error in the message (e.g. from DefaultAzureCredential)
            err_msg = str(e).lower()
            if "authentication failed" in err_msg or "aadsts" in err_msg or "unauthorized" in err_msg:
                logger.info(f"A2A server does not accept managed identity authentication using default credential.")
            else:
                logger.warning(f"A2A server does not accept managed identity authentication.")

        # Try with OBO flow
        try:
            obo_supported = await self.test_obo_flow(user_token, scope)
            return "user" if obo_supported else "none"
        except httpx.HTTPStatusError as obo_e:
            if obo_e.response.status_code == 401:
                logger.info("A2A server does not accept OBO authentication (401 Unauthorized)")
            else:
                logger.warning(f"Failed to test OBO flow with status {obo_e.response.status_code}: {str(obo_e)[:100]}")

    async def create_client(self, base_url):
        """Create A2A client instance"""
        agent_card = await self.get_card(base_url)

        # Use ClientFactory to create a client with JSON-RPC transport
        config = ClientConfig(httpx_client=self.httpx_client)
        factory = ClientFactory(config=config)
        self.a2aclient = factory.create(card=agent_card)

    async def send_message(self, message: str, base_url):
        """Send message to the A2A server"""
        if not self.a2aclient:
            await self.connect(base_url)

        message_payload = Message(
            role=Role.user,
            message_id=str(uuid4()),
            parts=[Part(root=TextPart(text=message))]
        )
        logger.info("Message payload:")
        logger.info(message_payload.model_dump_json(indent=2, exclude_none=True))

        # Send the request and get the streaming messages
        async for response in self.a2aclient.send_message(message_payload):
            task, _ = response

        if task.artifacts:
            return get_message_text(task.artifacts[-1])
        else:
            return get_message_text(task.history[-1])

    async def close(self):
        """Close the client connection"""
        if self.httpx_client:
            await self.httpx_client.aclose()


a2a_client = A2AClient()
agent_registry = AgentRegistry()
