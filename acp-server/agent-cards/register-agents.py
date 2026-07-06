"""
This script is used to:
 1. create index for agent registry that is used by core to retrieve agents.
 2. upload json files to blob used as data source by the indexer
 3. test retrieval

"""
from azure.storage.blob import BlobServiceClient
from azure.search.documents.indexes import SearchIndexerClient, SearchIndexClient
from azure.identity import DefaultAzureCredential, EnvironmentCredential
from openai import AzureOpenAI
from azure.core.exceptions import ResourceNotFoundError
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizableTextQuery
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
    CustomEntityLookupSkill,
    InputFieldMappingEntry,
    OutputFieldMappingEntry,
    FieldMapping,
    FieldMappingFunction,
    HighWaterMarkChangeDetectionPolicy,
    SoftDeleteColumnDeletionDetectionPolicy,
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
from datetime import datetime
import os, time, asyncio
import json


# Blob storage
BLOB_UPLOAD_TIMEOUT = float(os.getenv("BLOB_UPLOAD_TIMEOUT", 10))
blob_service_client = BlobServiceClient.from_connection_string(
    os.getenv("BLOB_CONNECTION_STRING")
)

azure_openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
azure_openai_embedding_deployment = "openaiADA"
embedding_client = AzureOpenAI(azure_ad_token_provider=DefaultAzureCredential(),
                    azure_deployment=azure_openai_embedding_deployment)
embedding_model_name = "text-embedding-ada-002"
azure_openai_embedding_dimensions = 1536

# AI Search
container_name = "rag-agent-registry"
AI_search_endpoint = os.getenv("AZURE_SEARCH_ENDPOINT", "")
indexer_client = SearchIndexerClient(AI_search_endpoint, DefaultAzureCredential())
index_client = SearchIndexClient(AI_search_endpoint, DefaultAzureCredential())

vector_search = VectorSearch(
        algorithms=[
            HnswAlgorithmConfiguration(
                name="rag-agent-registry-Hnsw"
            )
        ],
        profiles=[
            VectorSearchProfile(
                name="rag-agent-registry-HnswProfile",
                algorithm_configuration_name="rag-agent-registry-Hnsw",
                vectorizer_name="rag-agent-registry-Vectorizer"
            )
        ],
        vectorizers=[
            AzureOpenAIVectorizer(
                vectorizer_name="rag-agent-registry-Vectorizer",
                parameters=AzureOpenAIVectorizerParameters(
                    resource_url=azure_openai_endpoint,
                    deployment_name=azure_openai_embedding_deployment,
                    model_name=embedding_model_name,
                )
            )
        ]
    )

semantic_config = SemanticConfiguration(
    name="agent-registry-semantic-config",
    prioritized_fields=SemanticPrioritizedFields(
        title_field=SemanticField(field_name="name"),
        content_fields=[SemanticField(field_name="description"), SemanticField(field_name="system_prompt")]
    )
)
semantic_search = SemanticSearch(configurations=[semantic_config])


# Helper functions
def indexer_exists(indexer_client, indexer_name: str) -> bool:
    try:
        indexer_client.get_indexer(indexer_name)
        return True
    except ResourceNotFoundError:
        return False


# Initializes the container, datasource, skill set and index
async def create_agent_registry():
    # container name == indexer, index, datasource name
    container_client = blob_service_client.get_container_client(container_name)

    try:
        container_client.create_container()
    except Exception as e:
        pass

    if indexer_exists(indexer_client, container_name):
        print("Indexer already exists")
        return

    try:
        # Create data source
        data_source = SearchIndexerDataSourceConnection(
            name=container_name,
            type=SearchIndexerDataSourceType.AZURE_BLOB,
            connection_string=os.getenv("BLOB_CONNECTION_STRING"),
            container=SearchIndexerDataContainer(name=container_name),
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
        indexer_client.create_or_update_data_source_connection(data_source)
    except Exception as e:
        print(f"Failed to create data source: {str(e)}")
        return

    try:

        # Create index
        index = SearchIndex(
            name=container_name,
            fields=[
                SimpleField(name="id", type="Edm.String", key=True, filterable=True),
                SearchableField(name="name", type="Edm.String"),
                SearchableField(name="description", type="Edm.String"),
                SearchableField(name="system_prompt", type="Edm.String"),
                SearchField(name="nameVector", type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                            searchable=True, vector_search_dimensions=azure_openai_embedding_dimensions,
                            vector_search_profile_name="rag-agent-registry-HnswProfile"),
                SearchField(name="descriptionVector", type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                            searchable=True, vector_search_dimensions=azure_openai_embedding_dimensions,
                            vector_search_profile_name="rag-agent-registry-HnswProfile"),
                SearchField(name="systemPromptVector", type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                            searchable=True, vector_search_dimensions=azure_openai_embedding_dimensions,
                            vector_search_profile_name="rag-agent-registry-HnswProfile"),
                SimpleField(name="metadata", type="Edm.String", filterable=False, sortable=False,
                            facetable=False),
                SimpleField(name="agent_type", type="Edm.String", filterable=False, sortable=False,
                            facetable=False),
                SimpleField(name="server_url", type="Edm.String", filterable=False, sortable=False,
                            facetable=False),
                SimpleField(name="isDeleted", type="Edm.Boolean"),
                SimpleField(name="metadata_storage_name", type="Edm.String", filterable=False, sortable=False,
                            facetable=False), # path to blob
            ],
            vector_search=vector_search,
            semantic_search=semantic_search
        )
        index_client.create_index(index)
    except Exception as e:
        print(f"Failed to create index: {str(e)}")
        return

    try:
        skills = [
            AzureOpenAIEmbeddingSkill(
                resource_url=azure_openai_endpoint,
                name="nameEmbeddingSkill",
                description="Vectorize name",
                context="/document/name",
                inputs=[InputFieldMappingEntry(name="text", source="/document/name")],
                outputs=[OutputFieldMappingEntry(name="embedding", target_name="nameVector")],
                model_name=embedding_model_name,
                deployment_name=azure_openai_embedding_deployment
            ),
            AzureOpenAIEmbeddingSkill(
                resource_url=azure_openai_endpoint,
                name="descriptionEmbeddingSkill",
                description="Vectorize description",
                context="/document/description",
                inputs=[InputFieldMappingEntry(name="text", source="/document/description")],
                outputs=[OutputFieldMappingEntry(name="embedding", target_name="descriptionVector")],
                model_name=embedding_model_name,
                deployment_name=azure_openai_embedding_deployment
            ),
            AzureOpenAIEmbeddingSkill(
                resource_url=azure_openai_endpoint,
                name="systemPromptEmbeddingSkill",
                description="Vectorize system prompt",
                context="/document/metadata/system_prompt",
                inputs=[InputFieldMappingEntry(name="text", source="/document/metadata/system_prompt")],
                outputs=[OutputFieldMappingEntry(name="embedding", target_name="systemPromptVector")],
                model_name=embedding_model_name,
                deployment_name=azure_openai_embedding_deployment
            ),
        ]

        skill_set = SearchIndexerSkillset(
            name=container_name,
            description="RAG skillset for agent registry",
            skills=skills
        )
        indexer_client.create_or_update_skillset(skill_set)

    except Exception as e:
        print(f"Failed to create skills: {str(e)}")
        return

    try:
        # Create indexer
        indexer = SearchIndexer(
            name=container_name,
            data_source_name=container_name,
            target_index_name=container_name,
            skillset_name=container_name,
            parameters=IndexingParameters(configuration=IndexingParametersConfiguration(parsing_mode="json", query_timeout=None)),
            field_mappings=[
                FieldMapping(source_field_name="metadata_storage_name", target_field_name="id",
                             mapping_function=FieldMappingFunction(name="base64Encode")),
                FieldMapping(source_field_name="metadata_storage_name", target_field_name="metadata_storage_name"),
                FieldMapping(source_field_name="name", target_field_name="name"),
                FieldMapping(source_field_name="description", target_field_name="description"),
                FieldMapping(source_field_name="/metadata/system_prompt", target_field_name="system_prompt"),
                FieldMapping(source_field_name="/metadata/agent_type", target_field_name="agent_type"),
                FieldMapping(source_field_name="/metadata/server_url", target_field_name="server_url"),
                FieldMapping(source_field_name="metadata", target_field_name="metadata"),
                FieldMapping(source_field_name="isDeleted", target_field_name="isDeleted"),
            ],
            output_field_mappings=[
                FieldMapping(source_field_name="/document/description/descriptionVector", target_field_name="descriptionVector"),
                FieldMapping(source_field_name="/document/name/nameVector", target_field_name="nameVector"),
                FieldMapping(source_field_name="/document/metadata/system_prompt/systemPromptVector", target_field_name="systemPromptVector"),
            ]
        )
        indexer_client.create_or_update_indexer(indexer)
    except Exception as e:
        print(f"Failed to create indexer: {str(e)}")
        return

    return print("success")


async def register_agent(file_path):
    result = {"filename": file_path}
    container_client = blob_service_client.get_container_client(container_name)

    try:
        with open(file_path, "rb") as f:
            file_size = os.fstat(f.fileno()).st_size
            if file_size > 10 * 1024 * 1024:
                result["status"] = "failed"
                result["reason"] = "File too large"
                print(result)
                return

            blob_client = container_client.get_blob_client(os.path.basename(file_path))
            start_time = time.time()

            try:
                await asyncio.wait_for(
                    asyncio.to_thread(
                        lambda: blob_client.upload_blob(f, overwrite=True)
                    ),
                    timeout=BLOB_UPLOAD_TIMEOUT
                )
                result["status"] = "uploaded"
                result["time"] = str(round(time.time() - start_time, 4))

            except asyncio.TimeoutError:
                result["status"] = "failed"
                result["reason"] = "Upload timed out"

            except Exception as e:
                result["status"] = "failed"
                result["reason"] = str(e)

    except Exception as e:
        result["status"] = "failed"
        result["reason"] = f"Unknown error: {str(e)}"

    # Optional: Run indexer
    try:
        indexer_client.run_indexer(container_name)
    except Exception as e:
        result["indexer"] = f"Indexer run failed: {str(e)}"

    print(result)


async def retrieve_agent(query):

    search_client = SearchClient(
        endpoint=AI_search_endpoint,
        index_name=container_name,
        credential=DefaultAzureCredential()
    )

    # Selects 5 nearest vector matches for both name and description
    # Then merges the results to rank the top 3
    # semantic reranking is optional
    search_results = search_client.search(
        # search_text=query,
        semantic_query=query,
        vector_queries=[
            VectorizableTextQuery(
                text=query,
                k_nearest_neighbors=5,
                fields="nameVector"
            ),
            VectorizableTextQuery(
                text=query,
                k_nearest_neighbors=5,
                fields="descriptionVector"
            ),
            VectorizableTextQuery(
                text=query,
                k_nearest_neighbors=5,
                fields="systemPromptVector"
            ),
        ],
        query_type="semantic",
        semantic_configuration_name="agent-registry-semantic-config",
        query_caption="extractive",
        select=["name", "description", 'system_prompt', 'agent_type', 'server_url'],
        top=3
    )

    results_list = list(search_results)

    if not results_list:
        print("No matching documents found.")

    print(results_list)

if __name__ == "__main__":
    # asyncio.run(create_agent_registry())
    # indexer_client.run_indexer(container_name)
    asyncio.run(register_agent(f"news_agent.json"))
    asyncio.run(register_agent(f"weather_agent.json"))
    # asyncio.run(retrieve_agent("news agent"))