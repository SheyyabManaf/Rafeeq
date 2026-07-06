from openai import AzureOpenAI
import asyncio
import logging
import os
import time

from azure.identity import DefaultAzureCredential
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
    SplitSkill,
    InputFieldMappingEntry,
    OutputFieldMappingEntry,
    FieldMapping,
    FieldMappingFunction,
    HighWaterMarkChangeDetectionPolicy,
    SoftDeleteColumnDeletionDetectionPolicy,
    VectorSearch,
    HnswAlgorithmConfiguration,
    VectorSearchProfile,
    AzureOpenAIVectorizer,
    AzureOpenAIVectorizerParameters,
    SemanticConfiguration,
    SemanticPrioritizedFields,
    SemanticField,
    SearchFieldDataType,
    AzureOpenAIEmbeddingSkill,
    SemanticSearch,
    SearchIndexerIndexProjection,
    SearchIndexerIndexProjectionSelector,
)
from azure.storage.blob import BlobServiceClient, ContentSettings
from azure.storage.blob.aio import BlobServiceClient as AsyncBlobServiceClient
from environment import environment
from openai import AzureOpenAI
from opentelemetry import trace

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

class RagService:
    def __init__(self):
        if not environment.BLOB_CONNECTION_STRING:
            raise ValueError("BLOB_CONNECTION_STRING is not set")

        # Blob storage
        self.BLOB_UPLOAD_TIMEOUT = float(os.getenv("BLOB_UPLOAD_TIMEOUT", 10))
        self.blob_service_client = BlobServiceClient.from_connection_string(
            environment.BLOB_CONNECTION_STRING
        )
        self.container_name = "rag"
        self.container_client = self.blob_service_client.get_container_client(self.container_name)
        self.async_container_client = AsyncBlobServiceClient.from_connection_string(
            environment.BLOB_CONNECTION_STRING
        ).get_container_client(self.container_name)

        # AI Search
        self.AI_search_endpoint = os.getenv("AZURE_SEARCH_ENDPOINT", "")
        self.indexer_client = SearchIndexerClient(self.AI_search_endpoint, DefaultAzureCredential())
        self.index_client = SearchIndexClient(self.AI_search_endpoint, DefaultAzureCredential())

        self.data_source = None
        self.parent_index, self.child_index = None, None
        self.skills = None
        self.indexer = None

        # Embedding config
        self.azure_openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
        self.azure_openai_embedding_deployment = "openaiADA"
        self.embedding_client = AzureOpenAI(azure_ad_token_provider=DefaultAzureCredential(),
                                       azure_deployment=self.azure_openai_embedding_deployment)
        self.embedding_model_name = "text-embedding-ada-002"
        self.azure_openai_embedding_dimensions = 1536

        self.vector_search = VectorSearch(
            algorithms=[
                HnswAlgorithmConfiguration(
                    name="rag-Hnsw"
                )
            ],
            profiles=[
                VectorSearchProfile(
                    name="rag-HnswProfile",
                    algorithm_configuration_name="rag-Hnsw",
                    vectorizer_name="rag-Vectorizer"
                )
            ],
            vectorizers=[
                AzureOpenAIVectorizer(
                    vectorizer_name="rag-Vectorizer",
                    parameters=AzureOpenAIVectorizerParameters(
                        resource_url=self.azure_openai_endpoint,
                        deployment_name=self.azure_openai_embedding_deployment,
                        model_name=self.embedding_model_name,
                    )
                )
            ]
        )
        parent_semantic_config = SemanticConfiguration(
            name="rag-semantic-config",
            prioritized_fields=SemanticPrioritizedFields(
                title_field=SemanticField(field_name="title"),
                content_fields=[SemanticField(field_name="pages")]
            )
        )
        child_semantic_config = SemanticConfiguration(
            name="rag-pages-semantic-config",
            prioritized_fields=SemanticPrioritizedFields(
                content_fields=[SemanticField(field_name="chunk")]
            )
        )

        self.parent_semantic_search = SemanticSearch(configurations=[parent_semantic_config])
        self.child_semantic_search = SemanticSearch(configurations=[child_semantic_config])


    async def initialize(self):
        try:
            self.container_client.create_container()
        except Exception as e:
            pass

        self.data_source = await self.ensure_data_source()
        self.parent_index, self.child_index = await self.ensure_index()
        self.skills = await self.ensure_skills()
        self.indexer = await self.ensure_indexer()


    async def ensure_data_source(self):
        ds = None
        try:
            ds = self.indexer_client.get_data_source_connection("rag")
            logger.info("RAG datasource already exists; skipping initialization")

        except Exception as e:
            try:
                data_source = SearchIndexerDataSourceConnection(
                    name=f"rag",
                    type=SearchIndexerDataSourceType.AZURE_BLOB,
                    connection_string=os.getenv("BLOB_CONNECTION_STRING"),
                    container=SearchIndexerDataContainer(
                        name=self.container_name
                    ),
                    # Policy to detect changes based on the blob's ETag
                    data_change_detection_policy=HighWaterMarkChangeDetectionPolicy(
                        high_water_mark_column_name="metadata_storage_last_modified"
                    ),
                    # Policy to detect deletions based on the 'isDeleted' metadata field
                    data_deletion_detection_policy=SoftDeleteColumnDeletionDetectionPolicy(
                        soft_delete_column_name="isDeleted",
                        soft_delete_marker_value="true"
                    )
                )
                ds = self.indexer_client.create_or_update_data_source_connection(data_source)
                logger.info("RAG datasource created or updated")
            except Exception as create_error:
                logger.error("Failed to create RAG datasource: %s", str(create_error))
        return ds


    async def ensure_index(self):
        parent_idx, child_idx = None, None
        try:
            parent_idx = self.index_client.get_index("rag")
            logger.info("RAG parent index already exists; skipping initialization")

        except Exception:
            # Create parent index
            try:
                index = SearchIndex(
                    name=f"rag",
                    fields=[
                        SimpleField(name="id", type="Edm.String", key=True, filterable=True),
                        SearchableField(name="pages", type="Collection(Edm.String)"),
                        SearchableField(name="title", type="Edm.String"),
                        SearchableField(name="collection_name", type="Edm.String", filterable=True),
                        SearchField(name="titleVector", type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                                    searchable=True, vector_search_dimensions=self.azure_openai_embedding_dimensions,
                                    vector_search_profile_name="rag-HnswProfile"),
                        SimpleField(name="isDeleted", type="Edm.Boolean"),
                        SearchableField(name="content", type="Edm.String", searchable=False, filterable=False, sortable=False,
                                        facetable=False),
                        SimpleField(name="metadata_storage_name", type="Edm.String", filterable=False, sortable=False,
                                    facetable=False)
                    ],
                    vector_search=self.vector_search,
                    semantic_search=self.parent_semantic_search
                )
                parent_idx = self.index_client.create_index(index)
                logger.info("RAG parent index created")
            except Exception as e:
                logger.error("Failed to create RAG parent index: %s", str(e))
                return parent_idx, child_idx

        try:
            child_idx = self.index_client.get_index("rag-pages")
            logger.info("RAG child index already exists; skipping initialization")

        except Exception:
            try:
                child_index = SearchIndex(
                    name=f"rag-pages",
                    fields=[
                        SearchableField(name="id", type="Edm.String", key=True, filterable=True,
                                        analyzer_name="keyword"),
                        SearchableField(name="parent_id", type="Edm.String", filterable=True),
                        SearchableField(name="collection_name", type="Edm.String", filterable=True),
                        SimpleField(name="metadata_storage_name", type="Edm.String", filterable=True),
                        SearchableField(name="chunk", type="Edm.String"),
                        SearchField(name="vector", type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                                    searchable=True,
                                    vector_search_dimensions=self.azure_openai_embedding_dimensions,
                                    vector_search_profile_name="rag-HnswProfile")
                    ],
                    vector_search=self.vector_search,
                    semantic_search=self.child_semantic_search
                )
                child_idx = self.index_client.create_index(child_index)
                logger.info("RAG child index created")
            except Exception as e:
                logger.error("Failed to create RAG child index: %s", str(e))

        return parent_idx, child_idx


    async def ensure_skills(self):
        skills = None
        try:
            skills = self.indexer_client.get_skillset("rag")
            logger.info("RAG skillset already exists; skipping initialization")
        except Exception:
            try:
                # Create skillset
                skills = [
                    SplitSkill(
                        name="splitSkill",
                        description="Split text into pages",
                        context="/document",
                        text_split_mode="pages",
                        maximum_page_length=2000,
                        inputs=[InputFieldMappingEntry(name="text", source="/document/content")],
                        outputs=[OutputFieldMappingEntry(name="textItems", target_name="pages")]
                    ),
                    AzureOpenAIEmbeddingSkill(
                        resource_url=self.azure_openai_endpoint,
                        name="titleEmbeddingSkill",
                        description="Vectorize title",
                        context="/document",
                        inputs=[InputFieldMappingEntry(name="text", source="/document/title")],
                        outputs=[OutputFieldMappingEntry(name="embedding", target_name="vtitle")],
                        model_name=self.embedding_model_name,
                        deployment_name=self.azure_openai_embedding_deployment
                    ),
                    AzureOpenAIEmbeddingSkill(
                        resource_url=self.azure_openai_endpoint,
                        name="pagesEmbeddingSkill",
                        description="Vectorize pages",
                        context="/document/pages/*",
                        inputs=[InputFieldMappingEntry(name="text", source="/document/pages/*")],
                        outputs=[OutputFieldMappingEntry(name="embedding", target_name="vpages")],
                        model_name=self.embedding_model_name,
                        deployment_name=self.azure_openai_embedding_deployment
                    )
                ]

                skill_set = SearchIndexerSkillset(
                    name=f"rag",
                    description="RAG skillset for document processing",
                    skills=skills,
                    index_projection=SearchIndexerIndexProjection(
                        selectors=[
                            SearchIndexerIndexProjectionSelector(
                                target_index_name=f"rag-pages",
                                parent_key_field_name="metadata_storage_name",
                                source_context="/document/pages/*",
                                mappings=[
                                    InputFieldMappingEntry(name="collection_name", source="/document/collection_name"),
                                    InputFieldMappingEntry(name="parent_id", source="/document/metadata_storage_name"),
                                    InputFieldMappingEntry(name="chunk", source="/document/pages/*"),
                                    InputFieldMappingEntry(name="vector", source="/document/pages/*/vpages")
                                ]
                            )
                        ],
                    )
                )
                skills = self.indexer_client.create_or_update_skillset(skill_set)
                logger.info("RAG skillset created or updated")

            except Exception as e:
                logger.error("Failed to create RAG skillset: %s", str(e))

        return skills


    async def ensure_indexer(self):
        idxer = None
        try:
            idxer = self.indexer_client.get_indexer("rag")
            logger.info("RAG indexer already exists; skipping initialization")
        except Exception:
            try:
                # Create indexer
                indexer = SearchIndexer(
                    name=f"rag",
                    data_source_name=f"rag",
                    target_index_name=f"rag",
                    skillset_name=f"rag",
                    field_mappings=[
                        FieldMapping(source_field_name="metadata_storage_name", target_field_name="id",
                                     mapping_function=FieldMappingFunction(name="base64Encode")),
                        FieldMapping(source_field_name="collection_name",
                                     target_field_name="collection_name"),
                        FieldMapping(source_field_name="metadata_storage_name",
                                     target_field_name="metadata_storage_name"),
                        FieldMapping(source_field_name="metadata_storage_name", target_field_name="title"),
                        FieldMapping(source_field_name="content", target_field_name="content"),

                    ],
                    output_field_mappings=[
                        FieldMapping(source_field_name="/document/pages", target_field_name="pages"),
                        FieldMapping(source_field_name="/document/vtitle", target_field_name="titleVector")
                    ],
                )

                idxer = self.indexer_client.create_or_update_indexer(indexer)
                logger.info("RAG indexer created or updated")

            except Exception as e:
                logger.error("Failed to create RAG indexer: %s", str(e))
                return idxer

        return idxer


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

    # Uses prefix and metadata not found in regular upload
    async def upload_single_file(self, prefix, file, metadata):
        result = {}
        try:
            file_size = os.fstat(file.file.fileno()).st_size

            if file.content_type == "application/zip":
                size_limit = 200 * 1024 * 1024 # 200MB
            else:
                size_limit = 50 * 1024 * 1024 # 50MB

            if file_size > size_limit:  # 50MB
                result["filename"] = file.filename
                result["status"] = "failed"
                result["reason"] = "File too large"
                return result

            blob_path = f"{prefix}{file.filename}"
            blob_client = self.container_client.get_blob_client(blob_path)
            start_time = time.time()
            try:
                await asyncio.wait_for(
                    asyncio.to_thread(
                        lambda: blob_client.upload_blob(
                            file.file,
                            overwrite=True,
                            metadata=metadata,
                        )
                    ),
                    timeout=self.BLOB_UPLOAD_TIMEOUT
                )
                result["filename"] = file.filename
                result["status"] = "uploaded"
                result["time"] = str(round(time.time() - start_time, 4))
                return result

            except asyncio.TimeoutError:
                result["status"] = "failed"
                result["reason"] = "Upload timed out"
                return result

        except Exception as e:
            result["status"] = "failed"
            result["reason"] = str(e)
            return result

    async def search_files(
        self,
        owner_id: str,
        collection_name: str,
        search_query: str = "*",
        include_deleted: bool = False,
        page_size: int = 200,
        continuation_token: str | None = None,
        folder_prefix: str | None = None,
    ) -> dict:
        """List one page of direct children at a virtual folder within the collection's blob prefix."""
        if folder_prefix and any(p in folder_prefix for p in ['../', '..\\', '\0']):
            raise ValueError("Invalid folder_prefix: path traversal not allowed")

        base_prefix = f"{owner_id}/{collection_name}/"
        full_prefix = f"{base_prefix}{folder_prefix}" if folder_prefix else base_prefix

        try:
            pager = self.async_container_client.walk_blobs(
                name_starts_with=full_prefix,
                delimiter="/",
                include=["metadata"],
                results_per_page=page_size,
            ).by_page(continuation_token=continuation_token)

            page = await pager.__anext__()
            next_token = pager.continuation_token

            items = []
            async for item in page:
                if hasattr(item, 'name') and item.name.endswith("/.collection_meta"):
                    continue

                if hasattr(item, 'prefix'):
                    rel_path = item.name.replace(base_prefix, "", 1)
                    folder_name = rel_path.rstrip("/").split("/")[-1]
                    folder_item = {
                        "id": rel_path,
                        "name": folder_name,
                        "type": "folder",
                        "has_children": True,
                    }
                    is_upload_folder = (folder_prefix is None and rel_path == "upload/")
                    if folder_prefix is None:
                        folder_item["source"] = "upload" if is_upload_folder else "sharepoint"
                    has_live_blob = False
                    sp_url = None
                    async for blob in self.async_container_client.list_blobs(
                        name_starts_with=f"{base_prefix}{rel_path}",
                        include=["metadata"],
                    ):
                        blob_meta = blob.metadata or {}
                        if blob_meta.get("isDeleted", "false").lower() != "true":
                            has_live_blob = True
                            if folder_prefix is None and not is_upload_folder and sp_url is None:
                                sp_url = blob_meta.get("sharepoint_url")
                            break
                    if not has_live_blob:
                        continue
                    if folder_prefix is None and sp_url:
                        folder_item["sharepoint_url"] = sp_url
                    items.append(folder_item)
                else:
                    metadata = item.metadata or {}
                    is_deleted = metadata.get("isDeleted", "false").lower() == "true"
                    if not is_deleted or include_deleted:
                        rel_path = item.name.replace(base_prefix, "", 1)
                        items.append({
                            "id": rel_path,
                            "name": rel_path.split("/")[-1],
                            "type": "file",
                            "file_size": item.size,
                            "source": metadata.get("source", "upload"),
                            "last_modified": item.last_modified.isoformat() if item.last_modified else None,
                            "is_deleted": is_deleted,
                        })

            logger.info(f"Found {len(items)} items at '{full_prefix}' for collection {collection_name}")
            return {"files": items, "continuation_token": next_token}

        except Exception as e:
            logger.error(f"Failed to list collection files: {e}")
            raise

    async def sync_sharepoint_files(
        self,
        owner_id: str,
        collection_name: str,
        sharepoint_url: str,
        file_ids: list[str],
        user_token: str,
        allowed_extensions: set[str] | None = None,
        max_file_size_bytes: int | None = None,
    ) -> dict:
        """Download files from SharePoint and upload to rag under the collection prefix."""
        from services.sharepoint_service import SharePointService
        import mimetypes
        import io
        import httpx

        if not file_ids:
            logger.info(f"No file IDs provided for collection {collection_name} — skipping SharePoint sync.")
            return {"successful": 0, "failed": 0, "results": []}

        try:
            sp = await SharePointService.create(
                user_token=user_token,
                sharepoint_url=sharepoint_url,
                allowed_extensions=allowed_extensions,
                max_file_size_bytes=max_file_size_bytes,
            )
        except Exception as e:
            logger.error(f"Failed to initialise SharePointService for collection {collection_name}: {e}")
            raise

        blob_prefix = f"{owner_id}/{collection_name}/{sp.site_name}/"
        auth_headers = {"Authorization": f"Bearer {sp.access_token}"}

        # Read collection-level metadata to propagate handlers/users/public onto synced files
        collection_prefix = f"{owner_id}/{collection_name}/"
        col_iter = self.container_client.list_blobs(name_starts_with=collection_prefix, include=["metadata"])
        col_sample = next(col_iter, None)
        collection_meta = col_sample.metadata or {} if col_sample else {}

        results = []
        successful = 0
        failed = 0

        async with httpx.AsyncClient(follow_redirects=True) as client:
            async for file_dict in sp._stream_files_by_ids(file_ids):
                file_id = file_dict.get("id")
                file_name = file_dict.get("name")
                relative_path = file_dict.get("relative_path", file_name)
                result = {"filename": relative_path}
                try:
                    url = f"https://graph.microsoft.com/v1.0/drives/{sp.drive_id}/items/{file_id}/content"
                    resp = await client.get(url, headers=auth_headers)
                    resp.raise_for_status()

                    content = resp.content
                    mime_type, _ = mimetypes.guess_type(file_name or "")
                    blob_path = f"{blob_prefix}{relative_path}"
                    blob_client = self.async_container_client.get_blob_client(blob_path)

                    metadata = {
                        "collection_name": collection_name,
                        "owner_id": owner_id,
                        "source": "sharepoint",
                        "sharepoint_url": sharepoint_url,
                        "isDeleted": "false",
                        "handlers": collection_meta.get("handlers", "None"),
                        "users": collection_meta.get("users", "None"),
                        "public": collection_meta.get("public", "False"),
                    }
                    await blob_client.upload_blob(
                        io.BytesIO(content),
                        overwrite=True,
                        metadata=metadata,
                        content_settings=ContentSettings(content_type=mime_type) if mime_type else None,
                    )
                    result["status"] = "uploaded"
                    successful += 1
                except Exception as e:
                    logger.error(f"Failed to sync SharePoint file '{relative_path}' for collection {collection_name}: {e}")
                    result["status"] = "failed"
                    result["reason"] = str(e)
                    failed += 1
                results.append(result)

        if successful > 0:
            try:
                self.indexer_client.run_indexer("rag")
                logger.info(f"Indexer triggered after SharePoint sync for collection {collection_name}")
            except Exception as e:
                logger.warning(f"Failed to trigger indexer after SharePoint sync: {e}")

        logger.info(f"SharePoint sync complete for collection {collection_name}: {successful} successful, {failed} failed")
        return {"successful": successful, "failed": failed, "results": results}

    async def delete_collection_files_background(
        self,
        owner_id: str,
        collection_name: str,
        filenames: list[str],
    ) -> None:
        """Expand folder paths, soft-delete all blobs, run indexer, then hard-delete."""
        base_prefix = f"{owner_id}/{collection_name}/"

        # Expand folders to individual blob paths
        resolved: list[str] = []
        for item in filenames:
            if item.endswith("/"):
                async for blob in self.async_container_client.list_blobs(
                    name_starts_with=f"{base_prefix}{item}",
                    include=["metadata"],
                ):
                    blob_meta = blob.metadata or {}
                    if blob_meta.get("isDeleted", "false").lower() != "true":
                        resolved.append(blob.name)
            else:
                resolved.append(f"{base_prefix}{item}" if not item.startswith(base_prefix) else item)

        if not resolved:
            logger.info(f"delete_collection_files_background: nothing to delete for {collection_name}")
            return

        # Step 1 — mark all as deleted
        for blob_path in resolved:
            try:
                blob_client = self.async_container_client.get_blob_client(blob_path)
                props = await blob_client.get_blob_properties()
                meta = dict(props.metadata or {})
                meta["isDeleted"] = "true"
                await blob_client.set_blob_metadata(meta)
            except Exception as e:
                logger.warning(f"Failed to soft-delete blob '{blob_path}': {e}")

        # Step 2 — run indexer once (removes docs from search index via soft-delete policy)
        try:
            self.indexer_client.run_indexer("rag")
            logger.info(f"Indexer triggered for batch delete on collection {collection_name}")
        except Exception as e:
            logger.warning(f"Failed to trigger indexer after batch delete: {e}")

        # Step 3 — hard delete all blobs
        for blob_path in resolved:
            try:
                blob_client = self.async_container_client.get_blob_client(blob_path)
                await blob_client.delete_blob()
            except Exception as e:
                logger.warning(f"Failed to hard-delete blob '{blob_path}': {e}")

        logger.info(f"Batch delete complete for collection {collection_name}: {len(resolved)} blobs removed")

rag_service = RagService()
