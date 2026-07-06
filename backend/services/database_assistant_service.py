import logging
import os

from azure.core.exceptions import ResourceNotFoundError
from azure.identity import DefaultAzureCredential
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    AzureOpenAIVectorizer,
    AzureOpenAIVectorizerParameters,
    HnswAlgorithmConfiguration,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SearchableField,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)

logger = logging.getLogger(__name__)


class DatabaseAssistantService:
    """Ensures Azure AI Search index infrastructure exists for database assistants."""

    def __init__(self):
        self.index_name = os.getenv("DATABASE_ASSISTANT_INDEX_NAME", "database-assistant")

    async def initialize(self) -> None:
        """
        Initialize database assistant infrastructure.

        This is intentionally non-fatal: startup should continue even if provisioning fails.
        """
        logger.info("Initializing Database Assistant Service")

        search_endpoint = os.getenv("AZURE_SEARCH_ENDPOINT", "").strip()
        openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "").strip()

        if not search_endpoint:
            logger.warning("Database Assistant Service skipped: AZURE_SEARCH_ENDPOINT is not set.")
            return

        if not openai_endpoint:
            logger.warning("Database Assistant Service skipped: AZURE_OPENAI_ENDPOINT is not set.")
            return

        vector_dimensions = int(os.getenv("AZURE_OPENAI_EMBEDDING_DIMENSIONS", "1536"))
        embedding_deployment = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "openaiADA")

        try:
            self._ensure_index(
                endpoint=search_endpoint,
                openai_endpoint=openai_endpoint,
                embedding_deployment=embedding_deployment,
                vector_dimensions=vector_dimensions,
            )
            logger.info("Database Assistant Service initialized successfully")
        except Exception as e:
            logger.error(
                "Database Assistant Service initialization failed (continuing startup): %s",
                str(e),
            )

    def _ensure_index(
            self,
            endpoint: str,
            openai_endpoint: str,
            embedding_deployment: str,
            vector_dimensions: int,
    ) -> None:
        """Create the index when missing; otherwise keep the existing index."""
        index_client = SearchIndexClient(endpoint=endpoint, credential=DefaultAzureCredential())

        try:
            index_client.get_index(self.index_name)
            logger.info("Database Assistant index '%s' already exists", self.index_name)
            return
        except ResourceNotFoundError:
            logger.info("Database Assistant index '%s' not found; creating it", self.index_name)
        except Exception as e:
            logger.error(
                "Failed checking Database Assistant index '%s': %s",
                self.index_name,
                str(e),
            )
            raise

        vectorizer_name = f"{self.index_name}-Vectorizer"
        profile_name = f"{self.index_name}-HnswProfile"
        algorithm_name = f"{self.index_name}-Hnsw"

        fields = [
            SimpleField(name="id", type=SearchFieldDataType.String, key=True, filterable=True),
            SearchableField(name="content", type=SearchFieldDataType.String, searchable=True, retrievable=True),
            SimpleField(name="type", type=SearchFieldDataType.String, filterable=True, facetable=True),
            SimpleField(name="assistant_id", type=SearchFieldDataType.String, filterable=True, facetable=True),
            SearchableField(name="question", type=SearchFieldDataType.String, searchable=True, retrievable=True),
            SearchableField(name="sql", type=SearchFieldDataType.String, searchable=True, retrievable=True),
            SearchField(
                name="vector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=vector_dimensions,
                vector_search_profile_name=profile_name,
            ),
        ]

        vector_search = VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name=algorithm_name)],
            profiles=[
                VectorSearchProfile(
                    name=profile_name,
                    algorithm_configuration_name=algorithm_name,
                    vectorizer_name=vectorizer_name,
                )
            ],
            vectorizers=[
                AzureOpenAIVectorizer(
                    vectorizer_name=vectorizer_name,
                    parameters=AzureOpenAIVectorizerParameters(
                        resource_url=openai_endpoint,
                        deployment_name=embedding_deployment,
                        model_name="text-embedding-ada-002",
                    ),
                )
            ],
        )

        index = SearchIndex(name=self.index_name, fields=fields, vector_search=vector_search)
        index_client.create_index(index)
        logger.info("Database Assistant index '%s' created successfully", self.index_name)


database_assistant_service = DatabaseAssistantService()
