"""
Simple Assistant File Service

This service manages file uploads for AI assistants using a unified Azure AI Search architecture.
ONE set of search indexes serves ALL assistants, with data isolation
achieved through metadata filtering.

ARCHITECTURE OVERVIEW:
- One blob container stores all files: 'simple-assistant-files'
- Files organized by path: {owner_id}/{assistant_id}/{filename}
- ONE parent index: 'simple-assistant-files' (full documents)
- ONE child index: 'simple-assistant-files-pages' (document chunks)
- Metadata fields (assistant_id, owner_id) enable filtering for isolation
- All searches filter by these metadata fields to isolate data per assistant
"""

import asyncio
import base64
import io
import json
import logging
import math
import mimetypes
import os
import re
import urllib.parse
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from functools import wraps
from typing import List, Optional, Tuple
from urllib.parse import quote

import msal
import openai
import pymupdf
import requests
from azure.core.exceptions import (
    ResourceExistsError,
    ResourceNotFoundError,
    AzureError,
    ServiceRequestError,
    HttpResponseError
)
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from azure.identity.aio import DefaultAzureCredential as AsyncDefaultAzureCredential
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
    AzureOpenAIVectorizer,
    AzureOpenAIVectorizerParameters,
    DocumentIntelligenceLayoutSkill,
    DocumentIntelligenceLayoutSkillChunkingProperties,
    DocumentIntelligenceLayoutSkillExtractionOptions,
    DocumentIntelligenceLayoutSkillOutputFormat,
    DocumentIntelligenceLayoutSkillOutputMode,
    SearchIndexerIndexProjection,
    SearchIndexerIndexProjectionSelector,
    ImageAnalysisSkill,
    IndexingParameters,
    AIServicesAccountIdentity,
    ShaperSkill,
    SearchIndexerKnowledgeStore,
    SearchIndexerKnowledgeStoreProjection,
    SearchIndexerKnowledgeStoreFileProjectionSelector,
    SplitSkill
)
from azure.search.documents.models import VectorizableTextQuery
from azure.storage.blob import BlobServiceClient, ContentSettings, generate_blob_sas, BlobSasPermissions
from azure.storage.blob.aio import BlobServiceClient as AsyncBlobServiceClient
from azure.storage.queue import QueueServiceClient
from environment import environment
from fastapi import UploadFile
from langchain_text_splitters import RecursiveCharacterTextSplitter
from openai import AsyncAzureOpenAI
from opentelemetry import trace
from services.pdf_image_extraction import extract_images_from_pdf, caption_image, build_combined_caption
from services.sharepoint import Sharepoint, SharepointConfig

# Initialize module-level logger for this service
logger = logging.getLogger(__name__)

# Initialize OpenTelemetry tracer for distributed tracing
tracer = trace.get_tracer(__name__)


@dataclass
class ServiceConfig:
    """
    Configuration container for the Simple Assistant File Service.
    
    Attributes:
        Blob Storage Configuration:
            blob_connection_string: Azure Blob Storage connection string (required)
            blob_upload_timeout: Maximum seconds to wait for file upload (default: 30)
            blob_upload_max_size_mb: Maximum file size in megabytes (default: 10)
            container_name: Name of blob container for all files (default: "simple-assistant-files")
        
        Azure AI Search Configuration:
            search_endpoint: Azure AI Search service endpoint URL (required)
            index_name: Base name for search indexes (default: "simple-assistant-files")
        
        Azure OpenAI Configuration:
            openai_endpoint: Azure OpenAI service endpoint URL (required)
            openai_embedding_deployment: Deployment name for embedding model (default: "text-embedding-3-small")
            openai_embedding_model: Model name for embeddings (default: "text-embedding-3-small")
            openai_embedding_dimensions: Vector dimensions for embeddings (default: 1536)
        
        Document Processing Configuration:
            chunk_size: Maximum characters per document chunk (default: 1000)
            chunk_overlap: Character overlap between chunks for context continuity (default: 200)
        
        Reliability Configuration:
            max_retries: Maximum retry attempts for transient failures (default: 3)
            retry_delay: Initial delay in seconds between retries (default: 1.0)
            max_concurrent_uploads: Maximum simultaneous file uploads (default: 10)
    """
    # Blob storage configuration
    blob_connection_string: str  # Required: connection string for Azure Blob Storage
    blob_upload_timeout: float = 10.0  # Timeout in seconds for file uploads
    blob_upload_max_size_mb: int = 10  # Maximum file size in MB — hard reject on upload (0 = disabled)
    batch_upload_max_size_mb: int = 100  # Maximum total batch size in MB (0 = disabled)
    container_name: str = "simple-assistant-files"  # Single container for all assistants
    
    # Azure AI Search configuration
    search_endpoint: str = ""  # Required: Azure AI Search service URL
    index_name: str = "simple-assistant-files"  # Base name for indexes
    
    # Azure OpenAI configuration
    openai_endpoint: str = ""  # Required: Azure OpenAI service URL
    openai_embedding_deployment: str = "text-embedding-3-small"  # Deployment name for embeddings
    openai_embedding_model: str = "text-embedding-3-small"  # Model for vector embeddings
    openai_embedding_dimensions: int = 1536  # Dimension of embedding vectors (text-embedding-3-small = 1536)
    
    # Document chunking configuration
    chunk_size: int = 1000  # Characters per chunk
    chunk_overlap: int = 200
    
    # Retry configuration for resilience
    max_retries: int = 3  # Retry up to 3 times on transient failures
    retry_delay: float = 1.0  # Start with 1 second, then exponential backoff
    
    # Concurrency configuration
    max_concurrent_uploads: int = 10  # Limit concurrent uploads to avoid overwhelming Azure
    openai_embedding_concurrency: int = 5  # Limit concurrent embedding calls to avoid rate limits
    
    # Indexer optimization configuration
    indexer_batch_size: int = 10  # Documents per indexing batch (standard indexer)
    di_batch_size: int = 1  # Documents per batch for DI indexer (1 = safest for large docs)
    max_degree_of_parallelism: int = 2  # Parallel threads for indexing
    
    # Push-index threshold: PDFs at or above this size (MB) are indexed directly
    push_index_threshold_mb: int = 10
    push_index_concurrency: int = 4  # Limit concurrent push-index jobs
    vision_caption_concurrency: int = 10  # Workers calling Azure Vision API (rate-limits calls process-wide)
    vision_caption_timeout: float = 45.0  # Seconds before a single Vision API call is abandoned

    # Azure Queue configuration for durable push-index jobs
    push_index_queue_name: str = "push-index-jobs"  # Queue name in same storage account
    push_index_visibility_timeout: int = 1800  # 30 minutes: large PDFs can take 20+ min to embed
    push_index_poll_interval: int = 5  # Seconds between queue polls when empty

    # Vision indexing configuration
    enable_vision_indexing: bool = True  # Enable image extraction and captioning from PDFs
    max_images_per_doc: int = 3000  # Limit images per document to control costs
    vision_image_max_size_mb: int = 8  # Azure Vision API limit: 8 MB per image
    min_image_width_px: int = 150  # Exclude tiny extracted image artifacts at query time
    min_image_height_px: int = 150  # Exclude tiny extracted image artifacts at query time
    di_skill_timeout: str = "PT3M50S"  # DocumentIntelligenceLayoutSkill timeout (ISO 8601, max 230s = PT3M50S)
    
    # Knowledge store configuration (for image file projections)
    image_projection_container: str = "simple-assistant-files-images"  # Blob container for extracted images
    
    # MSAL authentication configuration
    MSAL_CLIENT_ID: str = ""  # Azure AD application client ID for MSAL authentication
    
    # Azure AI Services configuration (for vision skills with managed identity)
    foundry_endpoint: str = ""  # Azure AI Services subdomain URL
    vision_endpoint: str = ""   # Azure Vision endpoint for push-index image captioning

    @classmethod
    def from_environment(cls) -> "ServiceConfig":
        """
        Create configuration from environment variables.
        
        Required: BLOB_CONNECTION_STRING, AZURE_SEARCH_ENDPOINT, AZURE_OPENAI_ENDPOINT
        
        Raises:
            ValueError: If required environment variables are missing
        """
        # Validate required environment variables and fail fast if missing
        if not environment.BLOB_CONNECTION_STRING:
            raise ValueError("BLOB_CONNECTION_STRING environment variable is required")
        
        search_endpoint = os.getenv("AZURE_SEARCH_ENDPOINT", "")
        if not search_endpoint:
            raise ValueError("AZURE_SEARCH_ENDPOINT environment variable is required")
        
        openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
        if not openai_endpoint:
            raise ValueError("AZURE_OPENAI_ENDPOINT environment variable is required")
        
        # Create and return config instance with environment values
        return cls(
            blob_connection_string=environment.BLOB_CONNECTION_STRING,
            blob_upload_timeout=float(os.getenv("BLOB_UPLOAD_TIMEOUT", "10")),
            blob_upload_max_size_mb=int(os.getenv("BLOB_UPLOAD_MAX_SIZE_MB", "10")),
            batch_upload_max_size_mb=int(os.getenv("BATCH_UPLOAD_MAX_SIZE_MB", "100")),
            search_endpoint=search_endpoint,
            openai_endpoint=openai_endpoint,
            chunk_size=int(os.getenv("CHUNK_SIZE", "1000")),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "200")),
            max_retries=int(os.getenv("MAX_RETRIES", "3")),
            retry_delay=float(os.getenv("RETRY_DELAY", "1.0")),
            max_concurrent_uploads=int(os.getenv("MAX_CONCURRENT_UPLOADS", "10")),
            openai_embedding_concurrency=int(os.getenv("OPENAI_EMBEDDING_CONCURRENCY", "5")),
            indexer_batch_size=int(os.getenv("INDEXER_BATCH_SIZE", "10")),
            di_batch_size=int(os.getenv("DI_BATCH_SIZE", "1")),
            max_degree_of_parallelism=int(os.getenv("MAX_DEGREE_OF_PARALLELISM", "2")),
            push_index_threshold_mb=int(os.getenv("PUSH_INDEX_THRESHOLD_MB", "10")),
            push_index_concurrency=int(os.getenv("PUSH_INDEX_CONCURRENCY", "4")),
            vision_caption_concurrency=int(os.getenv("VISION_CAPTION_CONCURRENCY", "10")),
            vision_caption_timeout=float(os.getenv("VISION_CAPTION_TIMEOUT", "45")),
            push_index_queue_name=os.getenv("PUSH_INDEX_QUEUE_NAME", "push-index-jobs"),
            push_index_visibility_timeout=int(os.getenv("PUSH_INDEX_VISIBILITY_TIMEOUT", "1800")),
            push_index_poll_interval=int(os.getenv("PUSH_INDEX_POLL_INTERVAL", "5")),
            enable_vision_indexing=os.getenv("ENABLE_VISION_INDEXING", "true") == "true",
            max_images_per_doc=int(os.getenv("MAX_IMAGES_PER_DOC", "3000")),
            min_image_width_px=int(os.getenv("MIN_IMAGE_WIDTH_PX", "150")),
            min_image_height_px=int(os.getenv("MIN_IMAGE_HEIGHT_PX", "150")),
            di_skill_timeout=os.getenv("DI_SKILL_TIMEOUT", "PT3M50S"),
            MSAL_CLIENT_ID=os.getenv("MSAL_CLIENT_ID", ""),
            foundry_endpoint=os.getenv("FOUNDRY_ENDPOINT", ""),
            vision_endpoint=os.getenv("AZURE_VISION_ENDPOINT", ""),
            image_projection_container=os.getenv("IMAGE_PROJECTION_CONTAINER", "simple-assistant-files-images")
        )


def retry_on_transient_error(max_attempts: int = 3, delay: float = 1.0):
    """
    Decorator that automatically retries functions when transient Azure errors occur.
    
    Transient errors are temporary failures that often succeed when retried:
    - Network timeouts or packet loss
    - Service temporarily unavailable (503 errors)
    - Connection resets
    - Rate limiting (429 errors)
    
    Args:
        max_attempts: Maximum number of attempts (including initial try). Default: 3
        delay: Initial delay in seconds between retries. Default: 1.0
               Each retry doubles this (exponential backoff)
    
    Returns:
        Decorator function that wraps the target function with retry logic
    
    Raises:
        The last exception encountered if all retry attempts fail
        Only retries on ServiceRequestError and AzureError exceptions
    """
    def decorator(func):
        """Inner decorator that receives the function to be wrapped"""
        
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            """
            Wrapper for async functions with retry logic.
            
            Uses asyncio.sleep for non-blocking delays between retries.
            """
            last_exception = None
            
            # Try up to max_attempts times
            for attempt in range(max_attempts):
                try:
                    # Attempt to execute the wrapped async function
                    return await func(*args, **kwargs)

                except (ServiceRequestError, AzureError, openai.OpenAIError) as e:
                    # Caught a transient error - decide whether to retry
                    last_exception = e
                    
                    if attempt < max_attempts - 1:
                        # Not the last attempt - wait and retry
                        # Exponential backoff: 1s, 2s, 4s, 8s, etc.
                        wait_time = delay * (2 ** attempt)
                        
                        logger.warning(
                            f"Attempt {attempt + 1}/{max_attempts} failed for {func.__name__}: {e}. "
                            f"Retrying in {wait_time}s..."
                        )
                        
                        # Non-blocking sleep in async context
                        await asyncio.sleep(wait_time)
                    else:
                        # Last attempt failed - log and give up
                        logger.error(f"All {max_attempts} attempts failed for {func.__name__}: {e}")
            
            # All attempts exhausted - raise the last exception
            raise last_exception
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            """
            Wrapper for synchronous functions with retry logic.
            
            Uses time.sleep for blocking delays.
            """
            last_exception = None
            
            # Try up to max_attempts times
            for attempt in range(max_attempts):
                try:
                    # Attempt to execute the wrapped sync function
                    return func(*args, **kwargs)

                except (ServiceRequestError, AzureError, openai.OpenAIError) as e:
                    # Caught a transient error - decide whether to retry
                    last_exception = e
                    
                    if attempt < max_attempts - 1:
                        # Not the last attempt - wait and retry
                        wait_time = delay * (2 ** attempt)
                        
                        logger.warning(
                            f"Attempt {attempt + 1}/{max_attempts} failed for {func.__name__}: {e}. "
                            f"Retrying in {wait_time}s..."
                        )
                        
                        # Blocking sleep in sync context
                        time.sleep(wait_time)
                    else:
                        # Last attempt failed - log and give up
                        logger.error(f"All {max_attempts} attempts failed for {func.__name__}: {e}")
            
            # All attempts exhausted - raise the last exception
            raise last_exception
        
        # Return appropriate wrapper based on function type
        return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper
    
    return decorator


class ValidationError(Exception):
    """
    Custom exception raised when input validation fails.
    
    This exception type allows callers to distinguish validation failures
    from other types of errors (network, Azure service errors, etc.).
    """
    pass


def check_assistant_access(
    user_id: str,
    user_email: str,
    assistant_metadata: dict,
    is_admin: bool = False
) -> bool:
    """check if user has access to assistant (owner, public, shared, or admin)"""
    # admin check - admins can access all assistants
    if is_admin:
        return True
    
    # owner check
    owner_id = assistant_metadata.get("owner", {}).get("id")
    if owner_id == user_id:
        return True
    
    # public check
    is_public = assistant_metadata.get("public") == "true"
    if is_public:
        return True
    
    # shared users check 
    shared_users = assistant_metadata.get("shared_users", [])
    if user_id in shared_users:
        return True
    
    # TODO: add group membership check when CWS groups are available
    return False


class SimpleAssistantFileService:
    """
    Service for managing Simple Assistant files using Azure services.
    
    ARCHITECTURE DETAILS:
        Storage Layer:
            - One blob container: 'simple-assistant-files'
            - Path-based organization: {owner_id}/{assistant_id}/{filename}
            - Each blob tagged with metadata: assistant_id, owner_id, isDeleted
        
        Search Layer:
            - Parent index: 'simple-assistant-files'
              Stores: Full documents with title, content, and metadata
              Fields: id, title, titleVector, pages, assistant_id, owner_id, isDeleted
            
            - Child index: 'simple-assistant-files-pages'
              Stores: Document chunks for RAG retrieval
              Fields: id, chunk, vector, parent_id, assistant_id, owner_id
            
            - Relationship: One parent document → Many child chunks
        
        Processing Pipeline:
            1. Files uploaded to blob storage with metadata tags
            2. Indexer scans blob container
            3. Skillset processes documents:
               - Splits into chunks (1000 chars, 200 char overlap)
               - Generates embeddings for title and chunks
            4. Results written to parent and child indexes
            5. Searches filter by assistant_id and owner_id
    
    Attributes:
        config: Service configuration instance
        blob_service_client: Azure Blob Storage client
        container_client: Client for the specific blob container
        indexer_client: Client for managing Azure AI Search indexers
        index_client: Client for managing Azure AI Search indexes
        embedding_client: Azure OpenAI client for generating embeddings
        vector_search: Vector search configuration for semantic search
        parent_semantic_search: Semantic configuration for parent index
        child_semantic_search: Semantic configuration for child index
        ALLOWED_EXTENSIONS: Set of permitted file extensions
    """
    
    # Whitelist of allowed file extensions
    ALLOWED_EXTENSIONS = {
        '.txt', '.md', '.pdf', '.docx', '.doc', '.xlsx', '.xls', 
        '.pptx', '.ppt', '.csv', '.json', '.xml', '.html', '.htm',
        '.rtf', '.yaml', '.yml',
        '.jpeg', '.jpg', '.png', '.bmp', '.tiff'
    } # Only tested with .txt!
    
    # File types supported by Azure Document Intelligence Layout skill
    DI_SUPPORTED_EXTENSIONS = {
        '.pdf', '.docx', '.pptx', '.html', '.htm',
        '.jpeg', '.jpg', '.png', '.bmp', '.tiff'
    }
    
    # File types NOT supported by Document Intelligence — processed by SplitSkill
    STANDARD_EXTENSIONS = {
        '.txt', '.md', '.doc', '.xls', '.ppt', '.csv', '.json', '.xml',
        '.rtf', '.yaml', '.yml', '.xlsx'
    }

    # Safety check: every allowed extension must be routed to exactly one indexer.
    # If an extension is in ALLOWED_EXTENSIONS but missing from both sets, it would
    # upload successfully but never get indexed — a silent, hard-to-debug failure.
    # This assertion fires at class definition time (import), not just at runtime.
    _UNROUTED = ALLOWED_EXTENSIONS - DI_SUPPORTED_EXTENSIONS - STANDARD_EXTENSIONS
    assert not _UNROUTED, (
        f"Extensions in ALLOWED_EXTENSIONS are not routed to any indexer: {_UNROUTED}. "
        "Add them to either DI_SUPPORTED_EXTENSIONS or STANDARD_EXTENSIONS."
    )
    del _UNROUTED  # clean up class namespace
    
    def __init__(self, config: Optional[ServiceConfig] = None):
        """
        Initialize the Simple Assistant File Service.
        
        Args:
            config: ServiceConfig instance. If None, loads from environment.
        
        Raises:
            ValueError: If required configuration is missing
        """
        # Load configuration from environment if not provided
        self.config = config or ServiceConfig.from_environment()
        
        # Expose commonly used config values as instance attributes
        # This maintains backward compatibility with code expecting these attributes
        self.index_name = self.config.index_name
        self.container_name = self.config.container_name
        
        logger.info("Initializing Simple Assistant File Service...")
        
        # Initialize all Azure service clients
        # Each method handles errors and logs status
        self._init_blob_client()
        self._init_search_clients()
        self._init_openai_client()
        
        # Configure vector and semantic search settings
        # These configs are used when creating indexes
        self._configure_vector_search()
        self._configure_semantic_search()
        
        # Ensure blob container exists
        # Idempotent - won't error if already exists
        self._ensure_container_exists()
        
        # Create shared search infrastructure if needed
        # Checks for existence first to avoid unnecessary work
        if not self._check_indexer_exists():
            self._create_shared_infrastructure()
        else:
            logger.info("Shared infrastructure already exists")
        
        # Semaphore limiting concurrent push-index jobs (embed + index large PDFs).
        self._push_index_semaphore = asyncio.Semaphore(self.config.push_index_concurrency)

        # Durable Azure Queue for push-index jobs 
        self._init_push_index_queue()
        
        # Semaphore limiting concurrent OpenAI embedding calls to prevent rate limiting
        self._openai_embedding_semaphore = asyncio.Semaphore(self.config.openai_embedding_concurrency)
        
        self._background_tasks: set = set()

        # Start worker tasks that poll the Azure Queue
        for i in range(self.config.push_index_concurrency):
            task = asyncio.create_task(self._push_index_worker(i))
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)

        # Caption queue: N workers = max N concurrent Vision API calls process-wide
        self._caption_queue: asyncio.Queue = asyncio.Queue()
        for i in range(self.config.vision_caption_concurrency):
            task = asyncio.create_task(self._caption_worker(i))
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)

        # Startup: re-enqueue any orphaned push-index blobs
        asyncio.create_task(self._recover_orphaned_push_index_jobs())

        # Every 12 hours: scan parent index for push-indexed docs (has_images eq true),
        asyncio.create_task(self._reconciliation_loop())
        
        logger.info("Simple Assistant File Service initialized successfully")
    
    def _init_blob_client(self):
        """
        Initialize Azure Blob Storage clients for file operations.
        
        Creates two clients:
        1. BlobServiceClient: Service-level client for account operations
        2. ContainerClient: Container-level client for blob operations
        
        The container client is scoped to 'simple-assistant-files' and
        is used for all file upload, download, and listing operations.
        
        Authentication Strategy:
        1. First, try managed identity
        2. If managed identity fails, fall back to connection string
        
        Raises:
            Exception: If both authentication methods fail
        """
        try:
            # Extract storage account name from connection string for managed identity
            # Connection string format: "DefaultEndpointsProtocol=https;AccountName=xxx;..."
            account_name = None
            if self.config.blob_connection_string:
                for part in self.config.blob_connection_string.split(';'):
                    if part.startswith('AccountName='):
                        account_name = part.split('=', 1)[1]
                        break
            
            # Try managed identity first
            if account_name:
                try:
                    credential = DefaultAzureCredential()
                    account_url = f"https://{account_name}.blob.core.windows.net"

                    self.blob_service_client = BlobServiceClient(
                        account_url=account_url,
                        credential=credential
                    )

                    # Test the connection by listing containers
                    # This ensures credentials work before proceeding
                    next(self.blob_service_client.list_containers(max_results=1), None)

                    # Async client uses the same account_url + credential
                    self.async_blob_service_client = AsyncBlobServiceClient(
                        account_url=account_url,
                        credential=credential
                    )
                    logger.info("Blob storage client initialized with managed identity")

                except Exception as managed_identity_error:
                    logger.warning(
                        f"Managed identity authentication failed: {managed_identity_error}. "
                        "Falling back to connection string..."
                    )
                    # Both clients fall back to the same connection string
                    self.blob_service_client = BlobServiceClient.from_connection_string(
                        self.config.blob_connection_string
                    )
                    self.async_blob_service_client = AsyncBlobServiceClient.from_connection_string(
                        self.config.blob_connection_string
                    )
                    logger.info("Blob storage client initialized with connection string")
            else:
                # No account name found, use connection string directly
                self.blob_service_client = BlobServiceClient.from_connection_string(
                    self.config.blob_connection_string
                )
                self.async_blob_service_client = AsyncBlobServiceClient.from_connection_string(
                    self.config.blob_connection_string
                )
                logger.info("Blob storage client initialized with connection string")

            # Create container clients — sync and async share the same auth path
            self.container_client = self.blob_service_client.get_container_client(
                self.config.container_name
            )
            self.async_container_client = self.async_blob_service_client.get_container_client(
                self.config.container_name
            )
            
        except Exception as e:
            logger.error(f"Failed to initialize blob storage client: {e}")
            raise

    def _init_push_index_queue(self):
        """
        Initialize Azure Queue client for push-index job persistence.
        Uses the same storage account as blob storage. Queue auto-creates if missing.
        """
        try:
            queue_service = QueueServiceClient.from_connection_string(
                self.config.blob_connection_string
            )
            self._push_index_queue_client = queue_service.get_queue_client(
                self.config.push_index_queue_name
            )
            # Create queue if it doesn't exist (idempotent)
            try:
                self._push_index_queue_client.create_queue()
                logger.info(f"Created push-index queue: {self.config.push_index_queue_name}")
            except ResourceExistsError:
                logger.info(f"Push-index queue already exists: {self.config.push_index_queue_name}")
            logger.info("Azure Queue client initialized for push-index jobs")
        except Exception as e:
            logger.error(f"Failed to initialize push-index queue: {e}")
            raise
    
    def _init_search_clients(self):
        """
        Initialize Azure AI Search clients for index and indexer management.
        
        Creates two clients:
        1. SearchIndexerClient: Manages indexers (data processing pipelines)
        2. SearchIndexClient: Manages indexes (schema definitions)
        
        Both clients use DefaultAzureCredential for authentication, which:
        - Uses managed identity in Azure environments
        - Falls back to local credentials (Azure CLI, VS Code, etc.) in development
        
        These clients are used during infrastructure creation and for
        triggering indexer runs after file operations.
        
        Raises:
            Exception: If client initialization fails (logged and re-raised)
        """
        try:
            # Sync credential for SearchIndexerClient / SearchIndexClient (sync SDK).
            self._search_credential = DefaultAzureCredential()
            self._async_search_credential = AsyncDefaultAzureCredential()
            
            # Create indexer client for managing data processing pipelines
            self.indexer_client = SearchIndexerClient(
                self.config.search_endpoint, 
                self._search_credential
            )
            
            # Create index client for managing search schemas
            self.index_client = SearchIndexClient(
                self.config.search_endpoint, 
                self._search_credential
            )
            
            logger.info("Azure AI Search clients initialized")
        except Exception as e:
            logger.error(f"Failed to initialize search clients: {e}")
            raise
    
    def _init_openai_client(self):
        """
        Initialize Azure OpenAI client for generating embeddings.
        """
        try:
            token_provider = get_bearer_token_provider(
                DefaultAzureCredential(),
                "https://cognitiveservices.azure.com/.default"
            )
            self.async_embedding_client = AsyncAzureOpenAI(
                azure_ad_token_provider=token_provider,
                api_version="2025-01-01-preview",
                azure_endpoint=self.config.openai_endpoint,
                azure_deployment=self.config.openai_embedding_deployment
            )
            
            logger.info("Azure OpenAI client initialized")
        except Exception as e:
            logger.error(f"Failed to initialize OpenAI client: {e}")
            raise
    
    def _configure_vector_search(self):
        """
        Configure vector search settings for semantic similarity search using HNSW algorithm.
        """
        self.vector_search = VectorSearch(
            algorithms=[
                # HNSW algorithm: fast approximate nearest neighbor search
                HnswAlgorithmConfiguration(name="simple-assistant-Hnsw")
            ],
            profiles=[
                # Profile connects algorithm with vectorizer
                VectorSearchProfile(
                    name="simple-assistant-HnswProfile",
                    algorithm_configuration_name="simple-assistant-Hnsw",
                    vectorizer_name="simple-assistant-Vectorizer"
                )
            ],
            vectorizers=[
                # Vectorizer generates embeddings using Azure OpenAI
                AzureOpenAIVectorizer(
                    vectorizer_name="simple-assistant-Vectorizer",
                    parameters=AzureOpenAIVectorizerParameters(
                        resource_url=self.config.openai_endpoint,
                        deployment_name=self.config.openai_embedding_deployment,
                        model_name=self.config.openai_embedding_model,
                    )
                )
            ]
        )
    
    def _configure_semantic_search(self):
        """
        Configure semantic search settings for both parent and child indexes.
        """
        # Parent index semantic config: prioritizes title and pages
        parent_semantic_config = SemanticConfiguration(
            name="simple-assistant-semantic-config",
            prioritized_fields=SemanticPrioritizedFields(
                title_field=SemanticField(field_name="title"),
                content_fields=[SemanticField(field_name="pages")]
            )
        )
        
        # Child index semantic config: focuses on chunk content AND image captions
        child_semantic_config = SemanticConfiguration(
            name="simple-assistant-pages-semantic-config",
            prioritized_fields=SemanticPrioritizedFields(
                content_fields=[
                    SemanticField(field_name="chunk"),
                    SemanticField(field_name="image_caption")  # Include image captions for semantic reranking
                ]
            )
        )
        
        # Wrap configurations in SemanticSearch objects
        self.parent_semantic_search = SemanticSearch(configurations=[parent_semantic_config])
        self.child_semantic_search = SemanticSearch(configurations=[child_semantic_config])
    
    def _ensure_container_exists(self):
        """
        Create blob container if it doesn't exist.
        """
        try:
            # Attempt to create container
            self.container_client.create_container()
            logger.info(f"Created container: {self.config.container_name}")
        except ResourceExistsError:
            # Container already exists - this is fine, not an error
            logger.info(f"Container already exists: {self.config.container_name}")
        except Exception as e:
            # Some other error occurred - log and re-raise
            logger.error(f"Failed to create container: {e}")
            raise
    
    def _check_indexer_exists(self) -> bool:
        """
        Check if both indexers (DI + standard) exist in Azure AI Search.
        
        Returns:
            bool: True if BOTH the DI and standard indexers exist, False otherwise
        """
        try:
            di_exists = self.indexer_exists(self.config.index_name)
            std_exists = self.indexer_exists(self.std_indexer_name)
            return di_exists and std_exists
        except Exception as e:
            logger.warning(f"Error checking indexers: {e}")
            return False
    
    def indexer_exists(self, indexer_name: str) -> bool:
        """
        Check if a specific indexer exists.
        
        Args:
            indexer_name: Name of the indexer to check
        
        Returns:
            bool: True if indexer exists, False otherwise
        """
        try:
            self.indexer_client.get_indexer(indexer_name)
            return True
        except ResourceNotFoundError:
            return False
    
    @property
    def std_indexer_name(self) -> str:
        """Name of the standard (non-DI) indexer."""
        return f"{self.config.index_name}-std"
    
    def _run_both_indexers(self):
        """
        Trigger both the DI and standard indexers.
        
        Runs both indexers so that all file types get processed.
        Logs warnings on failure but does not raise — indexers run on
        schedule anyway so files will eventually be indexed.
        """
        for name in [self.config.index_name, self.std_indexer_name]:
            try:
                self.indexer_client.run_indexer(name)
            except Exception as e:
                logger.warning(f"Failed to run indexer '{name}': {e}")
    
    @retry_on_transient_error(max_attempts=3, delay=2.0)
    def _create_shared_infrastructure(self):
        """
        Create the complete shared search infrastructure for ALL assistants.
        
        This method is only called once during service initialization if the
        infrastructure doesn't already exist. It creates:
        
        1. Data Source: Links blob container to indexer
           - Scans entire container (no path filtering)
           - Tracks changes via last modified timestamp
           - Supports soft delete via isDeleted metadata field
        
        2. Parent Index: Stores full documents
           - Fields: id, title, titleVector, pages, content
           - Isolation fields: assistant_id, owner_id, isDeleted
           - Enables full-text and vector search on documents
        
        3. Child Index: Stores document chunks
           - Fields: id, chunk, vector, parent_id
           - Isolation fields: assistant_id, owner_id (inherited)
           - Optimized for RAG retrieval of relevant passages
        
        4. Skillset: AI processing pipeline
           - Splits documents into chunks (1000 chars, 200 overlap)
           - Generates embeddings for title and chunks
           - Projects chunks to child index
        
        5. Indexer: Orchestrates the pipeline
           - Reads from data source
           - Applies skillset
           - Writes to indexes
           - Maps blob metadata to index fields
        
        FIELD MAPPING FLOW:
        Blob metadata → Indexer field mappings → Index fields → Search filters
        
        The decorator @retry_on_transient_error handles temporary Azure failures
        automatically with exponential backoff (2s, 4s, 8s delays).
        
        Raises:
            Exception: If infrastructure creation fails after retries
        
        Note:
            All Azure operations use create_or_update for idempotency.
        """
        logger.info("Creating shared Simple Assistant infrastructure...")

        try:
            # === STEP 1: CREATE DATA SOURCE ===
            # Data source tells indexer where to get documents (blob container)
            # Image extraction is controlled via indexer parameters (imageAction)
            data_source = SearchIndexerDataSourceConnection(
                name=self.config.index_name,  # Name matches index by convention
                type=SearchIndexerDataSourceType.AZURE_BLOB,  # Reading from blob storage
                connection_string=self.config.blob_connection_string,
                container=SearchIndexerDataContainer(
                    name=self.config.container_name
                    # No query parameter = scan ALL blobs in container
                ),
                description="Shared Simple Assistant files data source",
                # Track changes: only reprocess blobs modified since last run
                data_change_detection_policy=HighWaterMarkChangeDetectionPolicy(
                    high_water_mark_column_name="metadata_storage_last_modified"
                ),
                # Handle soft deletes: blobs with isDeleted=true are removed from index
                data_deletion_detection_policy=NativeBlobSoftDeleteDeletionDetectionPolicy()
            )
            self.indexer_client.create_or_update_data_source_connection(data_source)
            logger.info("Data source created/updated")

            # === STEP 2: CREATE PARENT INDEX ===
            # Parent index stores full documents with metadata for filtering
            parent_index = SearchIndex(
                name=self.config.index_name,
                fields=[
                    # Primary key: base64-encoded full blob URI (unique per document)
                    # Uses metadata_storage_path so owner_id/assistant_id/filename all factor in
                    SimpleField(name="id", type="Edm.String", key=True, filterable=True),
                    
                    # Document content as array of strings (chunks from skillset)
                    SearchableField(name="pages", type="Collection(Edm.String)"),
                    
                    # Document title (filename) - searchable
                    SearchableField(name="title", type="Edm.String"),
                    
                    # Title embedding vector for semantic search
                    SearchField(
                        name="titleVector",
                        type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                        searchable=True,
                        vector_search_dimensions=self.config.openai_embedding_dimensions,
                        vector_search_profile_name="simple-assistant-HnswProfile"
                    ),
                    
                    # === ISOLATION FIELDS ===
                    # assistant_id: Which assistant owns this document
                    SimpleField(name="assistant_id", type="Edm.String", filterable=True),
                    # owner_id: Which user owns this document
                    SimpleField(name="owner_id", type="Edm.String", filterable=True),
                    # isDeleted: Soft delete flag
                    SimpleField(name="isDeleted", type="Edm.Boolean", filterable=True),
                    
                    # Raw document content (not searchable, just stored)
                    SearchableField(name="content", type="Edm.String", 
                                  searchable=False, filterable=False, 
                                  sortable=False, facetable=False),
                    
                    # Original filename for reference
                    SimpleField(name="metadata_storage_name", type="Edm.String", 
                              filterable=False, sortable=False, facetable=False),
                    
                    # === VISION PIPELINE FIELDS ===
                    # image_count: Number of images extracted from document
                    SimpleField(name="image_count", type="Edm.Int32", filterable=True, 
                              sortable=False, facetable=False),
                    

                    # OLD - has_images: Quick filter for "documents with images"

                    # comment above was the original intent. However, this field was never
                    # truly populated. Thus, it was repurposed to identify documents being pushed
                    # directly, outside of an indexer. At the time, the name cannot be changed since the 
                    # index was already created. 
                    SimpleField(name="has_images", type="Edm.Boolean", filterable=True)
                ],
                # Apply vector search configuration
                vector_search=self.vector_search,
                # Apply semantic search configuration
                semantic_search=self.parent_semantic_search
            )
            self.index_client.create_or_update_index(parent_index)
            logger.info("Parent index created/updated")

            # === STEP 3: CREATE CHILD INDEX ===
            # Child index stores document chunks for granular RAG retrieval
            child_index = SearchIndex(
                name=f"{self.config.index_name}-pages",  # Convention: base-name + "-pages"
                fields=[
                    # Primary key: unique ID for each chunk
                    SearchableField(name="id", type="Edm.String", 
                                  key=True, filterable=True, analyzer_name="keyword"),
                    
                    # Foreign key: links to parent document (identifier, not searchable text)
                    SimpleField(name="parent_id", type="Edm.String", filterable=True),
                    
                    # Parent key fields for index projections (required for multiple selectors)
                    SimpleField(name="text_parent_key", type="Edm.String", filterable=True),
                    SimpleField(name="image_parent_key", type="Edm.String", filterable=True),
                    # Original filename for tracing chunks back to source
                    SimpleField(name="metadata_storage_name", type="Edm.String", filterable=True),
                    
                    # Chunk text content (searchable)
                    SearchableField(name="chunk", type="Edm.String"),
                    
                    # Chunk embedding vector for semantic search
                    SearchField(
                        name="vector",
                        type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                        searchable=True,
                        vector_search_dimensions=self.config.openai_embedding_dimensions,
                        vector_search_profile_name="simple-assistant-HnswProfile"
                    ),
                    
                    # === ISOLATION FIELDS (INHERITED FROM PARENT) ===
                    # These are mapped from parent document's metadata
                    # Enables filtering: "show only chunks for assistant X"
                    SimpleField(name="assistant_id", type="Edm.String", filterable=True),
                    SimpleField(name="owner_id", type="Edm.String", filterable=True),
                    
                    # === VISION PIPELINE FIELDS ===
                    # image_caption: AI-generated caption for image content
                    # filterable=True needed for proximity search (image_caption ne null)
                    SearchableField(name="image_caption", type="Edm.String", filterable=True),
                    # caption_vector: Embedding of image caption for semantic search
                    SearchField(
                        name="caption_vector",
                        type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                        searchable=True,
                        vector_search_dimensions=self.config.openai_embedding_dimensions,
                        vector_search_profile_name="simple-assistant-HnswProfile"
                    ),
                    # caption_confidence: Confidence score from Vision API (string in output)
                    SimpleField(name="caption_confidence", type="Edm.String", filterable=True),
                    # source_page_number: Page number (1-based) from DocumentIntelligenceLayoutSkill or image pipeline
                    SimpleField(name="source_page_number", type="Edm.Int32", filterable=True, sortable=True),
                    # bounding_polygons: JSON string of x,y coordinates (inches) per chunk on the page.
                    # Enables pixel-precise text highlighting in PDF viewers (e.g. PDF.js).
                    # Format: [[{"x":1.55,"y":0.40},{"x":6.97,...}], ...] one polygon per text region.
                    SimpleField(name="bounding_polygons", type="Edm.String"),
                    # image dimensions from normalized_images (for query-time tiny image filtering)
                    SimpleField(name="image_width", type="Edm.Int32", filterable=True),
                    SimpleField(name="image_height", type="Edm.Int32", filterable=True),
                    
                    # === KNOWLEDGE STORE IMAGE PATH ===
                    # content_path: Stores "<container>/<imagePath>" built by the ShaperSkill.
                    # imagePath is populated by the DocumentIntelligenceLayoutSkill
                    # The ShaperSkill prepends the knowledge store container name so
                    # _generate_knowledge_store_image_url() can generate a direct SAS URL.
                    SimpleField(name="content_path", type="Edm.String", filterable=True),
                ],
                vector_search=self.vector_search,
                semantic_search=self.child_semantic_search
            )
            self.index_client.create_or_update_index(child_index)
            logger.info("Child index created/updated")

            # === STEP 4: CREATE SKILLSET ===
            # Skillset defines the AI processing pipeline
            skills = []
            
            # SKILL: DocumentIntelligenceLayoutSkill — page-accurate chunking with pageNumber + boundingPolygons.
            # outputFormat=TEXT is required: the Azure API only supports extractionOptions=locationMetadata
            #   (pageNumber + boundingPolygons for source highlighting) with TEXT output. MARKDOWN output
            #   does NOT support locationMetadata — the two are mutually exclusive in the API.
            # Trade-off: TEXT mode loses heading/table structure (headings merge into adjacent paragraphs).
            #
            # extractionOptions=["images", "locationMetadata"] enables:
            #   - text_sections with locationMetadata (pageNumber + boundingPolygons) for text chunks
            #   - normalized_images with locationMetadata (pageNumber + boundingPolygons) AND imagePath
            di_extraction_options = [DocumentIntelligenceLayoutSkillExtractionOptions.LOCATION_METADATA]
            di_outputs = [OutputFieldMappingEntry(name="text_sections", target_name="text_sections")]
            
            if self.config.enable_vision_indexing:
                di_extraction_options.append(DocumentIntelligenceLayoutSkillExtractionOptions.IMAGES)
                di_outputs.append(OutputFieldMappingEntry(name="normalized_images", target_name="normalized_images"))
            
            skills.append(
                DocumentIntelligenceLayoutSkill(
                    name="documentIntelligenceLayoutSkill",
                    description="Extract text with page-accurate chunking, page numbers, bounding polygons, and images",
                    context="/document",
                    output_format=DocumentIntelligenceLayoutSkillOutputFormat.TEXT,
                    output_mode=DocumentIntelligenceLayoutSkillOutputMode.ONE_TO_MANY,
                    markdown_header_depth=None,  # Must be None for TEXT mode — SDK default "h6" causes API error
                    extraction_options=di_extraction_options,
                    chunking_properties=DocumentIntelligenceLayoutSkillChunkingProperties(
                        unit="characters",
                        maximum_length=self.config.chunk_size,
                        overlap_length=self.config.chunk_overlap
                    ),
                    inputs=[InputFieldMappingEntry(name="file_data", source="/document/file_data")],
                    outputs=di_outputs
                )
            )

            skills.extend([
                # SKILL: Embed title
                AzureOpenAIEmbeddingSkill(
                    resource_url=self.config.openai_endpoint,
                    name="titleEmbeddingSkill",
                    description="Vectorize title",
                    context="/document",
                    inputs=[InputFieldMappingEntry(name="text", source="/document/title")],
                    outputs=[OutputFieldMappingEntry(name="embedding", target_name="vtitle")],
                    model_name=self.config.openai_embedding_model,
                    deployment_name=self.config.openai_embedding_deployment
                ),

                # SKILL: Embed chunks
                AzureOpenAIEmbeddingSkill(
                    resource_url=self.config.openai_endpoint,
                    name="pagesEmbeddingSkill",
                    description="Vectorize chunks",
                    context="/document/text_sections/*",
                    inputs=[InputFieldMappingEntry(name="text", source="/document/text_sections/*/content")],
                    outputs=[OutputFieldMappingEntry(name="embedding", target_name="vpages")],
                    model_name=self.config.openai_embedding_model,
                    deployment_name=self.config.openai_embedding_deployment
                )
            ])
            
            # Add vision skills: caption generation, embeddings, shaping
            # NOTE: Image extraction is now handled by DocumentIntelligenceLayoutSkill above
            if self.config.enable_vision_indexing:
                skills.extend([
                    # SKILL: Image analysis v3.2 - Generate captions
                    ImageAnalysisSkill(
                        name="imageAnalysisSkill",
                        description="Analyze images and generate captions",
                        context="/document/normalized_images/*",
                        visual_features=["Description"],
                        inputs=[InputFieldMappingEntry(name="image", source="/document/normalized_images/*")],
                        outputs=[
                            OutputFieldMappingEntry(name="description", target_name="image_description")
                        ]
                    ),
                    
                    # SKILL: Embed image captions
                    AzureOpenAIEmbeddingSkill(
                        resource_url=self.config.openai_endpoint,
                        name="imageCaptionEmbeddingSkill",
                        description="Vectorize image captions",
                        context="/document/normalized_images/*/image_description/captions/*",
                        inputs=[InputFieldMappingEntry(name="text", source="/document/normalized_images/*/image_description/captions/*/text")],
                        outputs=[OutputFieldMappingEntry(name="embedding", target_name="caption_vector")],
                        model_name=self.config.openai_embedding_model,
                        deployment_name=self.config.openai_embedding_deployment
                    ),

                    # SKILL: ShaperSkill — build content_path and capture locationMetadata
                    # for knowledge store image lookup and bounding polygon storage.
                    # DocumentIntelligenceLayoutSkill outputs locationMetadata on each
                    # normalized_image (with pageNumber, boundingPolygons).
                    ShaperSkill(
                        name="shaperSkill",
                        description="Reshape normalized image data with content_path and locationMetadata",
                        context="/document/normalized_images/*",
                        inputs=[
                            # Use relative $(imagePath) — $() does not support wildcards.
                            # Context is already /document/normalized_images/*, so imagePath
                            # resolves to the current image's imagePath property.
                            InputFieldMappingEntry(
                                name="imagePath",
                                source=f"='{self.config.image_projection_container}/'+$(/document/normalized_images/*/imagePath)"
                            ),
                            InputFieldMappingEntry(
                                name="locationMetadata",
                                source_context="/document/normalized_images/*",
                                inputs=[
                                    InputFieldMappingEntry(
                                        name="pageNumber",
                                        source="/document/normalized_images/*/locationMetadata/pageNumber"
                                    ),
                                    InputFieldMappingEntry(
                                        name="boundingPolygons",
                                        source="/document/normalized_images/*/locationMetadata/boundingPolygons"
                                    )
                                ]
                            )
                        ],
                        outputs=[
                            OutputFieldMappingEntry(name="output", target_name="shaped_image")
                        ]
                    )
                ])

            # Skillset with index projection
            # Index projection defines how chunks are written to child index
            projection_selectors = [
                SearchIndexerIndexProjectionSelector(
                    target_index_name=f"{self.config.index_name}-pages",
                    parent_key_field_name="text_parent_key",
                    source_context="/document/text_sections/*",
                    mappings=[
                        InputFieldMappingEntry(name="parent_id", source="/document/metadata_storage_name"),
                        InputFieldMappingEntry(name="metadata_storage_name", source="/document/metadata_storage_name"),
                        InputFieldMappingEntry(name="chunk", source="/document/text_sections/*/content"),
                        InputFieldMappingEntry(name="vector", source="/document/text_sections/*/vpages"),
                        # 1-based page/slide/sheet number from DocumentIntelligenceLayoutSkill
                        InputFieldMappingEntry(name="source_page_number", source="/document/text_sections/*/locationMetadata/pageNumber"),
                        # Bounding polygons: x,y coords (inches from top-left) per text region.
                        InputFieldMappingEntry(name="bounding_polygons", source="/document/text_sections/*/locationMetadata/boundingPolygons"),
                        InputFieldMappingEntry(name="assistant_id", source="/document/assistant_id"),
                        InputFieldMappingEntry(name="owner_id", source="/document/owner_id"),
                    ]
                )
            ]
            
            # Add image caption projection selector if vision is enabled
            if self.config.enable_vision_indexing:
                projection_selectors.append(
                    SearchIndexerIndexProjectionSelector(
                        target_index_name=f"{self.config.index_name}-pages",
                        parent_key_field_name="image_parent_key",
                        source_context="/document/normalized_images/*/image_description/captions/*",
                        mappings=[
                            InputFieldMappingEntry(name="parent_id", source="/document/metadata_storage_name"),
                            InputFieldMappingEntry(name="metadata_storage_name", source="/document/metadata_storage_name"),
                            InputFieldMappingEntry(name="image_caption", source="/document/normalized_images/*/image_description/captions/*/text"),
                            InputFieldMappingEntry(name="caption_vector", source="/document/normalized_images/*/image_description/captions/*/caption_vector"),
                            InputFieldMappingEntry(name="caption_confidence", source="/document/normalized_images/*/image_description/captions/*/confidence"),
                            InputFieldMappingEntry(name="source_page_number", source="/document/normalized_images/*/locationMetadata/pageNumber"),
                            InputFieldMappingEntry(name="bounding_polygons", source="/document/normalized_images/*/locationMetadata/boundingPolygons"),
                            InputFieldMappingEntry(name="image_width", source="/document/normalized_images/*/width"),
                            InputFieldMappingEntry(name="image_height", source="/document/normalized_images/*/height"),
                            # content_path: "<container>/<imagePath>" built by the ShaperSkill.
                            # Used at query time to generate a direct SAS URL for the extracted image.
                            InputFieldMappingEntry(name="content_path", source="/document/normalized_images/*/shaped_image/imagePath"),
                            InputFieldMappingEntry(name="assistant_id", source="/document/assistant_id"),
                            InputFieldMappingEntry(name="owner_id", source="/document/owner_id"),
                        ]
                    )
                )
            
            skill_set = SearchIndexerSkillset(
                name=self.config.index_name,
                description="Shared Simple Assistant file processing",
                skills=skills,
                # Index projection: maps both text chunks and image captions to child index
                index_projection=SearchIndexerIndexProjection(
                    selectors=projection_selectors
                )
            )
            
            # === KNOWLEDGE STORE: Persist extracted images as files ===
            # When vision is enabled, normalized images are projected as files to a
            # separate blob container. DocumentIntelligenceLayoutSkill (with
            # extractionOptions=["images"]) populates imagePath on each
            # normalized_image so it can be referenced via content_path in the index.
            if self.config.enable_vision_indexing:
                skill_set.knowledge_store = SearchIndexerKnowledgeStore(
                    storage_connection_string=self.config.blob_connection_string,
                    projections=[
                        SearchIndexerKnowledgeStoreProjection(
                            files=[
                                SearchIndexerKnowledgeStoreFileProjectionSelector(
                                    storage_container=self.config.image_projection_container,
                                    source="/document/normalized_images/*"
                                )
                            ]
                        )
                    ]
                )

            if self.config.foundry_endpoint:
                skill_set.cognitive_services_account = AIServicesAccountIdentity(
                    subdomain_url=self.config.foundry_endpoint
                )
            
            self.indexer_client.create_or_update_skillset(skill_set)
            logger.info("Skillset created/updated")

            # === STEP 5: CREATE DI INDEXER ===
            # DI indexer handles Document Intelligence-supported file types:
            # .pdf, .docx, .xlsx, .pptx, .html, .htm
            
            # File extensions for Document Intelligence indexer
            di_extensions = ",".join(sorted(self.DI_SUPPORTED_EXTENSIONS))
            
            # configuration dict = indexer-specific settings only
            indexer_config = {
                # Required for DocumentIntelligenceLayoutSkill: grants the skill access to raw file bytes
                "allowSkillsetToReadFileData": True,
                # Allow DI skill to fail silently on edge cases
                "failOnUnprocessableDocument": False,
                # Only process DI-supported file types
                "indexedFileNameExtensions": di_extensions
            }
            
            if self.config.max_degree_of_parallelism > 1:
                indexer_config["maxDegreeOfParallelism"] = self.config.max_degree_of_parallelism
            
            indexer_parameters = IndexingParameters(
                batch_size=self.config.di_batch_size,
                max_failed_items=-1,
                max_failed_items_per_batch=-1,
                configuration=indexer_config
            )

            # text_sections are objects — chunks flow to the child index via projection only.
            # Parent index only receives the title vector.
            output_field_mappings = [
                FieldMapping(source_field_name="/document/vtitle", target_field_name="titleVector")
            ]

            indexer = SearchIndexer(
                name=self.config.index_name,
                data_source_name=self.config.index_name,  # Read from our data source
                target_index_name=self.config.index_name,  # Write to parent index
                skillset_name=self.config.index_name,  # Apply our skillset
                
                # Field mappings: blob metadata → index fields
                # These mappings happen BEFORE skillset processing
                field_mappings=[
                    # Map full blob URI to index key (base64 encoded for safety)    
                    FieldMapping(
                        source_field_name="metadata_storage_path",
                        target_field_name="id",
                        mapping_function=FieldMappingFunction(name="base64Encode")
                    ),
                    # Map filename to various fields
                    FieldMapping(source_field_name="metadata_storage_name", 
                               target_field_name="metadata_storage_name"),
                    FieldMapping(source_field_name="metadata_storage_name", 
                               target_field_name="title"),
                    # Map content
                    FieldMapping(source_field_name="content", target_field_name="content"),
                    
                    # === MAP BLOB METADATA TO INDEX FIELDS ===
                    # This is how isolation works:
                    # 1. Blob uploaded with metadata: {assistant_id: "X", owner_id: "Y"}
                    # 2. Azure exposes custom metadata to indexer WITHOUT prefix (only system metadata is prefixed)
                    # 3. Indexer reads assistant_id and maps to assistant_id field in index
                    # 4. Searches filter by: assistant_id eq 'X' AND owner_id eq 'Y'
                    # NOTE: Only SYSTEM metadata (metadata_storage_name, etc.) gets "metadata_" prefix
                    FieldMapping(source_field_name="assistant_id", 
                               target_field_name="assistant_id"),
                    FieldMapping(source_field_name="owner_id", 
                               target_field_name="owner_id"),
                    FieldMapping(source_field_name="isDeleted", 
                               target_field_name="isDeleted"),
                ],
                
                output_field_mappings=output_field_mappings,
            )
            
            indexer.parameters = indexer_parameters
            
            self.indexer_client.create_or_update_indexer(indexer)
            logger.info("DI indexer created/updated")

            # === STEP 6: CREATE STANDARD SKILLSET ===
            # Standard skillset uses SplitSkill for file types DI doesn't support:
            # .txt, .md, .doc, .xls, .ppt, .csv, .json, .xml
            std_skillset_name = self.std_indexer_name
            
            std_skills = [
                # SKILL: SplitSkill — text chunking for non-DI file types
                SplitSkill(
                    name="splitSkill",
                    description="Split text into chunks for non-DI file types",
                    context="/document",
                    inputs=[InputFieldMappingEntry(name="text", source="/document/content")],
                    outputs=[OutputFieldMappingEntry(name="textItems", target_name="pages")],
                    text_split_mode="pages",
                    maximum_page_length=self.config.chunk_size,
                    page_overlap_length=self.config.chunk_overlap
                ),
                
                # SKILL: Embed title (same as DI pipeline)
                AzureOpenAIEmbeddingSkill(
                    resource_url=self.config.openai_endpoint,
                    name="titleEmbeddingSkill",
                    description="Vectorize title",
                    context="/document",
                    inputs=[InputFieldMappingEntry(name="text", source="/document/title")],
                    outputs=[OutputFieldMappingEntry(name="embedding", target_name="vtitle")],
                    model_name=self.config.openai_embedding_model,
                    deployment_name=self.config.openai_embedding_deployment
                ),
                
                # SKILL: Embed chunks (context path differs — SplitSkill outputs /document/pages/*)
                AzureOpenAIEmbeddingSkill(
                    resource_url=self.config.openai_endpoint,
                    name="pagesEmbeddingSkill",
                    description="Vectorize chunks",
                    context="/document/pages/*",
                    inputs=[InputFieldMappingEntry(name="text", source="/document/pages/*")],
                    outputs=[OutputFieldMappingEntry(name="embedding", target_name="vpages")],
                    model_name=self.config.openai_embedding_model,
                    deployment_name=self.config.openai_embedding_deployment
                )
            ]
            
            # Standard projection: text chunks only (no vision pipeline)
            std_projection_selectors = [
                SearchIndexerIndexProjectionSelector(
                    target_index_name=f"{self.config.index_name}-pages",
                    parent_key_field_name="text_parent_key",
                    source_context="/document/pages/*",
                    mappings=[
                        InputFieldMappingEntry(name="parent_id", source="/document/metadata_storage_name"),
                        InputFieldMappingEntry(name="metadata_storage_name", source="/document/metadata_storage_name"),
                        InputFieldMappingEntry(name="chunk", source="/document/pages/*"),
                        InputFieldMappingEntry(name="vector", source="/document/pages/*/vpages"),
                        InputFieldMappingEntry(name="assistant_id", source="/document/assistant_id"),
                        InputFieldMappingEntry(name="owner_id", source="/document/owner_id"),
                    ]
                )
            ]
            
            std_skill_set = SearchIndexerSkillset(
                name=std_skillset_name,
                description="Standard text processing for non-DI file types",
                skills=std_skills,
                index_projection=SearchIndexerIndexProjection(
                    selectors=std_projection_selectors
                )
            )
            
            self.indexer_client.create_or_update_skillset(std_skill_set)
            logger.info("Standard skillset created/updated")

            # === STEP 7: CREATE STANDARD INDEXER ===
            # Processes file types that Document Intelligence doesn't support.
            # Uses SplitSkill for chunking — no page numbers or bounding polygons.
            std_extensions = ",".join(sorted(self.STANDARD_EXTENSIONS))  # e.g. ".csv,.doc,.json,.md,.ppt,.txt,.xls,.xml"
            
            # configuration dict = indexer-specific settings only
            std_indexer_config = {
                "failOnUnprocessableDocument": False,
                # Only process non-DI file types
                "indexedFileNameExtensions": std_extensions
            }
            
            if self.config.max_degree_of_parallelism > 1:
                std_indexer_config["maxDegreeOfParallelism"] = self.config.max_degree_of_parallelism
            
            # batch_size, max_failed_items are TOP-LEVEL on IndexingParameters
            std_indexer_parameters = IndexingParameters(
                batch_size=self.config.indexer_batch_size,
                max_failed_items=-1,
                max_failed_items_per_batch=-1,
                configuration=std_indexer_config
            )
            
            std_indexer = SearchIndexer(
                name=std_skillset_name,
                data_source_name=self.config.index_name,  # SHARED data source
                target_index_name=self.config.index_name,  # SHARED parent index
                skillset_name=std_skillset_name,
                field_mappings=[
                    FieldMapping(
                        source_field_name="metadata_storage_path",
                        target_field_name="id",
                        mapping_function=FieldMappingFunction(name="base64Encode")
                    ),
                    FieldMapping(source_field_name="metadata_storage_name",
                               target_field_name="metadata_storage_name"),
                    FieldMapping(source_field_name="metadata_storage_name",
                               target_field_name="title"),
                    FieldMapping(source_field_name="content", target_field_name="content"),
                    FieldMapping(source_field_name="assistant_id",
                               target_field_name="assistant_id"),
                    FieldMapping(source_field_name="owner_id",
                               target_field_name="owner_id"),
                    FieldMapping(source_field_name="isDeleted",
                               target_field_name="isDeleted"),
                ],
                output_field_mappings=[
                    FieldMapping(source_field_name="/document/vtitle", target_field_name="titleVector")
                ],
            )
            
            std_indexer.parameters = std_indexer_parameters
            
            self.indexer_client.create_or_update_indexer(std_indexer)
            logger.info("Standard indexer created/updated")

            logger.info("Shared infrastructure (DI + standard) ready for ALL assistants!")

        except Exception as e:
            logger.error(f"Failed to create shared infrastructure: {str(e)}")
            raise

    # === VALIDATION METHODS ===
    
    def _validate_assistant_id(self, assistant_id: str):
        """
        Validate assistant ID format.
        
        Args:
            assistant_id: Assistant ID to validate
        
        Raises:
            ValidationError: If validation fails with specific reason
        """
        if not assistant_id or not isinstance(assistant_id, str):
            raise ValidationError("assistant_id must be a non-empty string")
        
        if len(assistant_id) > 100:
            raise ValidationError("assistant_id must be less than 100 characters")
        
        # Check for only allowed characters
        # Remove allowed chars, if anything remains it's invalid
        if not assistant_id.replace("-", "").replace("_", "").isalnum():
            raise ValidationError(
                "assistant_id must contain only alphanumeric characters, hyphens, and underscores"
            )
    
    def _validate_owner_id(self, owner_id: str):
        """
        Validate owner ID format.
        
        Args:
            owner_id: Owner ID to validate
        
        Raises:
            ValidationError: If validation fails with specific reason
        """
        if not owner_id or not isinstance(owner_id, str):
            raise ValidationError("owner_id must be a non-empty string")
        
        if len(owner_id) > 100:
            raise ValidationError("owner_id must be less than 100 characters")
        
        if not owner_id.replace("-", "").replace("_", "").isalnum():
            raise ValidationError(
                "owner_id must contain only alphanumeric characters, hyphens, and underscores"
            )
    
    def _validate_filename(self, filename: str, skip_extension_check: bool = False):
        """
        Validate filename.
        
        Args:
            filename: Filename to validate
            skip_extension_check: If True, skip the file extension whitelist check
        
        Raises:
            ValidationError: If validation fails with specific reason
        """
        if not filename or not isinstance(filename, str):
            raise ValidationError("filename must be a non-empty string")
        
        # Filesystem limit is often 255 bytes, use 255 chars to be safe
        if len(filename) > 255:
            raise ValidationError("filename must be less than 255 characters")
        
        # Check for path traversal patterns (parent directory traversal and null bytes)
        if any(pattern in filename for pattern in ['../', '..\\', '\0']):
            raise ValidationError("filename contains invalid characters")
        
        # Extract and validate file extension
        if not skip_extension_check:
            ext = os.path.splitext(filename)[1].lower()
            if ext and ext not in self.ALLOWED_EXTENSIONS:
                raise ValidationError(
                    f"File extension '{ext}' not allowed. "
                    f"Allowed extensions: {', '.join(sorted(self.ALLOWED_EXTENSIONS))}"
                )

    def _validate_file_size(self, file_size: int):
        """
        Validate file size is within configured limits.
        
        Args:
            file_size: File size in bytes
        
        Raises:
            ValidationError: If file exceeds maximum size
        """
        max_size = self.config.blob_upload_max_size_mb * 1024 * 1024
        if file_size > max_size:
            raise ValidationError(
                f"File size {file_size / 1024 / 1024:.2f}MB exceeds "
                f"maximum {self.config.blob_upload_max_size_mb}MB"
            )

    # === FILE OPERATIONS ===

    # Extensions to auto-convert to PDF before uploading.
    _LIBREOFFICE_CONVERT_EXTENSIONS = {".docx", ".pptx"}

    async def _convert_to_pdf(self, file_bytes: bytes, filename: str) -> tuple[bytes, str]:
        """
        Convert a DOCX or PPTX file to PDF using LibreOffice headless.

        LibreOffice is installed in the Docker image via::

            apt-get install -y libreoffice-writer libreoffice-impress

        The ``HOME=tmpdir`` env var (set in the Dockerfile) gives the non-root
        appuser a writable location for LibreOffice\'s user-profile directory.

        Args:
            file_bytes: Raw bytes of the source file.
            filename:   Original filename (e.g. ``report.docx``).

        Returns:
            Tuple of ``(pdf_bytes, pdf_filename)`` — the converted content and
            the new filename with a ``.pdf`` extension.

        Raises:
            RuntimeError: If LibreOffice exits with a non-zero return code or
                          does not produce the expected output file.
            asyncio.TimeoutError: If conversion exceeds 120 seconds.
        """
        def _run_conversion() -> tuple[bytes, str]:
            with tempfile.TemporaryDirectory() as tmpdir:
                input_path = os.path.join(tmpdir, filename)
                with open(input_path, "wb") as f:
                    f.write(file_bytes)

                try:
                    proc = subprocess.run(
                        [
                            "libreoffice",
                            "--headless",
                            # Suppress crash-recovery dialog (safe in headless mode)
                            "--norestore",
                            # Convert to PDF using auto-detected filter
                            "--convert-to", "pdf",
                            "--outdir", tmpdir,
                            input_path,
                        ],
                        capture_output=True,
                        text=True,
                        timeout=120,
                        # Use tmpdir as HOME so each LO instance gets its own
                        # user-profile - isolates concurrent calls.
                        env={**os.environ, "HOME": tmpdir},
                    )
                except subprocess.TimeoutExpired:
                    raise asyncio.TimeoutError(
                        f"LibreOffice timed out converting {filename}"
                    )

                if proc.returncode != 0:
                    raise RuntimeError(
                        f"LibreOffice exited {proc.returncode}: {proc.stderr.strip()}"
                    )

                stem = os.path.splitext(filename)[0]
                pdf_filename = stem + ".pdf"
                pdf_path = os.path.join(tmpdir, pdf_filename)

                if not os.path.exists(pdf_path):
                    raise RuntimeError(
                        f"LibreOffice did not produce '{pdf_filename}'. "
                        f"stdout={proc.stdout.strip()}"
                    )

                with open(pdf_path, "rb") as f:
                    return f.read(), pdf_filename

        # Run blocking subprocess + file I/O off the async event loop
        return await asyncio.wait_for(
            asyncio.to_thread(_run_conversion),
            timeout=130,
        )

    def _pdf_has_qualifying_images(
        self,
        pdf_bytes: bytes,
    ) -> bool:
        """
        Return True if the PDF contains at least one raster image whose
        stored dimensions meet the configured minimum thresholds
        (``config.min_image_width_px`` × ``config.min_image_height_px``).

        Used after PDF conversion to decide whether the converted PDF is 
        worth uploading for DI. If no qualifying images are found we discard 
        the PDF and fall back to the original file.

        Args:
            pdf_bytes: Raw bytes of the converted PDF.

        Returns:
            True if ≥1 image meets the size threshold, False otherwise.
        """
        min_w = self.config.min_image_width_px
        min_h = self.config.min_image_height_px
        try:
            doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
            try:
                seen: set[int] = set()
                for page in doc:
                    for img_info in page.get_images(full=True):
                        xref = img_info[0]
                        if xref in seen:
                            continue
                        seen.add(xref)
                        if img_info[2] >= min_w and img_info[3] >= min_h:
                            return True
            finally:
                doc.close()
        except Exception as e:
            logger.warning(
                f"_pdf_has_qualifying_images inspection failed: {e}. "
                "Assuming images present — keeping converted PDF."
            )
            return True
        return False

    async def _push_index_worker(self, worker_id: int) -> None:
        """
        Background worker that polls the Azure Queue for push-index jobs.
        """
        logger.info(f"Push-index worker {worker_id} started")
        while True:
            try:
                # Poll Azure Queue (blocking call in thread to not block event loop)
                messages = await asyncio.to_thread(
                    self._push_index_queue_client.receive_messages,
                    messages_per_page=1,
                    visibility_timeout=self.config.push_index_visibility_timeout,
                )
                msg_list = list(messages)

                if not msg_list:
                    await asyncio.sleep(self.config.push_index_poll_interval)
                    continue

                msg = msg_list[0]
                job = json.loads(msg.content)

                blob_path = job["blob_path"]
                owner_id = job["owner_id"]
                assistant_id = job["assistant_id"]
                fname = blob_path.split("/")[-1]

                logger.info(f"Worker {worker_id} dequeued push-index job for {fname}")

                async with self._push_index_semaphore:
                    try:
                        # Idempotency guard: skip if already indexed
                        if await self._is_push_index_done(blob_path, owner_id, assistant_id):
                            logger.info(f"Worker {worker_id} skipping {fname} — already indexed")
                            await asyncio.to_thread(
                                self._push_index_queue_client.delete_message, msg
                            )
                            continue

                        claimed = await asyncio.to_thread(
                            self._mark_push_index_active, blob_path
                        )
                        if not claimed:
                            logger.info(
                                f"Worker {worker_id} skipping {fname} — "
                                f"another worker claimed it first"
                            )
                            await asyncio.to_thread(
                                self._push_index_queue_client.delete_message, msg
                            )
                            continue

                        # Download PDF bytes from blob
                        blob_client = self.container_client.get_blob_client(blob_path)
                        pdf_bytes = await asyncio.to_thread(
                            lambda: blob_client.download_blob().readall()
                        )

                        await self._push_index_pdf(
                            pdf_bytes=pdf_bytes,
                            blob_path=blob_path,
                            owner_id=owner_id,
                            assistant_id=assistant_id,
                        )

                        # Success: delete message from queue
                        await asyncio.to_thread(
                            self._push_index_queue_client.delete_message, msg
                        )

                        # Stamp blob with push_index_done=true (clears push_index_active)
                        await asyncio.to_thread(self._mark_push_index_done, blob_path)

                        logger.info(
                            f"Worker {worker_id} completed push-index for: {fname}"
                        )
                    except ResourceNotFoundError:
                        # Blob was deleted (cleanup/user action) — discard message permanently
                        logger.warning(
                            f"Worker {worker_id}: blob '{fname}' no longer exists. "
                            f"Deleting stale queue message."
                        )
                        await asyncio.to_thread(
                            self._push_index_queue_client.delete_message, msg
                        )
                    except Exception as pi_err:
                        # Don't delete message — it'll reappear after visibility timeout
                        # Clear active tag so orphan recovery can pick it up if needed
                        await asyncio.to_thread(
                            self._clear_push_index_active, blob_path
                        )
                        logger.error(
                            f"Worker {worker_id} push-index failed for '{fname}': {pi_err}. "
                            f"Message will retry after {self.config.push_index_visibility_timeout}s."
                        )

            except Exception as e:
                logger.error(f"Push-index worker {worker_id} encountered an error: {e}")
                await asyncio.sleep(self.config.push_index_poll_interval)

    def _mark_push_index_active(self, blob_path: str) -> bool:
        """Atomically claim a blob for processing using ETag-based conditional write.
        
        Returns True if this worker successfully claimed the blob.
        Returns False if another worker already claimed it (ConditionNotMet).
        Raises on unexpected errors.
        """
        from azure.core import MatchConditions
        blob_client = self.container_client.get_blob_client(blob_path)
        props = blob_client.get_blob_properties()
        etag = props.etag
        metadata = dict(props.metadata or {})
        metadata["push_index_active"] = str(int(time.time()))
        try:
            blob_client.set_blob_metadata(
                metadata,
                etag=etag,
                match_condition=MatchConditions.IfNotModified,
            )
            return True
        except HttpResponseError as e:
            if e.status_code == 412:  # 412 Precondition Failed = ConditionNotMet
                return False  # Another worker claimed it first
            raise

    def _clear_push_index_active(self, blob_path: str) -> None:
        """Remove push_index_active tag on failure so orphan recovery can retry."""
        try:
            blob_client = self.container_client.get_blob_client(blob_path)
            props = blob_client.get_blob_properties()
            metadata = dict(props.metadata or {})
            metadata.pop("push_index_active", None)
            blob_client.set_blob_metadata(metadata)
        except Exception as e:
            logger.warning(f"Failed to clear push_index_active on {blob_path}: {e}")

    def _mark_push_index_done(self, blob_path: str) -> None:
        """Set push_index_done=true on blob metadata to mark completion (clears active tag)."""
        try:
            blob_client = self.container_client.get_blob_client(blob_path)
            props = blob_client.get_blob_properties()
            metadata = dict(props.metadata or {})
            metadata["push_index_done"] = "true"
            metadata.pop("push_index_active", None)  # Clear active tag
            blob_client.set_blob_metadata(metadata)
        except Exception as e:
            logger.warning(f"Failed to set push_index_done on {blob_path}: {e}")

    async def _is_push_index_done(self, blob_path: str, owner_id: str, assistant_id: str) -> bool:
        """Check if this blob has already been successfully push-indexed or is actively being processed."""
        try:
            # First check blob metadata for the fast path
            blob_client = self.container_client.get_blob_client(blob_path)
            props = await asyncio.to_thread(blob_client.get_blob_properties)
            meta = props.metadata or {}
            if meta.get("push_index_done") == "true":
                return True

            # If another worker already claimed it (active within last hour), skip
            active_ts = meta.get("push_index_active")
            if active_ts:
                try:
                    if int(time.time()) - int(active_ts) < 3600:
                        return True  # Another worker is on it
                except (ValueError, TypeError):
                    pass

            # Check if parent document already exists in the index
            rel_path = blob_path.split("/", 2)[-1]  # strip owner_id prefix
            parent_key = self._compute_ks_folder_name(owner_id, assistant_id, rel_path)
            search_client = SearchClient(
                endpoint=self.config.search_endpoint,
                index_name=self.config.index_name,
                credential=self._async_search_credential,
            )
            try:
                doc = await search_client.get_document(key=parent_key)
                if doc is not None:
                    # Backfill the tag so future checks are fast
                    await asyncio.to_thread(self._mark_push_index_done, blob_path)
                    return True
            except ResourceNotFoundError:
                return False
            except Exception:
                return False
            finally:
                await search_client.close()
        except Exception:
            return False  # On error, assume not done and let processing continue
        return False

    async def _recover_orphaned_push_index_jobs(self) -> None:
        """
        Startup scan: find blobs with AzureSearch_Skip=true but no push_index_done,
        check if they already have a parent doc in the index, and re-enqueue if not.
        Runs once on boot to recover from crashes/restarts/scale events.
        Skips blobs with push_index_active tag less than 1 hour old (actively processing).
        """
        await asyncio.sleep(15)  # Wait 15s for workers to start and tag blobs as active
        logger.info("Starting orphaned push-index recovery scan...")
        recovered = 0
        backfilled = 0
        skipped_active = 0

        try:
            now = int(time.time())
            active_threshold = 3600  # Consider "active" if tagged within last hour

            # List all blobs with metadata
            blobs = self.container_client.list_blobs(include=["metadata"])
            candidates = []
            for blob in blobs:
                meta = blob.metadata or {}
                if (meta.get("AzureSearch_Skip") == "true"
                        and meta.get("push_index_candidate") == "true"
                        and not meta.get("push_index_done")):
                    # Skip blobs that are actively being processed
                    active_ts = meta.get("push_index_active")
                    if active_ts:
                        try:
                            if now - int(active_ts) < active_threshold:
                                skipped_active += 1
                                continue
                        except (ValueError, TypeError):
                            pass  # Invalid timestamp — treat as orphaned
                    candidates.append(blob)

            if not candidates:
                logger.info(f"No orphaned push-index blobs found (skipped {skipped_active} actively processing)")
                return

            logger.info(f"Found {len(candidates)} blobs with AzureSearch_Skip but no push_index_done")

            # Check search index for each candidate using direct key lookup
            search_client = SearchClient(
                endpoint=self.config.search_endpoint,
                index_name=self.config.index_name,
                credential=self._async_search_credential,
            )
            try:
                for blob in candidates:
                    blob_name = blob.name
                    meta = blob.metadata or {}
                    owner_id = meta.get("owner_id", "")
                    assistant_id = meta.get("assistant_id", "")

                    if not owner_id or not assistant_id:
                        continue

                    # Compute the parent key (same logic as _push_index_pdf)
                    rel_path = blob_name.split("/", 2)[-1]  # strip owner_id prefix
                    parent_key = self._compute_ks_folder_name(owner_id, assistant_id, rel_path)

                    # Direct lookup by document ID — no filter needed
                    found = False
                    try:
                        doc = await search_client.get_document(key=parent_key)
                        found = doc is not None
                    except ResourceNotFoundError:
                        found = False
                    except Exception:
                        found = False

                    if found:
                        # Already indexed — backfill the tag
                        await asyncio.to_thread(self._mark_push_index_done, blob_name)
                        backfilled += 1
                    else:
                        # Not indexed — re-enqueue
                        queue_msg = json.dumps({
                            "blob_path": blob_name,
                            "owner_id": owner_id,
                            "assistant_id": assistant_id,
                        })
                        await asyncio.to_thread(
                            self._push_index_queue_client.send_message, queue_msg
                        )
                        recovered += 1
            finally:
                await search_client.close()

            logger.info(
                f"Orphan recovery complete: {recovered} re-enqueued, "
                f"{backfilled} backfilled with push_index_done tag, "
                f"{skipped_active} skipped (actively processing)"
            )
        except Exception as e:
            logger.error(f"Orphaned push-index recovery failed: {e}")

    async def _caption_worker(self, worker_id: int) -> None:
        """Drains the caption queue. N workers = max N concurrent Vision API calls process-wide."""
        logger.info(f"Caption worker {worker_id} started")
        while True:
            try:
                job = await self._caption_queue.get()
                try:
                    caption = await asyncio.wait_for(
                        asyncio.to_thread(
                            caption_image, job["image_bytes"], self.config.vision_endpoint
                        ),
                        timeout=self.config.vision_caption_timeout,
                    )
                    if not job["future"].done():
                        job["future"].set_result(caption)
                except asyncio.TimeoutError:
                    logger.warning(
                        f"Caption worker {worker_id} timed out after "
                        f"{self.config.vision_caption_timeout}s — skipping image"
                    )
                    if not job["future"].done():
                        job["future"].set_result("")  # Treat as empty caption, don't block
                except Exception as e:
                    logger.warning(f"Caption worker {worker_id} failed: {e}")
                    if not job["future"].done():
                        job["future"].set_result("")
                finally:
                    self._caption_queue.task_done()
            except Exception as e:
                logger.error(f"Caption worker {worker_id} error: {e}")
                await asyncio.sleep(1)

    async def _push_index_pdf(
        self,
        pdf_bytes: bytes,
        blob_path: str,
        owner_id: str,
        assistant_id: str,
    ) -> None:
        """
        Extract text from a PDF with PyMuPDF, chunk it, embed, and push
        documents directly into the parent + child search indexes.

        The parent and child documents use the **same key scheme** as the
        indexer (``base64Encode(metadata_storage_path)``), so ``delete_file``
        and ``_delete_documents_from_index`` work unchanged.

        Args:
            pdf_bytes:      Raw PDF file content.
            blob_path:      Full blob path, e.g. ``owner/assistant/upload/report.pdf``.
                            Must contain at least two ``/`` separators so the
                            owner and assistant prefixes can be stripped.
            owner_id:       Owner ID for isolation metadata.
            assistant_id:   Assistant ID for isolation metadata.
        """
        filename = blob_path.split("/")[-1]

        # ── 1. Streaming processing ──────────────────────────────────────────
        chunk_size = self.config.chunk_size
        chunk_overlap = self.config.chunk_overlap
        _EMBED_BATCH = 250
        _SEARCH_BATCH = 1000
        _PAGE_BATCH_SIZE = 50

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            strip_whitespace=True,
        )

        full_content_parts = []
        total_chunks_pushed = 0

        # Compute parent key once
        rel_path = blob_path.split("/", 2)[-1]
        parent_key = self._compute_ks_folder_name(owner_id, assistant_id, rel_path)

        # Clients
        parent_client = SearchClient(
            endpoint=self.config.search_endpoint,
            index_name=self.config.index_name,
            credential=self._async_search_credential,
        )
        child_client = SearchClient(
            endpoint=self.config.search_endpoint,
            index_name=f"{self.config.index_name}-pages",
            credential=self._async_search_credential,
        )

        try:
            doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
            num_pages = len(doc)
            doc.close()

            # Helper for embedding (uses class openai client)
            async def _embed_batch(batch: list) -> list:
                @retry_on_transient_error(max_attempts=5, delay=2.0)
                async def _do_embed():
                    async with self._openai_embedding_semaphore:
                        resp = await self.async_embedding_client.embeddings.create(
                            input=batch,
                            model=self.config.openai_embedding_deployment,
                        )
                        return [d.embedding for d in resp.data]

                return await _do_embed()

            # ── Kick off image extraction + captioning in parallel with text embedding ──
            # Image extraction is CPU-bound (~30s for large PDFs).
            caption_futures: list = []
            _image_extraction_task = None
            if self.config.enable_vision_indexing and self.config.vision_endpoint:
                async def _extract_and_queue_captions():
                    """Extract images from PDF and queue caption jobs immediately."""
                    nonlocal caption_futures
                    regions = await asyncio.to_thread(
                        extract_images_from_pdf, pdf_bytes,
                        vision_endpoint="", enable_vision=False,
                        max_images=self.config.max_images_per_doc,
                    )
                    if regions:
                        loop = asyncio.get_event_loop()
                        for region in regions:
                            fut = loop.create_future()
                            await self._caption_queue.put({"image_bytes": region.image_bytes, "future": fut})
                            caption_futures.append(fut)
                        logger.info(f"Queued {len(regions)} caption jobs for {filename}")
                    return regions

                _image_extraction_task = asyncio.create_task(_extract_and_queue_captions())

            # Title embedding (needed for parent doc)
            title_vector = (await _embed_batch([filename]))[0]

            for batch_start in range(0, num_pages, _PAGE_BATCH_SIZE):
                batch_end = min(batch_start + _PAGE_BATCH_SIZE, num_pages)
                logger.info(f"Processing page batch {batch_start + 1} to {batch_end} for {filename}")

                def _extract_batch_text(start: int, end: int) -> list[tuple[int, str]]:
                    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as d:
                        extracted = []
                        for i in range(start, end):
                            t = str(d[i].get_text("text"))
                            if t and t.strip():
                                extracted.append((i + 1, t))
                        return extracted

                pages_batch = await asyncio.to_thread(_extract_batch_text, batch_start, batch_end)
                if not pages_batch:
                    continue

                # Accumulate full content
                full_content_parts.extend([p[1] for p in pages_batch])

                # Create chunks for this batch
                batch_chunks = []
                for page_num, page_text in pages_batch:
                    for chunk_text in splitter.split_text(page_text):
                        batch_chunks.append({"text": chunk_text, "page": page_num})

                if batch_chunks:
                    # Embed chunks
                    chunk_texts = [c["text"] for c in batch_chunks]
                    chunk_vectors = []
                    for i in range(0, len(chunk_texts), _EMBED_BATCH):
                        v_batch = await _embed_batch(chunk_texts[i:i + _EMBED_BATCH])
                        chunk_vectors.extend(v_batch)

                    # Push chunks
                    batch_child_docs = []
                    for i, (chunk, vector) in enumerate(zip(batch_chunks, chunk_vectors)):
                        batch_child_docs.append({
                            "id": f"{parent_key}-chunk-{total_chunks_pushed + i}",
                            "text_parent_key": parent_key,
                            "parent_id": filename,
                            "metadata_storage_name": filename,
                            "chunk": chunk["text"],
                            "vector": vector,
                            "source_page_number": chunk["page"],
                            "assistant_id": assistant_id,
                            "owner_id": owner_id,
                        })

                    for i in range(0, len(batch_child_docs), _SEARCH_BATCH):
                        s_batch = batch_child_docs[i:i + _SEARCH_BATCH]

                        @retry_on_transient_error(max_attempts=5, delay=2.0)
                        async def _upload_child_batch():
                            await child_client.upload_documents(documents=s_batch)

                        await _upload_child_batch()

                    total_chunks_pushed += len(batch_child_docs)

            # ── 2. Wait for image captioning (started in parallel above) ────
            all_image_regions = []
            if _image_extraction_task is not None:
                all_image_regions = await _image_extraction_task

            if all_image_regions and caption_futures:
                # Wait for all captions with periodic progress logging
                done_count = 0
                total = len(caption_futures)
                last_log_count = 0
                while done_count < total:
                    await asyncio.sleep(2)
                    done_count = sum(1 for f in caption_futures if f.done())
                    if done_count - last_log_count >= 50 or done_count == total:
                        logger.info(f"Captions progress for {filename}: {done_count}/{total} ({done_count*100//total}%)")
                        last_log_count = done_count

                captions = [f.result() for f in caption_futures]

                for region, cap in zip(all_image_regions, captions):
                    region.vision_caption = cap
                    region.combined_caption = build_combined_caption(cap, region.nearby_text)

                cap_texts = [r.combined_caption for r in all_image_regions]
                logger.info(f"Embedding {len(cap_texts)} image captions for {filename}")
                cap_vectors = []
                _CAPTION_EMBED_BATCH = 25
                for i in range(0, len(cap_texts), _CAPTION_EMBED_BATCH):
                    cap_vectors.extend(await _embed_batch(cap_texts[i:i + _CAPTION_EMBED_BATCH]))
                logger.info(f"Uploading {len(all_image_regions)} image blobs for {filename}")

                image_container_client = self.blob_service_client.get_container_client(
                    self.config.image_projection_container
                )
                try:
                    image_container_client.create_container()
                except Exception:
                    pass

                # Concurrently upload all image blobs (semaphore caps parallelism)
                _blob_upload_semaphore = asyncio.Semaphore(self.config.max_concurrent_uploads)

                async def _upload_one_image(data: bytes, blob_name: str, ct: str) -> None:
                    async with _blob_upload_semaphore:
                        bc = image_container_client.get_blob_client(blob_name)

                        @retry_on_transient_error(max_attempts=5, delay=2.0)
                        def _do_upload():
                            bc.upload_blob(data, overwrite=True, content_settings=ContentSettings(content_type=ct))

                        await asyncio.to_thread(_do_upload)

                upload_tasks = []
                image_meta = []  # (img_idx, image_blob_name, content_path, region, cap_vec)
                for img_idx, (region, cap_vec) in enumerate(zip(all_image_regions, cap_vectors)):
                    image_blob_name = f"{parent_key}/normalized_images_{img_idx}.{region.image_ext}"
                    content_path = f"{self.config.image_projection_container}/{image_blob_name}"
                    ct = "image/jpeg" if region.image_ext == "jpg" else "image/png"
                    upload_tasks.append(_upload_one_image(region.image_bytes, image_blob_name, ct))
                    image_meta.append((img_idx, image_blob_name, content_path, region, cap_vec))

                await asyncio.gather(*upload_tasks)

                image_docs = []
                for img_idx, image_blob_name, content_path, region, cap_vec in image_meta:
                    image_docs.append({
                        "id": f"{parent_key}-image-{img_idx}",
                        "image_parent_key": parent_key,
                        "parent_id": filename,
                        "metadata_storage_name": filename,
                        "image_caption": region.combined_caption,
                        "caption_vector": cap_vec,
                        "caption_confidence": "1.0",
                        "source_page_number": region.page_num,
                        "bounding_polygons": json.dumps(region.bounding_polygons),
                        "image_width": region.pixel_width,
                        "image_height": region.pixel_height,
                        "content_path": content_path,
                        "assistant_id": assistant_id,
                        "owner_id": owner_id,
                    })

                for i in range(0, len(image_docs), _SEARCH_BATCH):
                    s_batch = image_docs[i:i + _SEARCH_BATCH]

                    @retry_on_transient_error(max_attempts=5, delay=2.0)
                    async def _upload_image_batch():
                        await child_client.upload_documents(documents=s_batch)

                    await _upload_image_batch()

                logger.info(f"Pushed {len(image_docs)} image docs for {filename}")

            # ── 3. Push parent document ──────────────────────────────────────
            full_content = "\n".join(full_content_parts)
            content_size_mb = len(full_content.encode("utf-8")) / (1024 * 1024)
            logger.info(f"Final parent document content for {filename}: {content_size_mb:.2f} MB")

            parent_doc = {
                "id": parent_key,
                "title": filename,
                "titleVector": title_vector,
                "metadata_storage_name": filename,
                "assistant_id": assistant_id,
                "owner_id": owner_id,
                "isDeleted": False,
                "content": full_content,
                "has_images": True,
            }

            @retry_on_transient_error(max_attempts=5, delay=2.0)
            async def _upload_parent():
                await parent_client.upload_documents(documents=[parent_doc])

            await _upload_parent()
            logger.info(f"Successfully pushed parent doc for {filename}")

        finally:
            await parent_client.close()
            await child_client.close()

    @retry_on_transient_error(max_attempts=3, delay=1.0)
    async def upload_single_file(
        self,
        prefix: str,
        file: UploadFile,
        metadata: dict,
        results: list
    ):
        """
        Upload a single file to blob storage with validation and error handling.
        
        Args:
            prefix: Blob path prefix (owner_id/assistant_id/)
            file: UploadFile object to upload
            metadata: Dict with assistant_id, owner_id, isDeleted
            results: List to append upload result to
        """
        result = {"filename": file.filename}
        
        try:
            start_time = time.time()
            
            # Validate filename (extension whitelist, path safety)
            self._validate_filename(file.filename)

            # Strip apostrophes, they break OData filter string literals and
            stripped = file.filename.replace("'", "")
            if stripped != file.filename:
                logger.info(f"Stripped apostrophes from filename '{file.filename}' → '{stripped}'")
                file.filename = stripped

            # Get file size - handle both real files and in-memory files (BytesIO)
            try:
                # Try to get size from file descriptor (real files)
                file_size = os.fstat(file.file.fileno()).st_size
            except (AttributeError, io.UnsupportedOperation):
                # For in-memory files (BytesIO from SharePoint), seek to end to get size
                file.file.seek(0, 2)  # Seek to end
                file_size = file.file.tell()  # Get current position (= file size)
                file.file.seek(0)  # Reset to beginning for upload
            
            # Hard reject files over the configured size limit
            self._validate_file_size(file_size)

            fname = file.filename or ""
            ext = os.path.splitext(fname)[1].lower()
            # Default content type from the uploaded file; may be overridden below
            content_type = file.content_type or "application/octet-stream"

            # --- LibreOffice DOCX/PPTX → PDF conversion ---
            # Only convert small office files (<push threshold). Large ones go straight
            # to the normal indexer - DI does not handle images from DOCX/PPTX 
            _threshold_bytes = self.config.push_index_threshold_mb * 1024 * 1024
            if ext in self._LIBREOFFICE_CONVERT_EXTENSIONS and file_size < _threshold_bytes:
                try:
                    file_bytes = file.file.read()
                    file.file.seek(0)  # reset so original is still readable on fallback
                    pdf_bytes, pdf_fname = await self._convert_to_pdf(file_bytes, fname)

                    # Inspect the converted PDF for qualifying images.
                    has_images = await asyncio.to_thread(
                        self._pdf_has_qualifying_images, pdf_bytes
                    )

                    if has_images:
                        # Keep the PDF: DI will extract images from it.
                        file.file = io.BytesIO(pdf_bytes)
                        file_size = len(pdf_bytes)
                        fname = pdf_fname
                        ext = ".pdf"
                        content_type = "application/pdf"
                        result["filename"] = fname
                        logger.info(
                            f"LibreOffice converted '{file.filename}' → '{fname}' "
                            f"({file_size} bytes) — qualifying images found, keeping PDF"
                        )
                    else:
                        # No qualifying images → fall back to original file.
                        logger.info(
                            f"Converted PDF for '{fname}' has no qualifying images "
                            f"(min {self.config.min_image_width_px}×"
                            f"{self.config.min_image_height_px}px) — "
                            "uploading original for native DI indexing"
                        )
                except Exception as lo_err:
                    logger.warning(
                        f"LibreOffice conversion failed for '{fname}', "
                        f"uploading original: {lo_err}"
                    )

            # Construct full blob path
            blob_path = f"{prefix}{fname}"
            blob_client = self.container_client.get_blob_client(blob_path)
            content_settings = ContentSettings(content_type=content_type)

            # Determine if this file needs push-indexing.
            threshold_bytes = self.config.push_index_threshold_mb * 1024 * 1024
            needs_push_index = False  #ext == ".pdf" and file_size > threshold_bytes

            blob_metadata = dict(metadata)
            if needs_push_index:
                blob_metadata["AzureSearch_Skip"] = "true"
                blob_metadata["push_index_candidate"] = "true"  # Mark explicitly for recovery scan

            try:
                # Upload with timeout protection
                # asyncio.to_thread runs blocking upload_blob in thread pool
                await asyncio.wait_for(
                    asyncio.to_thread(
                        lambda: blob_client.upload_blob(
                            file.file,
                            overwrite=True,
                            metadata=blob_metadata,
                            content_settings=content_settings
                        )
                    ),
                    timeout=self.config.blob_upload_timeout
                )

                # Upload succeeded - record success
                result["status"] = "uploaded"
                result["size_bytes"] = file_size
                result["time"] = str(round(time.time() - start_time, 4))
                result["assistant_id"] = metadata.get("assistant_id", "")

                logger.info(f"Uploaded file: {fname} ({file_size} bytes)")

                # Push-index large PDFs via the Azure Queue so the upload
                # response returns immediately and jobs survive restarts
                if needs_push_index:
                    queue_msg = json.dumps({
                        "blob_path": blob_path,
                        "owner_id": blob_metadata["owner_id"],
                        "assistant_id": blob_metadata["assistant_id"],
                    })
                    await asyncio.to_thread(
                        self._push_index_queue_client.send_message, queue_msg
                    )
                    logger.info(f"Enqueued push-index job for {fname} ({file_size / 1024 / 1024:.1f} MB)")
            except asyncio.TimeoutError:
                # Upload took too long
                result["status"] = "failed"
                result["reason"] = f"Upload timed out after {self.config.blob_upload_timeout}s"
                logger.error(f"Upload timeout for {file.filename}")

        except ValidationError as e:
            # Validation failed (bad filename, too large, wrong extension)
            result["status"] = "failed"
            result["reason"] = f"Validation error: {str(e)}"
            logger.warning(f"Validation failed for {file.filename}: {e}")
            
        except Exception as e:
            # Some other unexpected error
            result["status"] = "failed"
            result["reason"] = str(e)
            logger.error(f"Upload failed for {file.filename}: {e}")
        
        # Append result regardless of success/failure
        results.append(result)

    async def upload_files(
        self,
        files: List[UploadFile],
        assistant_id: str,
        owner_id: str,
        results: Optional[List[dict]] = None,
            overwrite: bool = False,
            run_indexer: str = "true"
    ) -> List[dict]:
        """
        Upload multiple files concurrently with validation and concurrency control.
        
        Args:
            files: List of UploadFile objects to upload
            assistant_id: Assistant ID (validated for format)
            owner_id: Owner ID (validated for format)
            results: Optional list to store results (created if None)
            overwrite: Currently unused (always overwrites)
            run_indexer: Whether to run the indexer after uploading files (default: "true")
        
        Returns:
            List of result dicts, one per file with status and metadata
        """
        if results is None:
            results = []

        # Validate IDs upfront before any uploads
        self._validate_assistant_id(assistant_id)
        self._validate_owner_id(owner_id)
        
        if not files:
            logger.warning("No files provided for upload")
            return results

        # Validate total batch size if limit is enabled
        if self.config.batch_upload_max_size_mb > 0:
            total_size = 0
            for file in files:
                try:
                    # Get size without consuming the stream
                    await file.seek(0, 2)
                    curr_pos = await file.tell()
                    total_size += curr_pos
                    await file.seek(0)
                except Exception as e:
                    logger.warning(f"Could not determine size for {file.filename}: {e}")

            max_batch_size = self.config.batch_upload_max_size_mb * 1024 * 1024
            if total_size > max_batch_size:
                raise ValidationError(
                    f"Total batch size {total_size / 1024 / 1024:.2f}MB exceeds "
                    f"maximum {self.config.batch_upload_max_size_mb}MB"
                )

        # Prepare blob path prefix and metadata
        prefix = f"{owner_id}/{assistant_id}/upload/"
        metadata = {
            "assistant_id": assistant_id,  # Mapped to index field for filtering
            "owner_id": owner_id,          # Mapped to index field for filtering
            "isDeleted": "false",          # Soft delete flag
            "source": "upload",            # Upload origin
        }

        logger.info(f"Uploading {len(files)} files for assistant {assistant_id}")

        # Create semaphore for concurrency control
        # Only max_concurrent_uploads uploads can be in-progress simultaneously
        semaphore = asyncio.Semaphore(self.config.max_concurrent_uploads)
        
        async def upload_with_semaphore(file: UploadFile):
            """
            Wrapper that acquires semaphore before uploading.
            
            The 'async with semaphore:' pattern:
            1. Tries to acquire semaphore (waits if at limit)
            2. Executes upload
            3. Releases semaphore automatically (even on exception)
            """
            async with semaphore:
                await self.upload_single_file(prefix, file, metadata, results)
        
        # Create upload tasks and execute concurrently
        # gather() waits for all tasks to complete
        await asyncio.gather(*[upload_with_semaphore(f) for f in files])

        # Trigger both indexers to process uploaded files if requested
        # Both DI and standard indexers scan the container for their respective file types
        if run_indexer.lower() == "true":
            try:
                self._run_both_indexers()
            except Exception as e:
                # Indexer run failed - log but don't fail the upload
                # Files are uploaded successfully, just not indexed yet
                # Indexers run on schedule, so they'll be indexed eventually
                logger.warning(f"Failed to run indexers: {e}")
                for r in results:
                    r["indexer"] = f"Indexer run failed: {str(e)}"

        # Log summary
        success_count = sum(1 for r in results if r.get("status") == "uploaded")
        logger.info(f"Upload complete: {success_count}/{len(files)} files successful")

        return results

    async def search_files(
        self,
        assistant_id: str,
        owner_id: str,
        search_query: str = "*",
        include_deleted: bool = False,
        page_size: int = 200,
        continuation_token: str | None = None,
        folder_prefix: str | None = None,
    ) -> dict:
        """
        List one page of direct children at a given virtual folder within the
        assistant's blob prefix (hierarchical, delimiter-based listing).

        Args:
            assistant_id: Assistant ID
            owner_id: Owner ID
            search_query: Unused placeholder (kept for API compatibility)
            include_deleted: If True, include soft-deleted files
            page_size: Maximum number of items to return per page
            continuation_token: Opaque token from a previous call for next page
            folder_prefix: Sub-path within the assistant's prefix to list
                           (e.g. "upload/" or "MySite/General/").
                           None = list root level.

        Returns:
            {"files": [...], "continuation_token": str | None}
            Each item has: id, name, type ("file"|"folder"), and for files:
            file_size, source, last_modified, is_deleted.
        """
        self._validate_assistant_id(assistant_id)
        self._validate_owner_id(owner_id)

        # Guard against path traversal in the folder_prefix parameter
        if folder_prefix and any(p in folder_prefix for p in ['../', '..\\', '\0']):
            raise ValidationError("Invalid folder_prefix: path traversal not allowed")

        base_prefix = f"{owner_id}/{assistant_id}/"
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
                # Skip internal metadata files
                if hasattr(item, 'name') and item.name.endswith("/.assistant_meta"):
                    continue

                if hasattr(item, 'prefix'):
                    # BlobPrefix — virtual folder (e.g. "owner/asst/upload/")
                    rel_path = item.name.replace(base_prefix, "", 1)  # e.g. "upload/"
                    folder_name = rel_path.rstrip("/").split("/")[-1]
                    folder_item: dict = {
                        "id": rel_path,
                        "name": folder_name,
                        "type": "folder",
                        "has_children": True,
                    }
                    # For root-level folders: attach source/sharepoint_url AND verify the folder
                    # still has at least one non-deleted blob. After a batch delete the virtual
                    # prefix still appears in walk_blobs even when all blobs are soft-deleted —
                    # skip those empty-after-delete folders so they don't show up in the UI.
                    # The same check applies to sub-folders (folder_prefix is not None).
                    is_upload_folder = (folder_prefix is None and rel_path == "upload/")
                    if folder_prefix is None:
                        folder_item["source"] = "upload" if is_upload_folder else "sharepoint"
                    has_live_blob = False
                    sp_url = None
                    # Check for live blobs under this folder
                    async for blob in self.async_container_client.list_blobs(
                        name_starts_with=f"{base_prefix}{rel_path}",
                        include=["metadata"],
                    ):
                        blob_meta = blob.metadata or {}
                        if blob_meta.get("isDeleted", "false").lower() != "true":
                            has_live_blob = True
                            if folder_prefix is None and not is_upload_folder and sp_url is None:
                                sp_url = blob_meta.get("sharepoint_url")
                            break  # one live blob is enough
                    if not has_live_blob:
                        continue  # skip — all blobs are soft-deleted
                    if folder_prefix is None and sp_url:
                        folder_item["sharepoint_url"] = sp_url
                    items.append(folder_item)
                else:
                    # BlobItem — metadata is included in the listing response (no extra HTTP call)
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

            logger.info(
                f"Found {len(items)} items at '{full_prefix}' for assistant {assistant_id}"
            )
            return {"files": items, "continuation_token": next_token}

        except Exception as e:
            logger.error(f"Failed to list files: {e}")
            raise

    def _generate_source_url(self, blob_path: str, page: Optional[int] = None) -> str:
        """
        Generate a time-limited (24 hours) SAS URL for a blob, with an optional page fragment
        appended so PDF viewers open directly to the right page.

        The URL format ``…?<sas>#page=N`` is understood by most PDF viewers (Adobe, browser
        built-ins, PDF.js).  For line-level highlighting, pass the ``bounding_polygons`` field
        alongside this URL to a PDF.js-based viewer — it exposes a ``PDFPageView`` API that
        accepts bounding-box coordinates in the page’s user-space (inches from top-left).

        Args:
            blob_path: Full blob path (e.g. ``owner_id/assistant_id/filename.pdf``)
            page: 1-based page number to append as ``#page=N`` fragment (optional)

        Returns:
            SAS URL string, or empty string on failure
        """
        try:
            blob_client = self.container_client.get_blob_client(blob_path)
            account_key = getattr(self.blob_service_client.credential, "account_key", None)
            if account_key:
                sas_token = generate_blob_sas(
                    account_name=self.blob_service_client.account_name,
                    container_name=self.config.container_name,
                    blob_name=blob_path,
                    account_key=account_key,
                    permission=BlobSasPermissions(read=True),
                    expiry=datetime.now(timezone.utc) + timedelta(hours=24)
                )
            else:
                delegation_key = self.blob_service_client.get_user_delegation_key(
                    key_start_time=datetime.now(timezone.utc),
                    key_expiry_time=datetime.now(timezone.utc) + timedelta(hours=24)
                )
                sas_token = generate_blob_sas(
                    account_name=self.blob_service_client.account_name,
                    container_name=self.config.container_name,
                    blob_name=blob_path,
                    user_delegation_key=delegation_key,
                    permission=BlobSasPermissions(read=True),
                    expiry=datetime.now(timezone.utc) + timedelta(hours=24)
                )
            url = f"{blob_client.url}?{sas_token}"
            if page and blob_path.lower().endswith(".pdf"):
                url = f"{url}#page={page}"
            return url
        except Exception as e:
            logger.warning(f"Failed to generate SAS URL for {blob_path}: {e}")
            return ""

    def _generate_knowledge_store_image_url(self, content_path: str) -> str:
        """
        Generate a time-limited (24 hours) SAS URL for an extracted image stored
        in the **knowledge store** blob container.

        The knowledge store file projection saves each normalized image as a
        separate blob.  The ``content_path`` index field stores
        ``"<container>/<imagePath>"`` (built by the ShaperSkill).
        For example: ``"simple-assistant-vision-images/aHR0cHM6...001.jpg"``.

        This method splits the container name from the blob name and generates
        a SAS URL.

        Args:
            content_path: Value of the ``content_path`` index field.
                          Format: ``"<container>/<imagePath>"``.

        Returns:
            SAS URL string, or empty string on failure.
        """
        if not content_path:
            return ""

        try:
            # content_path = "<container>/<blobName>" — split on first slash
            parts = content_path.split("/", 1)
            if len(parts) == 2:
                ks_container_name = parts[0]
                ks_blob_name = parts[1]
            else:
                # Fallback: treat entire value as blob name in the configured container
                ks_container_name = self.config.image_projection_container
                ks_blob_name = content_path

            # Get a blob client for the knowledge store container
            ks_container_client = self.blob_service_client.get_container_client(ks_container_name)
            blob_client = ks_container_client.get_blob_client(ks_blob_name)

            account_key = getattr(self.blob_service_client.credential, "account_key", None)
            if account_key:
                sas_token = generate_blob_sas(
                    account_name=self.blob_service_client.account_name,
                    container_name=ks_container_name,
                    blob_name=ks_blob_name,
                    account_key=account_key,
                    permission=BlobSasPermissions(read=True),
                    expiry=datetime.now(timezone.utc) + timedelta(hours=24)
                )
            else:
                delegation_key = self.blob_service_client.get_user_delegation_key(
                    key_start_time=datetime.now(timezone.utc),
                    key_expiry_time=datetime.now(timezone.utc) + timedelta(hours=24)
                )
                sas_token = generate_blob_sas(
                    account_name=self.blob_service_client.account_name,
                    container_name=ks_container_name,
                    blob_name=ks_blob_name,
                    user_delegation_key=delegation_key,
                    permission=BlobSasPermissions(read=True),
                    expiry=datetime.now(timezone.utc) + timedelta(hours=24)
                )
            return f"{blob_client.url}?{sas_token}"
        except Exception as e:
            logger.warning(f"Failed to generate knowledge store image URL for {content_path}: {e}")
            return ""

    _OFFICE_VIEWER_EXTS = {".xlsx", ".xls", ".docx", ".doc", ".pptx", ".ppt", ".csv"}

    def _get_viewer_url(self, sas_url: str, filename: str) -> str:
        """
        Return the best URL for opening ``filename`` in a browser:

        * **.pdf** — SAS URL as-is (already has ``#page=N`` when relevant).
        * **.xlsx / .docx / .pptx / .doc / .xls / .ppt / .csv** — wrapped in the
          Microsoft Office Online viewer so the file opens inline without
          requiring a local Office installation.
        * **everything else (csv, txt, …)** — raw SAS URL (triggers download).

        Args:
            sas_url:  Pre-signed blob URL (already from ``_generate_source_url``).
            filename: Bare filename, used only for extension detection.

        Returns:
            Browser-ready URL string.
        """
        if not sas_url:
            return ""
        ext = os.path.splitext(filename.lower())[1]
        if ext in self._OFFICE_VIEWER_EXTS:
            return f"https://view.officeapps.live.com/op/view.aspx?src={quote(sas_url, safe='')}"
        return sas_url  # PDF already has #page=N; CSV/txt just download

    @staticmethod
    def _get_source_location_label(
        filename: str,
        page: Optional[int],
        section_name: Optional[str] = None,
    ) -> str:
        """
        Human-readable location label for a search result, e.g. ``"Slide 4"``.

        DocumentIntelligenceLayoutSkill emits a 1-based ``pageNumber`` and an
        optional ``sectionName`` (sheet name for XLSX):

        * PDF / DOCX → ``"Page N"``
        * PPTX / PPT → ``"Slide N"``
        * XLSX / XLS → ``"Sheet: Revenue"`` when name known, else ``"Sheet N"``
        * CSV, TXT, … → ``""``
        """
        ext = os.path.splitext(filename.lower())[1]
        if ext in (".pptx", ".ppt"):
            return f"Slide {page}" if page else ""
        if ext in (".xlsx", ".xls"):
            if section_name:
                return f"Sheet: {section_name}"
            return f"Sheet {page}" if page else ""
        if ext in (".pdf", ".docx", ".doc"):
            return f"Page {page}" if page else ""
        return f"Page {page}" if page else ""  # sane fallback for html, xml, etc.

    def _polygon_center(self, bounding_polygons_str: str) -> Tuple[Optional[float], Optional[float]]:
        """
        Parse a bounding_polygons JSON string and return the (x_center, y_center)
        of the FIRST polygon.  Returns (None, None) if the string is empty / malformed.

        Bounding polygons are stored as a JSON string of the form:
        ``[[{"x":1.55,"y":0.40},{"x":6.97,"y":0.40},...], ...]``
        Each polygon is a list of {x, y} points (inches from page top-left).
        """
        if not bounding_polygons_str:
            return None, None
        try:
            polys = json.loads(bounding_polygons_str)
            if not polys or not polys[0]:
                return None, None
            first_poly = polys[0]
            x_coords = [pt["x"] for pt in first_poly if "x" in pt]
            y_coords = [pt["y"] for pt in first_poly if "y" in pt]
            x_center = (min(x_coords) + max(x_coords)) / 2.0 if x_coords else None
            y_center = (min(y_coords) + max(y_coords)) / 2.0 if y_coords else None
            return x_center, y_center
        except (json.JSONDecodeError, TypeError, KeyError):
            return None, None

    @staticmethod
    def _polygon_bbox(bounding_polygons_str: str) -> Optional[Tuple[float, float, float, float]]:
        """
        Parse a bounding_polygons JSON string and return the axis-aligned bounding box
        (min_x, min_y, max_x, max_y) of the FIRST polygon.
        Returns None if the string is empty / malformed.
        """
        if not bounding_polygons_str:
            return None
        try:
            polys = json.loads(bounding_polygons_str)
            if not polys or not polys[0]:
                return None
            first_poly = polys[0]
            x_coords = [pt["x"] for pt in first_poly if "x" in pt]
            y_coords = [pt["y"] for pt in first_poly if "y" in pt]
            if not x_coords or not y_coords:
                return None
            return min(x_coords), min(y_coords), max(x_coords), max(y_coords)
        except (json.JSONDecodeError, TypeError, KeyError):
            return None

    @staticmethod
    def _has_poor_image_result(results: List[dict]) -> bool:
        """
        Return True if any image result has a low-confidence or missing caption,
        suggesting nearby-image enrichment might surface a better match.
        Confidence threshold: 0.5 (matches tools.py default).
        """
        _POOR_CAPTION_THRESHOLD = 0.5
        for r in results:
            if r.get("content_type") == "image":
                conf = r.get("_caption_confidence")
                if conf is None:
                    return True
                try:
                    if float(conf) < _POOR_CAPTION_THRESHOLD:
                        return True
                except (TypeError, ValueError):
                    return True
        return False

    async def _enrich_with_nearby_images(
        self,
        results: List[dict],
        assistant_id: str,
        owner_id: str,
        search_client: SearchClient,
        search_query: str = "",
        max_nearby_per_chunk: int = 2,
    ) -> List[dict]:
        """
        Enriches text results with the closest image(s) from the SAME PAGE.

        Looks at text results that don't share a (file, page) with an existing
        image result and injects the spatially-nearest image(s) as standalone
        result items with ``"nearby": True``.

        Strategy:
            1. Query image records for the same file AND page (filter: content_path ne null).
            2. Rank candidates by distance from text polygon center to image bbox edge.
            3. Inject the best image(s) as standalone result dicts appended to results.

        Args:
            results:              Primary search results (text + image).
            assistant_id:         For tenant isolation filter.
            owner_id:             For tenant isolation filter.
            search_client:        An already-open async SearchClient for the child index.
            search_query:         Original query string (for logging context).
            max_nearby_per_chunk: Max images to inject per text chunk (default 2).

        Returns:
            The enriched results list (injected images appended).
        """
        # ── Collect (file, page) pairs already covered by a relevant image ──
        pages_with_images: set = set()
        for r in results:
            if r.get("content_type") == "image":
                fname = r.get("metadata_storage_name", "")
                pg = r.get("source_page_number")
                if fname and pg:
                    pages_with_images.add((fname, pg))

        text_results_needing_images: List[Tuple[int, str, int, Optional[float], Optional[float]]] = []
        for idx, r in enumerate(results):
            if r.get("content_type") != "text":
                continue
            filename = r.get("metadata_storage_name", "")
            page = r.get("source_page_number")
            if not filename or not page:
                continue
            if (filename, page) in pages_with_images:
                continue
            x_center, y_center = self._polygon_center(r.get("bounding_polygons", ""))
            text_results_needing_images.append((idx, filename, page, x_center, y_center))

        if not text_results_needing_images:
            return results

        # Cap to top 2 text results to keep latency bounded
        text_results_needing_images = text_results_needing_images[:2]
        logger.info(
            f"Enriching {len(text_results_needing_images)} text result(s) with nearby images"
        )

        # Group by (file, page) so we issue a single query per page
        pages_to_enrich: dict = {}
        for idx, filename, page, x_center, y_center in text_results_needing_images:
            pages_to_enrich.setdefault((filename, page), []).append((idx, x_center, y_center))

        for (filename, page), text_entries in pages_to_enrich.items():
            try:
                # Relaxed minimum size for enrichment queries (half the normal threshold)
                enrichment_min_w = max(self.config.min_image_width_px // 2, 50)
                enrichment_min_h = max(self.config.min_image_height_px // 2, 50)

                filter_expr = (
                    f"assistant_id eq '{assistant_id}' and owner_id eq '{owner_id}' and "
                    f"metadata_storage_name eq '{filename}' and source_page_number eq {page} and "
                    f"content_path ne null"
                    f" and ((image_width eq null or image_height eq null) or "
                    f"(image_width ge {enrichment_min_w} and image_height ge {enrichment_min_h}))"
                )

                image_results = await search_client.search(
                    search_text="*",
                    filter=filter_expr,
                    select=["image_caption", "caption_confidence", "content_path",
                            "bounding_polygons", "source_page_number", "metadata_storage_name"],
                    top=20
                )

                page_images = []
                async for img in image_results:
                    img_dict = dict(img)
                    img_x, img_y = self._polygon_center(img_dict.get("bounding_polygons", ""))
                    img_bbox = self._polygon_bbox(img_dict.get("bounding_polygons", ""))
                    content_path = img_dict.get("content_path", "")
                    image_url = self._generate_knowledge_store_image_url(content_path) if content_path else ""
                    page_images.append({
                        "image_caption": img_dict.get("image_caption", ""),
                        "caption_confidence": img_dict.get("caption_confidence"),
                        "imageUrl": image_url,
                        "bounding_polygons": img_dict.get("bounding_polygons", ""),
                        "source_page_number": img_dict.get("source_page_number") or page,
                        "metadata_storage_name": filename,
                        "x_center": img_x,
                        "y_center": img_y,
                        "bbox": img_bbox,
                    })

                if not page_images:
                    continue

                logger.info(
                    f"Enrichment: found {len(page_images)} candidate images "
                    f"for {filename} page {page}"
                )

                injected: list = []
                for idx, text_x, text_y in text_entries:
                    def _dist(img, px=text_x, py=text_y):
                        px = px or 0.0
                        py = py or 0.0
                        bbox = img.get("bbox")
                        if bbox is not None:
                            min_x, min_y, max_x, max_y = bbox
                            dx = max(min_x - px, 0.0, px - max_x)
                            dy = max(min_y - py, 0.0, py - max_y)
                            return math.hypot(dx, dy)
                        dx = px - (img.get("x_center") or 0.0)
                        dy = py - (img.get("y_center") or 0.0)
                        return math.hypot(dx, dy)

                    ranked = sorted(page_images, key=_dist)
                    chosen = [c for c in ranked if c.get("imageUrl")][:max_nearby_per_chunk]

                    for img in chosen:
                        caption = img.get("image_caption") or "image"
                        img_page = img.get("source_page_number") or page
                        blob_path = f"{owner_id}/{assistant_id}/{filename}"
                        sas_url = self._generate_source_url(blob_path, img_page)
                        viewer_url = self._get_viewer_url(sas_url, filename)
                        location_label = self._get_source_location_label(filename, img_page)

                        img_result: dict = {
                            "content_type": "image",
                            "nearby": True,
                            "source": f"{filename}, {location_label}" if location_label else filename,
                            "image_caption": caption,
                            "metadata_storage_name": filename,
                            "source_page_number": img_page,
                            "imageUrl": img["imageUrl"],
                        }
                        if viewer_url:
                            img_result["viewerUrl"] = viewer_url
                        injected.append(img_result)
                        logger.info(
                            f"Injecting nearby image for chunk[{idx}] (page {page}): "
                            f"{caption[:60]}"
                        )

                results.extend(injected)

            except Exception as e:
                logger.warning(f"Proximity image search failed for {filename} page {page}: {e}")
                continue

        return results

    async def search_chunks(
        self,
        assistant_id: str,
        owner_id: str,
        search_query: str,
        top: int = 10,
        include_images: bool = False,
    ) -> List[dict]:
        """
        Search document chunks for RAG (Retrieval Augmented Generation).
        Returns both text chunks and image captions (if vision is enabled).

        Args:
            include_images: When True, runs nearby-image enrichment even if
                            the primary results contain no image hits. Set this
                            when the caller knows visual content is expected.
        """
        # Validate IDs
        self._validate_assistant_id(assistant_id)
        self._validate_owner_id(owner_id)
        
        # Validate search query
        if not search_query or not search_query.strip():
            raise ValidationError("search_query cannot be empty")
        
        # Validate top parameter
        if top < 1 or top > 100:
            raise ValidationError("top must be between 1 and 100")

        search_client = None
        try:
            # Create search client for child index (chunks)
            search_client = SearchClient(
                endpoint=self.config.search_endpoint,
                index_name=f"{self.config.index_name}-pages",
                credential=self._async_search_credential,
            )
            
            # Base filter expression for tenant isolation
            base_filter_expr = f"assistant_id eq '{assistant_id}' and owner_id eq '{owner_id}'"

            # Query-time tiny image filtering so low-value image artifacts are never returned.
            # Keep all text chunks (image_caption eq null), and for image rows require minimum dimensions.
            filter_expr = base_filter_expr
            if self.config.enable_vision_indexing:
                filter_expr = (
                    f"{base_filter_expr} and "
                    f"((image_width eq null or image_height eq null) or "
                    f"(image_width ge {self.config.min_image_width_px} and image_height ge {self.config.min_image_height_px}))"
                )
            
            # Build select clause — always fetch location fields for source highlighting
            select_fields = ["chunk", "parent_id", "metadata_storage_name",
                             "source_page_number", "bounding_polygons"]
            if self.config.enable_vision_indexing:
                select_fields.extend(["image_caption", "caption_confidence", "content_path"])
            
            # Build vector queries - DUAL VECTOR SEARCH for best RAG results
            # Always search text chunks, optionally ALSO search image captions
            vector_queries = [
                # Primary: Search text chunk vectors
                VectorizableTextQuery(
                    text=search_query,
                    k=5,
                    fields="vector",  # Text chunk embeddings
                    weight=1.0
                )
            ]
            
            if self.config.enable_vision_indexing:
                # Secondary: ALSO search image caption vectors
                # This enables finding relevant images alongside text
                vector_queries.append(
                    VectorizableTextQuery(
                        text=search_query,
                        k=5,
                        fields="caption_vector",  # Image caption embeddings
                        weight=1.0
                    )
                )
            
            # Execute semantic hybrid search (text + vector)
            results = await search_client.search(
                search_text=search_query,
                search_fields=["chunk", "image_caption"],
                vector_queries=vector_queries,
                query_type="semantic",
                semantic_configuration_name="simple-assistant-pages-semantic-config",
                filter=filter_expr,
                select=select_fields,
                top=top
            )

            # Convert async iterator to list and transform results
            transformed_results = []
            result_index = 0
            async for result in results:
                result_dict = dict(result)

                # Extract scores from result metadata
                # RRF/Hybrid score from @search.score
                if hasattr(result, 'score'):
                    result_dict["score"] = result.score
                elif hasattr(result, '@search.score'):
                    result_dict["score"] = getattr(result, '@search.score', 0.0)
                else:
                    # Try to get from dict keys that might contain score
                    result_dict["score"] = result_dict.get("@search.score", result_dict.get("score", 0.0))

                # Semantic reranker score (if semantic ranking was used)
                # Range: 0.0 - 4.0, higher is more semantically relevant
                if hasattr(result, 'reranker_score'):
                    result_dict["reranker_score"] = result.reranker_score
                elif hasattr(result, '@search.rerankerScore'):
                    result_dict["reranker_score"] = getattr(result, '@search.rerankerScore', None)
                else:
                    result_dict["reranker_score"] = result_dict.get("@search.rerankerScore", None)

                # Determine content_type based on result data.
                # An image record has either an image_caption OR a content_path
                source_filename = result_dict.get("metadata_storage_name") or result_dict.get("parent_id", "")
                page = result_dict.get("source_page_number")

                if result_dict.get("image_caption") or result_dict.get("content_path"):
                    # === Image relevance gate ===
                    # Only keep images that ranked in the top 3 positions.
                    if result_index >= 3:
                        logger.info(
                            f"Dropping image outside top-3 (position={result_index}): "
                            f"{result_dict.get('image_caption', '')[:80]}"
                        )
                        result_index += 1
                        continue

                    result_dict["content_type"] = "image"
                    # Store confidence as internal field for _has_poor_image_result check.
                    result_dict["_caption_confidence"] = result_dict.get("caption_confidence")
                    # Strip AI-generated caption from API response — captions are
                    # often inaccurate. The caption still lives in the index for
                    # vector search ranking; we just don't surface it to end users.
                    result_dict.pop("image_caption", None)
                    # === Knowledge Store Image URL ===
                    # content_path stores "<container>/<imagePath>" built by
                    # the ShaperSkill. Generate a SAS URL pointing directly to
                    # the extracted image in blob storage for inline display.
                    content_path = result_dict.get("content_path", "")
                    if content_path:
                        result_dict["imageUrl"] = self._generate_knowledge_store_image_url(content_path)
                    elif source_filename:
                        # Fallback: link to source document page if content_path missing
                        blob_path = f"{owner_id}/{assistant_id}/{source_filename}"
                        result_dict["imageUrl"] = self._generate_source_url(blob_path, page)
                    else:
                        result_dict["imageUrl"] = ""
                    # Also provide the source document URL for context navigation
                    if source_filename:
                        blob_path = f"{owner_id}/{assistant_id}/{source_filename}"
                        result_dict["sourceUrl"] = self._generate_source_url(blob_path, page)
                    else:
                        result_dict["sourceUrl"] = ""
                    result_dict["sourceLocation"] = self._get_source_location_label(source_filename, page)
                else:
                    result_dict["content_type"] = "text"
                    if source_filename:
                        blob_path = f"{owner_id}/{assistant_id}/{source_filename}"
                        # Raw SAS URL — PDF already has #page=N, non-PDF does not
                        sas_url = self._generate_source_url(blob_path, page)
                        result_dict["sourceUrl"] = sas_url
                        # viewerUrl: Office Online for xlsx/docx/pptx, same as sourceUrl for PDF/csv
                        result_dict["viewerUrl"] = self._get_viewer_url(sas_url, source_filename)
                    else:
                        result_dict["sourceUrl"] = ""
                        result_dict["viewerUrl"] = ""
                    # e.g. "Page 2", "Slide 4", "Sheet 2" — empty when unknown
                    result_dict["sourceLocation"] = self._get_source_location_label(source_filename, page)

                transformed_results.append(result_dict)
                result_index += 1

            # === POLYGON PROXIMITY SEARCH ===
            # Run when vision is enabled AND either:
            #   (a) the caller explicitly requests images, or
            #   (b) an initial image result has a low-confidence caption.
            if self.config.enable_vision_indexing and (
                include_images or self._has_poor_image_result(transformed_results)
            ):
                transformed_results = await self._enrich_with_nearby_images(
                    transformed_results, assistant_id, owner_id, search_client, search_query
                )
            else:
                logger.info(
                    "Skipping nearby-image enrichment — include_images=False and "
                    "all initial image results have confident captions (or vision disabled)."
                )

            # === IMAGE DEDUPLICATION ===
            # Remove duplicate images (same imageUrl = same extracted image)
            seen_image_urls: set = set()
            deduped: list = []
            for r in transformed_results:
                if r.get("content_type") != "image":
                    deduped.append(r)
                else:
                    url = r.get("imageUrl", "")
                    if url and url not in seen_image_urls:
                        seen_image_urls.add(url)
                        deduped.append(r)
                    elif not url:
                        deduped.append(r)
            transformed_results = deduped

            # === NEARBY NOTICE ===
            # Append a hint to the result list when proximity-injected images
            # are present but no directly-matched image was returned, so the
            # calling LLM knows the images are contextually inferred.
            has_direct_image = any(
                r.get("content_type") == "image" and not r.get("nearby")
                for r in transformed_results
            )
            has_nearby_image = any(
                r.get("content_type") == "image" and r.get("nearby")
                for r in transformed_results
            )
            if has_nearby_image and not has_direct_image:
                transformed_results.append({
                    "content_type": "nearby_notice",
                    "content": (
                        "Note: An exact image match wasn't found for your query — "
                        "some images above appear on the same page as relevant results "
                        "and may be related."
                    ),
                })

            return transformed_results

        except HttpResponseError as e:
            logger.error(f"Azure Search service error during search_chunks: {e}")
            raise
        except Exception as e:
            logger.error(f"Search failed: {e}")
            raise

        finally:
            if search_client:
                await search_client.close()

    async def get_file_content(
        self,
        assistant_id: str,
        owner_id: str,
        filename: str
    ) -> Tuple[bytes, str]:
        """
        Retrieve file content from blob storage.
        
        Args:
            assistant_id: Assistant ID (validated)
            owner_id: Owner ID (validated)
            filename: Name of file to retrieve (validated)
        
        Returns:
            Tuple of (content_bytes, content_type_string)
        """
        # Validate all inputs
        self._validate_assistant_id(assistant_id)
        self._validate_owner_id(owner_id)
        self._validate_filename(filename)
        
        # Construct blob path
        file_blob_path = f"{owner_id}/{assistant_id}/{filename}"
        blob_client = self.container_client.get_blob_client(file_blob_path)
        
        try:
            # Download blob
            blob_data = blob_client.download_blob()
            
            # Read all content into memory
            content = blob_data.readall()
            
            # Get content type from blob properties
            content_type = (
                blob_data.properties.content_settings.content_type 
                or "application/octet-stream"
            )
            
            logger.info(f"Retrieved file: {filename} ({len(content)} bytes)")
            return content, content_type
            
        except ResourceNotFoundError:
            logger.warning(f"File not found: {filename}")
            raise
        except Exception as e:
            logger.error(f"Failed to retrieve file content: {str(e)}")
            raise

    async def is_indexing_complete(
        self,
        assistant_id: str,
        owner_id: str
    ) -> bool:
        """
        Check whether all uploaded (non-deleted) files for an assistant
        have been indexed in the parent search index.

        Strategy: blob-first, then batch ID lookup via search.in().
        - Scans blobs to get the candidate list.
        - Computes the expected search doc ID for each blob
        - Checks IDs in batches of 100 via search.in() filter.
        - A blob is considered indexed if EITHER its percent-encoded ID
          (pull-indexer) OR its raw ID (push-indexer) exists in the index.

        Args:
            assistant_id: The assistant whose files to check.
            owner_id: The owner of the assistant (the user's ID).

        Returns:
            True if every uploaded file is indexed, False otherwise.
        """
        self._validate_assistant_id(assistant_id)
        self._validate_owner_id(owner_id)

        # 1. Collect non-deleted blobs (full blob paths).
        prefix = f"{owner_id}/{assistant_id}/"
        try:
            raw_blobs = await asyncio.to_thread(
                lambda: list(self.container_client.list_blobs(
                    name_starts_with=prefix,
                    include=["metadata"]
                ))
            )
        except Exception as e:
            logger.error(f"Failed to list blobs for indexing check: {e}")
            raise

        candidate_blob_names: list[str] = []
        for blob in raw_blobs:
            if blob.name.endswith("/.assistant_meta"):
                continue
            meta = blob.metadata or {}
            if meta.get("isDeleted", "false").lower() == "true":
                continue
            candidate_blob_names.append(blob.name)

        if not candidate_blob_names:
            return True

        # 2. Compute expected search doc IDs for each blob.
        # Pull-indexed: Azure Search indexer percent-encodes blob paths
        #   (spaces → %20, but commas/parens/etc. left as-is).
        # Push-indexed: _compute_ks_folder_name uses raw (non-encoded) URIs.
        account_url = self.blob_service_client.url.rstrip("/")
        container = self.config.container_name

        special_chars = "/:@!$&'()*+,;=-._~"  # chars Azure Storage leaves unencoded

        def _doc_id(blob_name: str, percent_encode: bool) -> str:
            path = urllib.parse.quote(blob_name, safe=special_chars) if percent_encode else blob_name
            blob_uri = f"{account_url}/{container}/{path}"
            raw = base64.b64encode(blob_uri.encode("utf-8")).decode("ascii")
            padding_count = len(raw) - len(raw.rstrip("="))
            return raw.rstrip("=").replace("+", "-").replace("/", "_") + str(padding_count)

        # Map each ID variant back to its blob so we can report which ones are missing
        id_to_blob: dict[str, str] = {}
        blob_to_ids: dict[str, list[str]] = {}
        for blob_name in candidate_blob_names:
            enc_id = _doc_id(blob_name, percent_encode=True)
            raw_id = _doc_id(blob_name, percent_encode=False)
            id_to_blob[enc_id] = blob_name
            id_to_blob[raw_id] = blob_name
            blob_to_ids[blob_name] = [enc_id, raw_id]

        # 3. Batch-check IDs via search.in() — point lookups, no pagination.
        _BATCH = 100
        found_ids: set[str] = set()
        search_client = None
        try:
            search_client = SearchClient(
                endpoint=self.config.search_endpoint,
                index_name=self.config.index_name,
                credential=self._async_search_credential,
            )
            all_ids = list(id_to_blob.keys())
            for i in range(0, len(all_ids), _BATCH):
                batch = all_ids[i:i + _BATCH]
                id_list = "|".join(batch)
                filt = f"search.in(id, '{id_list}', '|')"
                results = await search_client.search(
                    search_text="*",
                    filter=filt,
                    select=["id"],
                    top=len(batch),
                )
                async for doc in results:
                    found_ids.add(doc["id"])
        except Exception as e:
            logger.error(f"Failed to query parent index for indexing check: {e}")
            raise
        finally:
            if search_client:
                await search_client.close()

        # 4. Every blob must have at least one ID variant present in the index.
        missing = [
            b for b in candidate_blob_names
            if not any(id_ in found_ids for id_ in blob_to_ids[b])
        ]
        if missing:
            logger.debug(
                f"is_indexing_complete: {len(missing)} blob(s) not yet indexed "
                f"for assistant={assistant_id}"
            )
        return len(missing) == 0

    def _compute_ks_folder_name(self, owner_id: str, assistant_id: str, filename: str) -> str:
        """
        Deterministically compute the knowledge store folder name for a file.

        Azure Search's knowledge store file projection stores extracted images
        in a folder named after the base64-encoded document key.  Since our
        indexer maps ``metadata_storage_path`` → ``id`` via ``base64Encode``,
        the folder name is::

            urlsafe_b64(metadata_storage_path).rstrip('=')

        where ``metadata_storage_path`` is the full blob URI, e.g.::

            https://account.blob.core.windows.net/container/ownerA/assistantX/report.pdf

        This lets us delete knowledge store images **without querying the
        search index** — eliminating eventual-consistency issues and the 50-row
        query cap of the old approach.

        Args:
            owner_id:     Owner ID
            assistant_id: Assistant ID
            filename:     Original filename (e.g. ``report.pdf``)

        Returns:
            The base64-encoded folder name used in the KS blob container.
        """
        # Reconstruct the full blob URI that Azure stores as metadata_storage_path
        account_url = self.blob_service_client.url.rstrip("/")
        blob_uri = f"{account_url}/{self.config.container_name}/{owner_id}/{assistant_id}/{filename}"

        # Azure Search's base64Encode uses .NET HttpServerUtility.UrlTokenEncode by default:
        # 1. Standard base64 encode
        # 2. Strip '=' padding
        # 3. Replace '+' → '-', '/' → '_' (URL-safe)
        # 4. Append a digit indicating how many '=' were removed (0, 1, or 2)
        # This trailing digit is NOT part of the data — it's the padding count.
        raw = base64.b64encode(blob_uri.encode("utf-8")).decode("ascii")
        padding_count = len(raw) - len(raw.rstrip("="))
        encoded = raw.rstrip("=").replace("+", "-").replace("/", "_") + str(padding_count)
        return encoded

    @staticmethod
    def _decode_parent_key_to_blob_path(
        parent_key: str,
        container_name: str,
    ) -> Optional[str]:
        """
        Decode an Azure Search document key (HttpServerUtility.UrlTokenEncode) to
        the container-relative blob path for the file.

        The key is a base64 encoding of the full blob URI.  This method reverses
        the encoding and strips the scheme + account + container prefix, returning
        the container-relative path (e.g. ``owner/asst/upload/report.pdf``).

        The decoded URI is the **ground truth** — it was built by
        ``_compute_ks_folder_name`` at push-index time from the exact same
        ``blob_path`` that was uploaded.  No external field (like
        ``metadata_storage_name``) is used, eliminating any risk of mismatch.

        Push-indexed keys are built from raw (non-percent-encoded) strings, so
        no ``urllib.parse.unquote`` is applied.  This avoids corrupting
        filenames that contain literal ``%`` characters.

        Args:
            parent_key:      The ``id`` field value from the parent search index.
            container_name:  Blob container name to strip from the decoded URI.

        Returns:
            Container-relative blob path, or ``None`` if decoding fails.
        """
        try:
            # Reverse HttpServerUtility.UrlTokenEncode:
            # last char is the number of '=' padding chars that were stripped.
            padding_count = int(parent_key[-1])
            b64 = parent_key[:-1].replace("-", "+").replace("_", "/") + "=" * padding_count
            blob_uri = base64.b64decode(b64).decode("utf-8")
            # blob_uri = "https://account.blob.core.windows.net/<container>/<path>"
            marker = f"/{container_name}/"
            idx = blob_uri.find(marker)
            if idx == -1:
                return None

            container_relative = blob_uri[idx + len(marker):]
            if not container_relative:
                return None  # nothing after container — malformed

            return container_relative
        except Exception:
            return None

    async def _delete_knowledge_store_images(
        self,
        assistant_id: str,
        owner_id: str,
        filename: Optional[str] = None
    ) -> int:
        """
        Delete extracted images from the knowledge store blob container.

        Strategy (deterministic — no index query needed):
        1. Compute the KS folder name from owner_id, assistant_id, and filename
           using the same base64 encoding Azure Search applies to the document key.
        2. List all blobs under that folder prefix and delete them.

        For single-file deletion, ``filename`` is provided directly.
        For assistant-level deletion (all files), lists source blobs from the
        standard container only (the only container whose files have KS images).

        Args:
            assistant_id: Assistant ID
            owner_id: Owner ID
            filename: If provided, only delete images from this source file.
                      If None, delete ALL images for the assistant/owner.

        Returns:
            Number of knowledge store blobs deleted.
        """
        if not self.config.enable_vision_indexing:
            return 0

        deleted = 0
        try:
            ks_container = self.blob_service_client.get_container_client(
                self.config.image_projection_container
            )

            # Build list of KS folder prefixes to delete
            if filename:
                # Single file — compute folder deterministically
                ks_folder_prefixes = [self._compute_ks_folder_name(owner_id, assistant_id, filename)]
            else:
                # All files for this assistant — list source blobs from the standard container only
                source_prefix = f"{owner_id}/{assistant_id}/"
                ks_folder_prefixes = []
                for blob in self.container_client.list_blobs(name_starts_with=source_prefix):
                    blob_filename = blob.name.split("/", 2)[-1] if "/" in blob.name else blob.name
                    ks_folder_prefixes.append(
                        self._compute_ks_folder_name(owner_id, assistant_id, blob_filename)
                    )

            logger.info(f"KS cleanup: {len(ks_folder_prefixes)} folder(s) to delete for assistant={assistant_id}")

            if not ks_folder_prefixes:
                return 0

            # Collect all blob names across all prefixes, then batch delete (256 per request)
            all_blob_names = []
            for prefix in ks_folder_prefixes:
                try:
                    names = [b.name for b in ks_container.list_blobs(name_starts_with=f"{prefix}/")]
                    all_blob_names.extend(names)
                    logger.info(f"KS cleanup: listed {len(names)} blobs for prefix '{prefix}/'")
                except Exception as e:
                    logger.warning(f"Failed to list KS blobs with prefix {prefix}: {e}")

            for i in range(0, len(all_blob_names), 256):
                batch = all_blob_names[i:i + 256]
                try:
                    ks_container.delete_blobs(*batch)
                    deleted += len(batch)
                except Exception as e:
                    logger.warning(f"Batch delete failed, falling back to individual deletes: {e}")
                    for name in batch:
                        try:
                            ks_container.delete_blob(name)
                            deleted += 1
                        except Exception as e2:
                            logger.warning(f"Failed to delete KS blob {name}: {e2}")

            logger.info(
                f"Deleted {deleted} knowledge store images for "
                f"assistant={assistant_id}, file={filename or 'ALL'}"
            )
        except Exception as e:
            logger.warning(f"Failed to clean up knowledge store images: {e}")
        return deleted

    # Maximum number of chunks we will attempt to directly delete from the child index.
    _MAX_DIRECT_DELETE_CHUNKS = 30_000

    async def _fetch_child_chunk_ids(
        self, child_client: SearchClient, child_filter: str
    ) -> list[dict] | None:
        """
        Stream ALL child chunk IDs matching child_filter and return them
        as delete-ready dicts, or ``None`` if the count exceeds _MAX_DIRECT_DELETE_CHUNKS.

        Uses the SDK's built-in 'AsyncSearchItemPaged' continuation-token
        iteration - no manual '$skip' arithmetic needed (and avoids the
        Azure Search hard cap of '$skip' <= 100000).
        """
        all_ids: list[dict] = []
        results = await child_client.search(
            search_text=None,
            filter=child_filter,
            select=["id"],
            include_total_count=True,
        )
        
        # Try to get the total count if available
        try:
            total_count = await results.get_count()
            logger.info(f"Azure Search reports {total_count} total chunks matching filter")
        except Exception:
            total_count = None
        
        async for result in results:
            all_ids.append({"id": result["id"]})
            if len(all_ids) > self._MAX_DIRECT_DELETE_CHUNKS:
                logger.warning(
                    f"Child chunk count exceeds {self._MAX_DIRECT_DELETE_CHUNKS:,}; "
                    "skipping direct index deletion — indexer will clean up on next run."
                )
                return None
        
        if total_count is not None and len(all_ids) != total_count:
            logger.warning(
                f"Mismatch: Fetched {len(all_ids)} chunk IDs but Azure reported {total_count} total. "
                "Some chunks may have been missed due to pagination or timing issues."
            )
        
        logger.info(f"Fetched {len(all_ids)} child chunk IDs for deletion")
        return all_ids

    async def _delete_documents_from_index(self, owner_id: str, assistant_id: str, filename: str) -> None:
        """
        Directly remove a file's documents from both the parent and child indexes.

        For files with extreme chunk counts this
        method skips child deletion and falls back to eventual consistency via
        the indexer's next scheduled run. 

        Steps:
          1. Compute parent document key (base64 of the full blob URI) - no I/O.
          2. Concurrently:
             a. Stream all child chunk IDs via SDK continuation-token pagination.
             b. Delete the parent document from the parent index.
          3. Bulk-delete child documents in parallel batches.

        Exceptions are logged as warnings and never raised - the indexer will
        catch any stale documents on its next scheduled run.
        """
        parent_key = self._compute_ks_folder_name(owner_id, assistant_id, filename)
        child_index_name = f"{self.config.index_name}-pages"
        credential = DefaultAzureCredential()

        parent_client = None
        child_client = None
        try:
            parent_client = SearchClient(
                endpoint=self.config.search_endpoint,
                index_name=self.config.index_name,
                credential=self._async_search_credential,
            )
            child_client = SearchClient(
                endpoint=self.config.search_endpoint,
                index_name=child_index_name,
                credential=self._async_search_credential,
            )

            child_filter = (
                f"text_parent_key eq '{parent_key}' or "
                f"image_parent_key eq '{parent_key}'"
            )

            # Fire off child-ID stream and parent delete concurrently.
            # delete_documents is idempotent.
            chunk_ids, parent_results = await asyncio.gather(
                self._fetch_child_chunk_ids(child_client, child_filter),
                parent_client.delete_documents(documents=[{"id": parent_key}]),
            )

            # Log parent outcome
            if parent_results and not parent_results[0].succeeded:
                logger.warning(
                    f"Failed to delete parent document for {filename} "
                    f"from index '{self.config.index_name}'"
                )
            else:
                logger.info(
                    f"Deleted parent document for {filename} "
                    f"from index '{self.config.index_name}'"
                )

            # chunk_ids is None when the count exceeded _MAX_DIRECT_DELETE_CHUNKS;
            if chunk_ids is None:
                return

            if not chunk_ids:
                logger.info(
                    f"No child chunks found in '{child_index_name}' for {filename} "
                    "(may not have been indexed yet)"
                )
                return

            # Bulk-delete child chunks in parallel batches of 1000 (Azure hard
            # limit per request).
            _BATCH = 1000
            _MAX_CONCURRENT = 3
            semaphore = asyncio.Semaphore(_MAX_CONCURRENT)

            async def _delete_batch(batch: list[dict]) -> int:
                async with semaphore:
                    results = await child_client.delete_documents(documents=batch)
                    return sum(1 for r in results if not r.succeeded)

            batches = [chunk_ids[i : i + _BATCH] for i in range(0, len(chunk_ids), _BATCH)]
            failed_counts = await asyncio.gather(*[_delete_batch(b) for b in batches])
            total_failed = sum(failed_counts)

            if total_failed:
                logger.warning(
                    f"Failed to delete {total_failed}/{len(chunk_ids)} child chunks "
                    f"for {filename} from index '{child_index_name}'"
                )
            else:
                logger.info(
                    f"Deleted {len(chunk_ids)} child chunks for {filename} "
                    f"from index '{child_index_name}'"
                )

        except Exception as e:
            logger.warning(
                f"Direct index deletion failed for {filename}: {e}. "
                "Document will be removed on next indexer run."
            )
        finally:
            if parent_client:
                await parent_client.close()
            if child_client:
                await child_client.close()

    async def _reconciliation_loop(self, interval_seconds: int = 43200) -> None:
        """
        Background loop that runs every ``interval_seconds`` (default 12 hours).
        Calls ``reconcile_orphaned_index_docs()`` and logs a summary.
        Exceptions are caught and logged so the loop never dies silently.
        """
        while True:
            await asyncio.sleep(interval_seconds)
            try:
                result = await self.reconcile_orphaned_index_docs()
                if result["orphans_found"] > 0:
                    logger.info(
                        f"Reconciliation: found {result['orphans_found']} orphaned parent doc(s), "
                        f"cleaned {result['cleaned']} (errors: {result['errors']})"
                    )
                else:
                    logger.debug("Reconciliation: no orphaned push-indexed docs found")
            except Exception as e:
                logger.error(f"Reconciliation loop error: {e}")

    async def reconcile_orphaned_index_docs(self) -> dict:
        """
        Scan all push-indexed parent documents (``has_images eq true``) and
        remove any whose backing blob no longer exists in storage.

        This handles blobs deleted outside the API that bypass ``delete_file()``

        Strategy:
        1. Page through parent index filtered to ``has_images eq true``.
           These are exclusively push-indexed PDFs — a small subset of all docs.
        2. Collect all docs, then process concurrently (semaphore-limited to
           avoid Azure AI Search 429s).
        3. Per doc: check blob exists, verify orphaned child chunks, then
           call ``_delete_documents_from_index()`` — already idempotent.

        Returns:
            dict with keys: orphans_found (int), cleaned (int), errors (int)
        """
        # Semaphore keeps concurrent Azure Search + Blob calls well under the
        # throttling threshold.
        _MAX_CONCURRENT = 3
        semaphore = asyncio.Semaphore(_MAX_CONCURRENT)

        parent_search_client = None
        child_search_client = None
        docs = []
        try:
            parent_search_client = SearchClient(
                endpoint=self.config.search_endpoint,
                index_name=self.config.index_name,
                credential=self._async_search_credential,
            )
            child_search_client = SearchClient(
                endpoint=self.config.search_endpoint,
                index_name=f"{self.config.index_name}-pages",
                credential=self._async_search_credential,
            )

            # Collect ALL push-indexed parent docs first, then process in parallel.
            results = await parent_search_client.search(
                search_text=None,
                filter="has_images eq true",
                select=["id", "owner_id", "assistant_id", "metadata_storage_name"],
                top=1000,
            )
            async for doc in results:
                docs.append(dict(doc))

        except Exception as e:
            logger.error(f"reconcile_orphaned_index_docs failed fetching docs: {e}")
            if parent_search_client:
                await parent_search_client.close()
            if child_search_client:
                await child_search_client.close()
            return {"orphans_found": 0, "cleaned": 0, "errors": 1}

        logger.info(f"Reconciliation: checking {len(docs)} push-indexed parent doc(s)")

        # Per-doc result accumulator — avoids shared mutable counters across coroutines.
        async def _process_doc(doc: dict) -> tuple[int, int, int]:
            """Returns (orphans_found, cleaned, errors) for a single doc."""
            async with semaphore:
                doc_id = doc.get("id", "")
                owner_id = doc.get("owner_id", "")
                assistant_id = doc.get("assistant_id", "")
                filename = doc.get("metadata_storage_name", "")

                if not all([doc_id, owner_id, assistant_id, filename]):
                    logger.warning(
                        f"Reconciliation: skipping doc with missing fields: {doc_id}"
                    )
                    return 0, 0, 0

                blob_path = self._decode_parent_key_to_blob_path(
                    doc_id, self.config.container_name
                )
                if not blob_path:
                    logger.warning(
                        f"Reconciliation: could not decode blob path from key {doc_id!r}, skipping"
                    )
                    return 0, 0, 1

                # Sanity-check: the decoded filename should match what the
                # index stores in metadata_storage_name.
                decoded_filename = blob_path.rsplit("/", 1)[-1]
                if decoded_filename != filename:
                    logger.error(
                        f"Reconciliation: filename mismatch for doc {doc_id!r} — "
                        f"decoded {decoded_filename!r} vs index {filename!r}. "
                        f"Skipping to avoid incorrect deletion."
                    )
                    return 0, 0, 1

                blob_client = self.async_container_client.get_blob_client(blob_path)
                try:
                    blob_exists = await blob_client.exists()
                except Exception as e:
                    logger.warning(
                        f"Reconciliation: blob existence check failed for {blob_path}: {e}"
                    )
                    return 0, 0, 1

                if blob_exists:
                    return 0, 0, 0  # Blob is present - nothing to do

                # Blob is gone. Verify child index has at least 1 orphaned chunk.
                child_count = 0
                try:
                    child_filter = (
                        f"text_parent_key eq '{doc_id}' or "
                        f"image_parent_key eq '{doc_id}'"
                    )
                    child_results = await child_search_client.search(
                        search_text=None,
                        filter=child_filter,
                        select=["id"],
                        top=1,
                    )
                    async for _ in child_results:
                        child_count += 1
                        break  # Only need 1 hit
                except Exception as e:
                    logger.warning(
                        f"Reconciliation: child check failed for {filename} ({doc_id}): {e}"
                    )
                    # Proceed with cleanup anyway

                logger.info(
                    f"Reconciliation: orphaned doc detected - blob gone, "
                    f"child_chunks={'≥1' if child_count else '0'}: "
                    f"{owner_id}/{assistant_id}/{filename}"
                )

                # Derive the relative filename (e.g. "upload/report.pdf") from the
                # decoded blob_path. The decoded path MUST start with
                # "{owner_id}/{assistant_id}/"
                expected_prefix = f"{owner_id}/{assistant_id}/"
                if not blob_path.startswith(expected_prefix):
                    logger.error(
                        f"Reconciliation: decoded blob_path {blob_path!r} does not start "
                        f"with expected prefix {expected_prefix!r} for doc {doc_id!r} — "
                        f"skipping to avoid incorrect deletion"
                    )
                    return 0, 0, 1
                relative_filename = blob_path[len(expected_prefix):]

                try:
                    await self._delete_documents_from_index(owner_id, assistant_id, relative_filename)
                    return 1, 1, 0
                except Exception as e:
                    logger.error(f"Reconciliation: cleanup failed for {filename}: {e}")
                    return 1, 0, 1

        try:
            task_results = await asyncio.gather(
                *[_process_doc(doc) for doc in docs], return_exceptions=True
            )
        finally:
            if parent_search_client:
                await parent_search_client.close()
            if child_search_client:
                await child_search_client.close()

        orphans_found = cleaned = errors = 0
        for r in task_results:
            if isinstance(r, BaseException):
                logger.error(f"Reconciliation task raised: {r}")
                errors += 1
            else:
                o, c, e = r
                orphans_found += o
                cleaned += c
                errors += e

        return {"orphans_found": orphans_found, "cleaned": cleaned, "errors": errors}

    async def delete_file(
        self,
        assistant_id: str,
        owner_id: str,
            filename: str,
            run_indexer: bool = True
    ) -> dict:
        """
        Delete a file from storage.
        
        Args:
            assistant_id: Assistant ID
            owner_id: Owner ID
            filename: File name
            run_indexer: Whether to trigger indexer after deletion (default: True)
        
        Returns:
            Result dict with status
        """
        # Validate inputs
        self._validate_assistant_id(assistant_id)
        self._validate_owner_id(owner_id)
        self._validate_filename(filename, skip_extension_check=True)
        
        # Construct blob path
        file_blob_path = f"{owner_id}/{assistant_id}/{filename}"
        blob_client = self.async_container_client.get_blob_client(file_blob_path)

        try:
            # Check if blob exists
            if await blob_client.exists():
                # Delete knowledge store images for this file BEFORE deleting source blob
                # (index still has content_path values we can query)
                ks_deleted = await self._delete_knowledge_store_images(
                    assistant_id, owner_id, filename
                )
                if ks_deleted:
                    logger.info(f"Cleaned up {ks_deleted} knowledge store images for {filename}")

                # Delete the blob from storage
                await blob_client.delete_blob()

                # Directly delete the file's documents from both indexes.
                await self._delete_documents_from_index(owner_id, assistant_id, filename)
                await asyncio.sleep(3)
                await self._delete_documents_from_index(owner_id, assistant_id, filename)

                # Also trigger the indexer as a cleanup,
                # so any edge-cases are handled on the next scheduled run.  
                if run_indexer:
                    self._run_both_indexers()

                logger.info(f"Deleted file: {filename}")
                return {"status": "deleted", "filename": filename}
            else:
                # Blob doesn't exist
                return {"status": "not_found", "filename": filename}

        except Exception as e:
            logger.error(f"Failed to delete file: {str(e)}")
            return {"status": "failed", "filename": filename, "reason": str(e)}

    async def delete_assistant_files(
        self,
        assistant_id: str,
        owner_id: str
    ) -> dict:
        """
        Delete all files for an assistant.
        
        Args:
            assistant_id: Assistant ID
            owner_id: Owner ID
        
        Returns:
            Result dict with status and count
        """
        # Validate IDs
        self._validate_assistant_id(assistant_id)
        self._validate_owner_id(owner_id)
        
        try:
            # Delete knowledge store images for ALL files BEFORE deleting source blobs
            # (index still has content_path values we can query)
            ks_deleted = await self._delete_knowledge_store_images(
                assistant_id, owner_id
            )
            if ks_deleted:
                logger.info(f"Cleaned up {ks_deleted} knowledge store images for assistant {assistant_id}")

            # Get all blobs for this assistant
            prefix = f"{owner_id}/{assistant_id}/"
            delete_count = 0
            for blob in self.container_client.list_blobs(name_starts_with=prefix):
                self.container_client.delete_blob(blob.name)
                delete_count += 1
            
            # Trigger both indexers to update search index
            # This removes index entries for deleted files
            self._run_both_indexers()
            
            logger.info(f"Deleted {delete_count} files for assistant {assistant_id}")
            return {"status": "success", "deleted_count": delete_count}
            
        except Exception as e:
            logger.error(f"Failed to delete assistant files: {str(e)}")
            return {"status": "failed", "reason": str(e)}
    
    def _get_oauth_token_via_msal(self, client_id: str = None, authority: str = None) -> str:
        """
        Retrieve OAuth token using MSAL interactive authentication.
        
        This method prompts the user to authenticate interactively and returns
        an OAuth token valid for Microsoft Graph API access.
        
        Args:
            client_id (str, optional): Azure AD application client ID. 
                If not provided, uses self.config.MSAL_CLIENT_ID
            authority (str, optional): Azure AD authority URL
        
        Returns:
            str: OAuth bearer token
        
        Raises:
            Exception: If authentication fails or user cancels login
        
        Example:
            >>> token = service._get_oauth_token_via_msal(
            ...     client_id="123e4567-e89b-12d3-a456-426614174000",
            ...     authority="https://login.microsoftonline.com/common"
            ... )
        """
        try:
            # Use config value if client_id not provided
            if client_id is None:
                client_id = self.config.MSAL_CLIENT_ID
            
            if not client_id:
                raise ValueError("client_id must be provided either as argument or via MSAL_CLIENT_ID environment variable")
            
            # Create MSAL public client application
            app = msal.PublicClientApplication(
                client_id=client_id,
                authority=authority
            )
            
            # Request token interactively (opens browser for user login)
            # Scopes required: Site.ReadWrite.All for SharePoint access, 
            # Files.ReadWrite.All for file operations
            scopes = ["https://graph.microsoft.com/.default"]
            
            logger.info("Initiating interactive authentication via MSAL...")
            token_result = app.acquire_token_interactive(scopes=scopes)
            
            if "access_token" not in token_result:
                error_msg = token_result.get("error_description", "Unknown authentication error")
                logger.error(f"MSAL authentication failed: {error_msg}")
                raise Exception(f"Failed to obtain OAuth token: {error_msg}")
            
            logger.info("MSAL authentication successful, token obtained")
            return token_result["access_token"]
            
        except Exception as e:
            logger.error(f"MSAL token retrieval failed: {str(e)}")
            raise
    
    def _verify_sharepoint_access(self, sharepoint_site_url: str, oauth_token: str, drive_id: str) -> None:
        """
        Verify that the user has access to the provided SharePoint site and drive.
        
        Makes a test request to the SharePoint drive API to ensure:
        - The provided OAuth token is valid
        - The user has access to the specified drive
        - The SharePoint site and drive exist and are accessible
        
        Args:
            sharepoint_site_url (str): The SharePoint site URL
            oauth_token (str): OAuth bearer token
            drive_id (str): The drive ID to verify access to
        
        Returns:
            None
        
        Raises:
            PermissionError: If user does not have access to the drive
            ValueError: If the drive does not exist or URL is invalid
            Exception: If verification request fails for other reasons
        
        Example:
            >>> service._verify_sharepoint_access(
            ...     "https://contoso.sharepoint.com/sites/marketing",
            ...     "eyJ0eXAiOiJKV1QiLCJhbGc...",
            ...     "b!c123def456ghi789..."
            ... )
        """
        try:
            # Prepare request headers with OAuth token
            headers = {
                "Authorization": f"Bearer {oauth_token}",
                "Content-Type": "application/json"
            }
            
            # Test access by getting drive information
            # This endpoint requires minimal permissions and confirms drive access
            graph_base = "https://graph.microsoft.com/v1.0"
            test_url = f"{graph_base}/drives/{drive_id}"
            
            logger.info(f"Verifying access to SharePoint drive: {drive_id}")
            response = requests.get(test_url, headers=headers, timeout=10)
            
            if response.status_code == 401:
                logger.error(f"Authentication failed: Invalid or expired token for {sharepoint_site_url}")
                raise PermissionError(
                    f"Invalid or expired OAuth token. Please re-authenticate to access {sharepoint_site_url}"
                )
            elif response.status_code == 403:
                logger.error(f"Access denied to SharePoint drive {drive_id} at {sharepoint_site_url}")
                raise PermissionError(
                    f"You do not have permission to access drive {drive_id} at {sharepoint_site_url}. "
                    f"Please verify the SharePoint site URL and drive ID, and ensure your account has access."
                )
            elif response.status_code == 404:
                logger.error(f"SharePoint drive not found: {drive_id}")
                raise ValueError(
                    f"Drive {drive_id} not found at {sharepoint_site_url}. "
                    f"Please verify the drive ID is correct."
                )
            elif response.status_code != 200:
                logger.error(f"Unexpected response {response.status_code} verifying drive access: {response.text}")
                raise Exception(
                    f"Failed to verify drive access. HTTP {response.status_code}: {response.text}"
                )
            
            # Parse response to get drive info
            drive_info = response.json()
            drive_name = drive_info.get("name", "Unknown")
            logger.info(f"Successfully verified access to drive: {drive_name} ({drive_id})")
            
        except requests.RequestException as e:
            logger.error(f"Network error during access verification: {str(e)}")
            raise Exception(f"Failed to verify SharePoint access: {str(e)}")
    
    async def upload_files_from_sharepoint_url(
        self,
        sharepoint_site_url: str,
        assistant_id: str,
        owner_id: str,
        drive_id: Optional[str] = None,
        drive_ids: Optional[List[str]] = None,
        drive_name: Optional[str] = None,
        drive_names: Optional[List[str]] = None,
        oauth_token: Optional[str] = None,
        file_filter: Optional[callable] = None,
        msal_client_id: Optional[str] = None,
        msal_authority: Optional[str] = None
    ) -> list:
        """
        Fetch all files from one or more SharePoint drives and upload them to blob storage using existing pipeline.
        
        FEATURE OVERVIEW:
        This method enables seamless integration with SharePoint, allowing automatic discovery and
        upload of documents from SharePoint libraries (drives) into the assistant's knowledge base.
        All files inherit the metadata isolation (assistant_id, owner_id) and are automatically
        indexed via the existing AI Search pipeline.
        
        MULTI-DRIVE SUPPORT:
        - Upload from single drive (by ID or name)
        - Upload from multiple drives (by IDs or names)
        - Auto-discover and use default drive
        - Mix and match discovery strategies
        
        DESIGN: Minimal code footprint by reusing existing infrastructure:
        - SharePoint API: Uses existing Sharepoint class for file discovery/download
        - Upload Pipeline: Delegates to existing upload_files() method
        - Blob Storage: Files stored in same container (owner_id/assistant_id/ organization)
        - Indexing: Same automatic indexer triggers after upload
        
        WORKFLOW:
        1. Retrieve OAuth token (auto via MSAL or use provided token)
        2. Auto-discover drive IDs if needed (from URL, names, or default)
        3. Verify user has access to each SharePoint drive
        4. For each drive:
           a. Fetch delta feed to discover files
           b. Filter out folders and deleted items (optionally filter by name/type)
           c. Download file content from SharePoint
           d. Wrap file bytes as UploadFile objects (in-memory)
        5. Call existing upload_files() to handle blob storage + indexing
        6. Return aggregated upload results with status for each file
        
        Args:
            sharepoint_site_url (str):
                The SharePoint site URL (e.g., https://contoso.sharepoint.com/sites/marketing)
                Used for drive discovery and access verification.
            
            assistant_id (str):
                Assistant identifier for metadata tagging. All uploaded files will be tagged
                with this ID, enabling isolation and filtering in subsequent searches.
                Format: alphanumeric, 1-100 chars (validated by _validate_assistant_id)
            
            owner_id (str):
                Owner identifier for metadata tagging. Enables multi-tenant isolation.
                Format: alphanumeric, 1-100 chars (validated by _validate_owner_id)
            
            drive_id (str, optional):
                Single SharePoint drive/library ID (e.g., "b!c123def456ghi789...")
                If provided, only this drive is used (highest priority).
            
            drive_ids (List[str], optional):
                Multiple drive IDs to upload from. All files from all drives are uploaded.
                Example: ["b!abc123...", "b!def456...", "b!ghi789..."]
            
            drive_name (str, optional):
                Single drive name to look up (e.g., "Documents", "Policies")
                Case-insensitive. Requires site URL to discover drive ID.
            
            drive_names (List[str], optional):
                Multiple drive names to upload from.
                Example: ["Policies", "Templates", "Archives"]
            
            oauth_token (str, optional):
                OAuth bearer token for Microsoft Graph API access. If provided, this token is used.
                If not provided and msal_client_id is set, token will be auto-retrieved via MSAL
                using interactive authentication. Token is passed to SharePoint connector but NOT 
                stored in this service. Format: "Bearer <token>" or just "<token>"
            
            file_filter (callable, optional):
                Optional callable to filter files before upload. Receives each SharePoint item
                (dict with 'id', 'name', 'deleted', 'folder' keys) and should return True to
                include or False to skip.
                
                Example: 
                    def pdf_only(item):
                        return item.get("name", "").endswith(".pdf")
                    
                    results = await service.upload_files_from_sharepoint_url(
                        ..., 
                        file_filter=pdf_only
                    )
            
            msal_client_id (str, optional):
                Azure AD application client ID for MSAL authentication. If provided and oauth_token
                is None, will prompt user for interactive authentication to retrieve token.
                Requires msal_authority to also be set.
            
            msal_authority (str, optional):
                Azure AD authority URL for MSAL (e.g., "https://login.microsoftonline.com/common")
                Only used if msal_client_id is provided.
                
                Default (None): All files are included except folders and deleted items.
        
        Returns:
            list: List of result dicts. First item is always a summary dict with keys:
                - status: "summary"
                - drives_requested: Total drives requested
                - drives_accessible: Number of drives user has access to
                - drives_processed: Number successfully processed
                - drives_failed: Number that failed during processing
                - drives_inaccessible: Number user cannot access
                - files_uploaded: Count of successfully uploaded files
                - files_failed: Count of failed file uploads
                - accessible_drive_ids: List of accessible drive IDs
                - inaccessible_drives: (Optional) List of dicts with drive_id and reason
                - failed_drive_processing: (Optional) List of dicts for processing failures
                
                Remaining items are per-file upload results:
                - filename (str): Name of the file
                - status (str): "uploaded" if successful, "failed" otherwise
                - size_bytes (int): File size (if uploaded)
                - time (str): Upload duration in seconds (if uploaded)
                - reason (str): Error message (if failed)
                - assistant_id (str): The assistant ID (if uploaded)
        
        Raises:
            ValueError: If assistant_id or owner_id fail validation
            PermissionError: If user has no access to ANY of the requested drives
            Exception: If token retrieval fails or other unexpected errors occur
        
        ERROR HANDLING:
        - **Partial access:** If user lacks access to some drives, accessible drives are processed
        - **Access verification:** Each drive verified individually; inaccessible drives are skipped with warnings
        - **Folders and deleted items:** Automatically skipped
        - **Failed downloads:** Logged and skipped; other files continue processing
        - **Failed uploads:** Recorded in results; other files continue
        - **Indexer failures:** Logged as warnings; files remain uploaded
        - **No accessible drives:** Raises PermissionError with details about all inaccessible drives
        - If indexer fails, upload is still marked successful and indexer runs on schedule
        
        EXAMPLE USAGE:
        
        # Option 1: Single drive by ID (most explicit)
        results = await service.upload_files_from_sharepoint_url(
            sharepoint_site_url="https://contoso.sharepoint.com/sites/hr",
            assistant_id="asst-001",
            owner_id="hr-team",
            drive_id="b!c123def456...",
            msal_client_id="123e4567-e89b-12d3-a456-426614174000",
            msal_authority="https://login.microsoftonline.com/common"
        )
        
        # Option 2: Multiple drives by ID
        results = await service.upload_files_from_sharepoint_url(
            sharepoint_site_url="https://contoso.sharepoint.com/sites/hr",
            assistant_id="asst-001",
            owner_id="hr-team",
            drive_ids=["b!abc123...", "b!def456...", "b!ghi789..."],
            oauth_token="eyJ0eXAiOiJKV1QiLCJhbGc..."
        )
        
        # Option 3: Single drive by name (auto-discovers ID)
        results = await service.upload_files_from_sharepoint_url(
            sharepoint_site_url="https://contoso.sharepoint.com/sites/hr",
            assistant_id="asst-001",
            owner_id="hr-team",
            drive_name="Policies",
            msal_client_id="123e4567-e89b-12d3-a456-426614174000",
            msal_authority="https://login.microsoftonline.com/common"
        )
        
        # Option 4: Multiple drives by name (auto-discovers IDs)
        results = await service.upload_files_from_sharepoint_url(
            sharepoint_site_url="https://contoso.sharepoint.com/sites/hr",
            assistant_id="asst-001",
            owner_id="hr-team",
            drive_names=["Policies", "Templates", "Archives"],
            msal_client_id="123e4567-e89b-12d3-a456-426614174000",
            msal_authority="https://login.microsoftonline.com/common"
        )
        
        # Option 5: Auto-use default drive (simplest)
        results = await service.upload_files_from_sharepoint_url(
            sharepoint_site_url="https://contoso.sharepoint.com/sites/hr",
            assistant_id="asst-001",
            owner_id="hr-team",
            # No drive specified = uses site's default library
            msal_client_id="123e4567-e89b-12d3-a456-426614174000",
            msal_authority="https://login.microsoftonline.com/common"
        )
        
        # Option 6: Advanced with file filtering
        def doc_filter(item):
            name = item.get("name", "").lower()
            return name.endswith((".docx", ".pdf", ".doc"))
        
        results = await service.upload_files_from_sharepoint_url(
            sharepoint_site_url="https://contoso.sharepoint.com/sites/hr",
            assistant_id="asst-001",
            owner_id="hr-team",
            drive_names=["Policies", "Templates"],
            file_filter=doc_filter,  # Only Word docs and PDFs
            msal_client_id="123e4567-e89b-12d3-a456-426614174000",
            msal_authority="https://login.microsoftonline.com/common"
        )
        
        # Option 7: Handle partial access gracefully
        results = await service.upload_files_from_sharepoint_url(
            sharepoint_site_url="https://contoso.sharepoint.com/sites/hr",
            assistant_id="asst-001",
            owner_id="hr-team",
            drive_names=["Policies", "Templates", "Confidential"],  # User may not have access to all
            msal_client_id="123e4567-e89b-12d3-a456-426614174000",
            msal_authority="https://login.microsoftonline.com/common"
        )
        
        # Check results summary (first item)
        summary = results[0]
        if summary["status"] == "summary":
            print(f"Processed {summary['drives_accessible']}/{summary['drives_requested']} drives")
            print(f"Uploaded {summary['files_uploaded']} files")
            
            if summary.get("inaccessible_drives"):
                print("Warning: Could not access:")
                for drive in summary["inaccessible_drives"]:
                    print(f"  - {drive['drive_id']}: {drive['reason']}")
            
            # Continue with file results (skip summary at index 0)
            for file_result in results[1:]:
                if file_result["status"] == "uploaded":
                    print(f"✓ {file_result['filename']}")
                else:
                    print(f"✗ {file_result['filename']}: {file_result.get('reason')}")
        
        METADATA & ISOLATION:
        All files uploaded via this method inherit:
        - owner_id metadata: Enables multi-workspace isolation
        - assistant_id metadata: Enables per-assistant isolation
        
        These metadata fields are automatically indexed and used for filtering,
        ensuring that searches only return files scoped to the correct owner/assistant.
        
        INTEGRATION WITH EXISTING PIPELINE:
        This method is a thin wrapper that:
        1. Automatically retrieves OAuth token if needed
        2. Verifies user has access to the SharePoint site
        3. Converts SharePoint items to in-memory UploadFile objects
        4. Calls the existing upload_files() method
        5. Returns results unchanged
        
        Benefits:
        - All validation, error handling, concurrency limits apply
        - AI Search indexer triggers automatically (same as regular uploads)
        - Retries and timeouts use existing configurations
        - No new blob storage or search infrastructure needed
        - Access verification prevents useless processing on permission errors
        """
        
        # Retrieve OAuth token if not provided
        if not oauth_token:
            # Use config value as fallback for msal_client_id
            effective_client_id = msal_client_id or self.config.MSAL_CLIENT_ID
            
            if not effective_client_id or not msal_authority:
                raise ValueError(
                    "Either provide oauth_token directly, or provide both msal_client_id and "
                    "msal_authority for automatic token retrieval via interactive authentication. "
                    "Alternatively, set MSAL_CLIENT_ID environment variable."
                )
            oauth_token = self._get_oauth_token_via_msal(effective_client_id, msal_authority)
            logger.info("Successfully retrieved OAuth token via MSAL interactive authentication")

        # In case OAuth fails using MSAL, get the token using DefaultAzureCredential
        # if not oauth_token:
        #     try:
        #         # Create credential (tries multiple auth methods automatically)
        #         credential = DefaultAzureCredential()

        #         # Get token for Microsoft Graph
        #         token_response = credential.get_token("https://graph.microsoft.com/.default")
        #         oauth_token = token_response.token
        #     except Exception as e:
        #         logger.warning(f"Failed to retrieve OAuth token using DefaultAzureCredential: {e}")
        
        # Prepare SharePoint config (reuse blob connection/container from our config)
        sp_config = SharepointConfig(
            graph_base="https://graph.microsoft.com/v1.0",
            blob_conn_str=self.config.blob_connection_string,
            blob_container=self.config.container_name,
            search_service_name=None,
            search_api_key="",  # Not needed for file discovery/download
            search_index_name=None,
            indexer_name=None,
            data_source_name=None,
            skillset_name=None,
            openai_endpoint=None,
            openai_api_key=None,
            openai_embedding_deployment=None
        )
        sp = Sharepoint(sp_config)
        sp.set_bearer_token(oauth_token)
        
        # === DRIVE SELECTION LOGIC ===
        # Priority: drive_id > drive_ids > drive_name > drive_names > default
        
        target_drive_ids = []
        
        if drive_id:
            # Single drive ID provided (backward compatible)
            target_drive_ids = [drive_id]
            logger.info(f"Using provided drive_id: {drive_id}")
            
        elif drive_ids:
            # Multiple drive IDs provided
            target_drive_ids = drive_ids
            logger.info(f"Using {len(drive_ids)} provided drive_ids")
            
        elif drive_name or drive_names:
            # Drive name(s) provided - need to discover IDs
            logger.info(f"Discovering drive IDs from site URL: {sharepoint_site_url}")
            
            # Step 1: Get site ID from URL
            site_id = sp.get_site_id_from_url(sharepoint_site_url)
            logger.info(f"Resolved site ID: {site_id}")
            
            # Step 2: Look up drive(s) by name
            names_to_find = [drive_name] if drive_name else drive_names
            
            for name in names_to_find:
                found_drive_id = sp.get_drive_id_by_name(site_id, name)
                if not found_drive_id:
                    # Drive not found - list available drives for helpful error
                    available = sp.list_site_drives(site_id)
                    available_names = [d.get('name') for d in available]
                    raise ValueError(
                        f"Drive '{name}' not found. Available drives: {available_names}"
                    )
                target_drive_ids.append(found_drive_id)
                logger.info(f"Found drive '{name}': {found_drive_id}")
        
        else:
            # No drive specified - use default
            logger.info(f"No drive specified, discovering default drive from: {sharepoint_site_url}")
            
            site_id = sp.get_site_id_from_url(sharepoint_site_url)
            logger.info(f"Resolved site ID: {site_id}")
            
            default_drive_id = sp.get_default_drive_id(site_id)
            target_drive_ids = [default_drive_id]
            logger.info(f"Using default drive: {default_drive_id}")
        
        # === VERIFY ACCESS TO ALL DRIVES ===
        # Check each drive individually, skip inaccessible ones instead of failing entirely
        logger.info(f"Verifying access to {len(target_drive_ids)} drive(s)...")
        
        accessible_drive_ids = []
        inaccessible_drives = []
        
        for idx, target_drive_id in enumerate(target_drive_ids, 1):
            logger.info(f"Verifying drive {idx}/{len(target_drive_ids)}: {target_drive_id}")
            try:
                self._verify_sharepoint_access(sharepoint_site_url, oauth_token, target_drive_id)
                accessible_drive_ids.append(target_drive_id)
                logger.info(f"✓ Drive {idx}/{len(target_drive_ids)} accessible: {target_drive_id}")
            except (PermissionError, ValueError) as e:
                # User doesn't have access to this drive - skip it
                logger.warning(f"✗ Drive {idx}/{len(target_drive_ids)} inaccessible: {target_drive_id} - {e}")
                inaccessible_drives.append({
                    "drive_id": target_drive_id,
                    "reason": str(e)
                })
                continue
            except Exception as e:
                # Other unexpected error - log and skip
                logger.error(f"✗ Drive {idx}/{len(target_drive_ids)} verification failed: {target_drive_id} - {e}")
                inaccessible_drives.append({
                    "drive_id": target_drive_id,
                    "reason": f"Verification error: {str(e)}"
                })
                continue
        
        # Check if we have any accessible drives
        if not accessible_drive_ids:
            error_msg = f"No accessible drives found. "
            if inaccessible_drives:
                error_msg += f"All {len(inaccessible_drives)} drive(s) were inaccessible: "
                error_msg += "; ".join([f"{d['drive_id']}: {d['reason']}" for d in inaccessible_drives])
            raise PermissionError(error_msg)
        
        # Log summary
        logger.info(
            f"Access verification complete: {len(accessible_drive_ids)}/{len(target_drive_ids)} "
            f"drive(s) accessible"
        )
        if inaccessible_drives:
            logger.warning(
                f"Skipping {len(inaccessible_drives)} inaccessible drive(s): "
                f"{[d['drive_id'] for d in inaccessible_drives]}"
            )
        
        # === FETCH AND UPLOAD FILES FROM ACCESSIBLE DRIVES ===
        all_files_to_upload = []
        drive_processing_summary = []
        
        for drive_idx, target_drive_id in enumerate(accessible_drive_ids, 1):
            logger.info(f"Processing drive {drive_idx}/{len(accessible_drive_ids)}: {target_drive_id}")
            
            try:
                # Fetch files from this drive
                delta_result = sp.delta_drive(target_drive_id)
                items = delta_result.get("items", [])
                logger.info(f"Drive {drive_idx}: Found {len(items)} items")
                
                files_from_this_drive = 0
                
                # Process each item
                for item in items:
                    # Skip folders and deleted items
                    if item.get("deleted") or item.get("folder"):
                        continue
                    
                    # Apply optional file filter
                    if file_filter and not file_filter(item):
                        continue
                    
                    # Download file content
                    name = item.get("name", "unknown")
                    try:
                        file_bytes = sp.download_item_content(target_drive_id, item["id"])
                        
                        # Create wrapper class to mimic UploadFile interface
                        class FileWrapper:
                            def __init__(self, filename, file_bytes, content_type_value):
                                self.filename = filename
                                self.file = io.BytesIO(file_bytes)
                                self.content_type = content_type_value
                        
                        upload_file = FileWrapper(
                            filename=name,
                            file_bytes=file_bytes,
                            content_type_value=mimetypes.guess_type(name)[0] or "application/octet-stream"
                        )
                        all_files_to_upload.append(upload_file)
                        files_from_this_drive += 1
                        
                    except Exception as e:
                        logger.error(f"Failed to download file '{name}' from drive {target_drive_id}: {e}")
                        # Continue with other files instead of failing entirely
                        continue
                
                logger.info(f"Drive {drive_idx}: Prepared {files_from_this_drive} files for upload")
                drive_processing_summary.append({
                    "drive_id": target_drive_id,
                    "status": "success",
                    "files_prepared": files_from_this_drive
                })
                
            except Exception as e:
                # If we can't process a drive, log error and continue with others
                logger.error(f"Failed to process drive {target_drive_id}: {e}")
                drive_processing_summary.append({
                    "drive_id": target_drive_id,
                    "status": "failed",
                    "reason": str(e)
                })
                continue
        
        # === UPLOAD ALL FILES ===
        logger.info(f"Uploading {len(all_files_to_upload)} files from {len(accessible_drive_ids)} accessible drive(s)...")
        
        if not all_files_to_upload:
            logger.warning("No files to upload after filtering")
            # Return summary even if no files
            return [{
                "status": "no_files",
                "message": "No files found to upload after filtering",
                "drives_requested": len(target_drive_ids),
                "drives_accessible": len(accessible_drive_ids),
                "drives_inaccessible": len(inaccessible_drives),
                "inaccessible_drives": inaccessible_drives
            }]
        
        # Use existing upload_files logic
        results = await self.upload_files(
            files=all_files_to_upload,
            assistant_id=assistant_id,
            owner_id=owner_id
        )
        
        # Add metadata about drive processing to results
        success_count = sum(1 for r in results if r.get("status") == "uploaded")
        
        # Append summary metadata as first item in results
        summary = {
            "status": "summary",
            "drives_requested": len(target_drive_ids),
            "drives_accessible": len(accessible_drive_ids),
            "drives_processed": len([d for d in drive_processing_summary if d.get("status") == "success"]),
            "drives_failed": len([d for d in drive_processing_summary if d.get("status") == "failed"]),
            "drives_inaccessible": len(inaccessible_drives),
            "files_uploaded": success_count,
            "files_failed": len(results) - success_count,
            "accessible_drive_ids": accessible_drive_ids
        }
        
        # Include details about inaccessible drives if any
        if inaccessible_drives:
            summary["inaccessible_drives"] = inaccessible_drives
        
        # Include details about drive processing failures if any
        failed_drive_processing = [d for d in drive_processing_summary if d.get("status") == "failed"]
        if failed_drive_processing:
            summary["failed_drive_processing"] = failed_drive_processing
        
        logger.info(
            f"Upload complete: {success_count}/{len(results)} files successful "
            f"from {len(accessible_drive_ids)}/{len(target_drive_ids)} drive(s)"
        )
        
        if inaccessible_drives:
            logger.warning(
                f"Skipped {len(inaccessible_drives)} inaccessible drive(s)"
            )
        
        # Insert summary at the beginning of results
        results.insert(0, summary)
        
        return results

    # === GREETING IMAGE OPERATIONS ===

    ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg'}
    ALLOWED_IMAGE_MIME_TYPES = {
        'image/jpeg', 'image/png', 'image/gif', 'image/webp', 'image/svg+xml'
    }
    GREETING_IMAGE_MAX_SIZE_MB = 5
    GREETING_IMAGE_PREFIX = "greeting-images"

    async def upload_greeting_image(
        self,
        file: UploadFile,
        owner_id: str,
    ) -> dict:
        """
        Upload a single image for use in assistant greeting messages.

        Args:
            file: Image file to upload
            owner_id: Owner ID (validated)

        Returns:
            Dict with url path and filename

        Raises:
            ValidationError: If validation fails
        """
        self._validate_owner_id(owner_id)

        if not file.filename:
            raise ValidationError("filename is required")

        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in self.ALLOWED_IMAGE_EXTENSIONS:
            raise ValidationError(
                f"File extension '{ext}' not allowed. "
                f"Allowed: {', '.join(sorted(self.ALLOWED_IMAGE_EXTENSIONS))}"
            )

        if not file.content_type or file.content_type not in self.ALLOWED_IMAGE_MIME_TYPES:
            raise ValidationError(
                f"Content type '{file.content_type}' not allowed. Must be an image."
            )

        # Read content to check size
        content = await file.read()
        max_bytes = self.GREETING_IMAGE_MAX_SIZE_MB * 1024 * 1024
        if len(content) > max_bytes:
            raise ValidationError(
                f"Image size {len(content) / 1024 / 1024:.1f}MB exceeds "
                f"maximum {self.GREETING_IMAGE_MAX_SIZE_MB}MB"
            )

        # Generate a unique filename to prevent collisions/overwrites
        safe_name = re.sub(r'[^a-zA-Z0-9._-]', '_', file.filename)
        unique_name = f"{uuid.uuid4().hex}_{safe_name}"
        blob_path = f"{self.GREETING_IMAGE_PREFIX}/{owner_id}/{unique_name}"

        blob_client = self.container_client.get_blob_client(blob_path)
        content_type = file.content_type or "application/octet-stream"
        content_settings = ContentSettings(content_type=content_type)

        await asyncio.to_thread(
            lambda: blob_client.upload_blob(
                content,
                overwrite=True,
                metadata={
                    "owner_id": owner_id,
                    "purpose": "greeting-image",
                    "AzureSearch_Skip": "true",
                },
                content_settings=content_settings,
            )
        )

        url_path = f"/registry/greeting-images/{owner_id}/{unique_name}"
        logger.info(f"Uploaded greeting image: {unique_name} ({len(content)} bytes)")
        return {"url": url_path, "filename": unique_name}

    async def get_greeting_image(
        self,
        owner_id: str,
        image_name: str,
    ) -> tuple[bytes, str]:
        """
        Retrieve a greeting image from blob storage.

        Args:
            owner_id: Owner ID
            image_name: Image filename (UUID-prefixed)

        Returns:
            Tuple of (content_bytes, content_type)

        Raises:
            ValidationError: If inputs are invalid
            ResourceNotFoundError: If image not found
        """
        self._validate_owner_id(owner_id)

        if not image_name or any(c in image_name for c in ['/', '\\', '\0', '..']):
            raise ValidationError("Invalid image name")

        blob_path = f"{self.GREETING_IMAGE_PREFIX}/{owner_id}/{image_name}"
        blob_client = self.container_client.get_blob_client(blob_path)

        blob_data = blob_client.download_blob()
        content = blob_data.readall()
        content_type = (
            blob_data.properties.content_settings.content_type
            or "application/octet-stream"
        )
        return content, content_type

    async def cleanup_orphan_greeting_images(
        self,
        referenced_urls: set[str],
    ) -> dict:
        """
        Delete greeting images not referenced by any agent greeting text.

        Args:
            referenced_urls: Set of URL paths (e.g. "/registry/greeting-images/owner/file")
                             currently found in agent greetings.

        Returns:
            Dict with deleted count and list of deleted blob names.
        """
        # List all greeting image blobs
        all_blobs = await asyncio.to_thread(
            lambda: list(self.container_client.list_blobs(
                name_starts_with=self.GREETING_IMAGE_PREFIX + "/"
            ))
        )

        deleted: list[str] = []
        for blob in all_blobs:
            # Reconstruct the URL path from blob name:
            # blob.name = "greeting-images/{owner_id}/{filename}"
            parts = blob.name.split("/", 1)  # ["greeting-images", "{owner_id}/{filename}"]
            if len(parts) != 2:
                continue
            url_path = f"/registry/{parts[0]}/{parts[1]}"
            if url_path not in referenced_urls:
                await asyncio.to_thread(
                    lambda name=blob.name: self.container_client.delete_blob(name)
                )
                deleted.append(blob.name)
                logger.info(f"Deleted orphan greeting image: {blob.name}")

        logger.info(
            f"Orphan cleanup complete: {len(deleted)} deleted out of {len(all_blobs)} total"
        )
        return {"deleted_count": len(deleted), "deleted": deleted}


# === SINGLETON PATTERN ===

# Module-level variable to store singleton instance
_service_instance: Optional[SimpleAssistantFileService] = None


def get_simple_assistant_service() -> SimpleAssistantFileService:
    """
    Get the singleton instance of the Simple Assistant File Service.
    """
    global _service_instance
    if _service_instance is None:
        _service_instance = SimpleAssistantFileService()
    return _service_instance


def reset_service_instance():
    """
    Reset the singleton instance for testing.
    """
    global _service_instance
    _service_instance = None