"""
SharePoint Document Integration

This module provides minimal integration with SharePoint for fetching and downloading files.
Used by SimpleAssistantFileService to enable direct upload from SharePoint drives.

USAGE:
- Create SharepointConfig with Microsoft Graph API credentials
- Initialize Sharepoint with the config
- Set OAuth token for authentication
- Use delta_drive() to discover files
- Use download_item_content() to get file content
"""

import requests
import logging
from typing import Optional, Dict, Any, List

# Configure logging for debugging and monitoring
logger = logging.getLogger(__name__)


class SharepointConfig:
    """
    Configuration container for all endpoints, credentials, and resource names.
    
    This class stores all the connection information needed to interact with:
    - Microsoft Graph (SharePoint access)
    - Azure Blob Storage (temporary file staging)
    - Azure AI Search (document indexing and retrieval)
    - Azure OpenAI (embeddings and RAG)
    
    Attributes:
        graph_base (str): Base URL for Microsoft Graph API (e.g., https://graph.microsoft.com/v1.0)
        blob_conn_str (str): Azure Storage connection string
        blob_container (str): Container name in blob storage for staged documents
        search_service_name (str): Name of Azure AI Search service
        search_api_key (str): API key for Azure AI Search
        search_index_name (str): Name of the search index
        indexer_name (str): Name of the indexer that processes documents
        data_source_name (str): Name of the data source (usually blob storage)
        skillset_name (str): Name of the skillset (text extraction, embeddings)
        openai_endpoint (str): Azure OpenAI endpoint URL
        openai_api_key (str): Azure OpenAI API key
        openai_embedding_deployment (str): Name of embedding model deployment
    """
    def __init__(self,
                 graph_base: str,
                 blob_conn_str: str,
                 blob_container: str,
                 search_service_name: str,
                 search_api_key: str,
                 search_index_name: str,
                 indexer_name: str,
                 data_source_name: str,
                 skillset_name: str,
                 openai_endpoint: Optional[str] = None,
                 openai_api_key: Optional[str] = None,
                 openai_embedding_deployment: Optional[str] = None):
        """
        Initialize configuration with all required endpoints and credentials.
        
        Args:
            graph_base: Microsoft Graph API base URL
            blob_conn_str: Azure Blob Storage connection string
            blob_container: Target container in blob storage
            search_service_name: Name of your Azure AI Search service
            search_api_key: API key for search service
            search_index_name: Name of the search index to create/use
            indexer_name: Name of the indexer pipeline
            data_source_name: Name of the blob data source
            skillset_name: Name of the AI processing skillset
            openai_endpoint: (Optional) Azure OpenAI endpoint
            openai_api_key: (Optional) Azure OpenAI API key
            openai_embedding_deployment: (Optional) Embedding model name
        """
        self.graph_base = graph_base
        self.blob_conn_str = blob_conn_str
        self.blob_container = blob_container
        self.search_service_name = search_service_name
        self.search_api_key = search_api_key
        self.search_index_name = search_index_name
        self.indexer_name = indexer_name
        self.data_source_name = data_source_name
        self.skillset_name = skillset_name
        self.openai_endpoint = openai_endpoint
        self.openai_api_key = openai_api_key
        self.openai_embedding_deployment = openai_embedding_deployment
        
        # Construct Azure AI Search service URL
        self.search_base_url = f"https://{search_service_name}.search.windows.net"


class Sharepoint:
    """
    SharePoint file discovery and download client.
    
    Provides minimal functionality for discovering files in SharePoint drives
    and downloading their content. Used by SimpleAssistantFileService for
    direct SharePoint integration.
    
    Example:
        >>> config = SharepointConfig(...)
        >>> sp = Sharepoint(config)
        >>> sp.set_bearer_token(oauth_token)
        >>> delta = sp.delta_drive("drive-id-123")
        >>> file_content = sp.download_item_content("drive-id-123", "file-id-456")
    """

    def __init__(self, config: SharepointConfig):
        """
        Initialize the SharePoint client.
        
        Args:
            config (SharepointConfig): Configuration with API endpoints and credentials
        """
        self.config = config
        self.bearer_token: Optional[str] = None
        
        # HTTP session for requests (reused across calls)
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
        })

    def set_bearer_token(self, token: str) -> None:
        """
        Store an OAuth bearer token for Microsoft Graph API access.
        
        Args:
            token (str): OAuth bearer token from authentication system
            
        Example:
            >>> sp.set_bearer_token("eyJ0eXAiOiJKV1QiLCJhbGc...")
        """
        self.bearer_token = token
        logger.info("Bearer token set successfully")

    def delta_drive(self, drive_id: str, delta_link: Optional[str] = None) -> Dict[str, Any]:
        """
        Get files from a SharePoint drive (initial scan or incremental updates).
        
        On first call, returns all files in the drive.
        On subsequent calls with a saved delta_link, returns only changes since last call.
        
        Args:
            drive_id (str): The SharePoint drive/library ID
            delta_link (str, optional): Bookmark from previous call for incremental updates.
                                       If None, performs initial full scan.
        
        Returns:
            Dict with:
                - 'items': List of file items (added/modified/deleted)
                - 'deltaLink': Bookmark to save for next incremental call
                - 'has_more': Boolean indicating if more pages exist
                
        Example:
            >>> # First time - get all files
            >>> result = sp.delta_drive("drive-123")
            >>> items = result['items']
            >>> delta_link = result['deltaLink']  # Save for next time
            
            >>> # Next time - only changes
            >>> result = sp.delta_drive("drive-123", delta_link=saved_delta_link)
            >>> changes = result['items']
        """
        if not self.bearer_token:
            raise ValueError("No bearer token set. Call set_bearer_token() first.")
        
        try:
            headers = {
                "Authorization": f"Bearer {self.bearer_token}",
                "Content-Type": "application/json"
            }
            
            # Use delta link if provided, otherwise start from beginning
            if delta_link:
                url = delta_link
            else:
                url = f"{self.config.graph_base}/drives/{drive_id}/root/delta"
            
            all_items = []
            next_link = url
            final_delta_link = None
            
            # Handle pagination
            while next_link:
                response = requests.get(next_link, headers=headers, timeout=30)
                response.raise_for_status()
                
                data = response.json()
                all_items.extend(data.get("value", []))
                
                # Check for next page
                next_link = data.get("@odata.nextLink")
                # Check for completion bookmark
                final_delta_link = data.get("@odata.deltaLink")
            
            logger.info(f"Delta feed returned {len(all_items)} items for drive {drive_id}")
            
            return {
                "items": all_items,
                "deltaLink": final_delta_link,
                "has_more": bool(next_link)
            }
            
        except requests.RequestException as e:
            logger.error(f"Error fetching delta feed: {e}")
            raise

    def download_item_content(self, drive_id: str, item_id: str) -> bytes:
        """
        Download file content from SharePoint.
        
        Args:
            drive_id (str): The drive containing the file
            item_id (str): The file ID to download
        
        Returns:
            bytes: Raw file content
            
        Raises:
            requests.RequestException: If download fails
            
        Example:
            >>> file_bytes = sp.download_item_content("drive-123", "file-456")
        """
        if not self.bearer_token:
            raise ValueError("No bearer token set. Call set_bearer_token() first.")
        
        try:
            headers = {
                "Authorization": f"Bearer {self.bearer_token}"
            }
            
            # Microsoft Graph endpoint to download file content
            url = f"{self.config.graph_base}/drives/{drive_id}/items/{item_id}/content"
            response = requests.get(url, headers=headers, timeout=60, stream=True)
            response.raise_for_status()
            
            # Stream large files efficiently
            content = b"".join(response.iter_content(chunk_size=8192))
            logger.info(f"Downloaded file {item_id} ({len(content)} bytes)")
            
            return content
            
        except requests.RequestException as e:
            logger.error(f"Error downloading file {item_id}: {e}")
            raise

    def get_site_id_from_url(self, site_url: str) -> str:
        """
        Extract site ID from SharePoint URL.
        
        Args:
            site_url: Full SharePoint site URL 
                     (e.g., "https://contoso.sharepoint.com/sites/marketing")
        
        Returns:
            Site ID string (e.g., "contoso.sharepoint.com,abc123...")
            
        Raises:
            ValueError: If bearer token not set
            requests.RequestException: If API request fails
            
        Example:
            >>> site_id = sp.get_site_id_from_url("https://contoso.sharepoint.com/sites/hr")
        """
        if not self.bearer_token:
            raise ValueError("No bearer token set. Call set_bearer_token() first.")
        
        from urllib.parse import urlparse
        
        try:
            # Parse URL to extract components
            parsed = urlparse(site_url)
            hostname = parsed.hostname  # contoso.sharepoint.com
            path = parsed.path.rstrip('/')  # /sites/marketing
            
            # Microsoft Graph endpoint to get site by URL
            url = f"{self.config.graph_base}/sites/{hostname}:{path}"
            
            headers = {"Authorization": f"Bearer {self.bearer_token}"}
            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            
            site_data = response.json()
            site_id = site_data["id"]
            logger.info(f"Resolved site ID for {site_url}: {site_id}")
            return site_id
            
        except requests.RequestException as e:
            logger.error(f"Error resolving site ID from {site_url}: {e}")
            raise

    def list_site_drives(self, site_id: str) -> List[Dict[str, Any]]:
        """
        List all document libraries (drives) in a SharePoint site.
        
        Args:
            site_id: Site ID from get_site_id_from_url()
        
        Returns:
            List of drive dicts with 'id', 'name', 'webUrl'
            
        Raises:
            ValueError: If bearer token not set
            requests.RequestException: If API request fails
            
        Example:
            >>> drives = sp.list_site_drives(site_id)
            >>> for drive in drives:
            ...     print(f"{drive['name']}: {drive['id']}")
        """
        if not self.bearer_token:
            raise ValueError("No bearer token set. Call set_bearer_token() first.")
        
        try:
            url = f"{self.config.graph_base}/sites/{site_id}/drives"
            headers = {"Authorization": f"Bearer {self.bearer_token}"}
            
            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            
            data = response.json()
            drives = data.get("value", [])
            logger.info(f"Found {len(drives)} drives in site {site_id}")
            return drives
            
        except requests.RequestException as e:
            logger.error(f"Error listing drives for site {site_id}: {e}")
            raise

    def get_default_drive_id(self, site_id: str) -> str:
        """
        Get the default document library drive ID for a site.
        
        Args:
            site_id: Site ID from get_site_id_from_url()
        
        Returns:
            Default drive ID
            
        Raises:
            ValueError: If bearer token not set
            requests.RequestException: If API request fails
            
        Example:
            >>> drive_id = sp.get_default_drive_id(site_id)
        """
        if not self.bearer_token:
            raise ValueError("No bearer token set. Call set_bearer_token() first.")
        
        try:
            url = f"{self.config.graph_base}/sites/{site_id}/drive"
            headers = {"Authorization": f"Bearer {self.bearer_token}"}
            
            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            
            drive_data = response.json()
            drive_id = drive_data["id"]
            drive_name = drive_data.get("name", "Unknown")
            logger.info(f"Default drive for site {site_id}: {drive_name} ({drive_id})")
            return drive_id
            
        except requests.RequestException as e:
            logger.error(f"Error getting default drive for site {site_id}: {e}")
            raise

    def get_drive_id_by_name(self, site_id: str, drive_name: str) -> Optional[str]:
        """
        Find drive ID by library name.
        
        Args:
            site_id: Site ID from get_site_id_from_url()
            drive_name: Name of document library (e.g., "Documents", "Shared Documents")
        
        Returns:
            Drive ID if found, None otherwise
            
        Example:
            >>> drive_id = sp.get_drive_id_by_name(site_id, "Policies")
            >>> if drive_id:
            ...     print(f"Found: {drive_id}")
        """
        drives = self.list_site_drives(site_id)
        for drive in drives:
            if drive.get("name", "").lower() == drive_name.lower():
                logger.info(f"Found drive '{drive_name}': {drive['id']}")
                return drive["id"]
        
        logger.warning(f"Drive '{drive_name}' not found in site {site_id}")
        return None
       
