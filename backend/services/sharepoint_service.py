import io
import logging
import os
from urllib.parse import urlparse, unquote

import httpx
from azure.storage.blob import ContentSettings
from azure.storage.blob.aio import BlobServiceClient as AsyncBlobServiceClient
from environment import environment

logger = logging.getLogger(__name__)

class SharePointService:
    """SharePoint manager that uses direct HTTP requests instead of Graph SDK."""
    
    def __init__(self):
        self.client_id = os.getenv("CLIENT_ID")
        self.client_secret = os.getenv("CLIENT_SECRET")
        self.tenant_id = os.getenv("TENANT_ID")
        self.access_token = None
        self.site_id = None
        self.site_name = None
        self.drive_id = None
        self.root_folder_id: str | None = None
        # File filtering — None means no restriction
        self.max_file_size_bytes: int | None = None
        self.allowed_extensions: frozenset[str] | None = None

    @staticmethod
    def parse_sharepoint_url(url: str) -> tuple[str, str | None]:
        """
        Parses a SharePoint URL into (site_url, folder_path_or_None).

        Handles sharing links like:
          https://tenant.sharepoint.com/:f:/r/teams/SiteName/Shared%20Documents/General?...
        For these, returns (site_url, folder_path) where folder_path is relative to the drive root
        (e.g. "General" or "Shared Documents/General").

        For plain site URLs (e.g. https://tenant.sharepoint.com/teams/SiteName)
        returns (url, None).
        """
        parsed = urlparse(url)
        path = unquote(parsed.path)

        # Sharing link pattern: /:X:/r/<site-path>/<folder-path>
        import re
        m = re.match(r'^/:[a-zA-Z]:/r(/[^/]+(?:/[^/]+)*)(/.*)?$', path)
        if m:
            # m.group(1) encodes the site-relative path segments leading to the drive root mount
            # We need to split at the known SharePoint site path boundaries.
            # Strategy: split on "/Shared Documents" or "/Documents" or similar library name.
            # More robustly: site path is up to (but not including) the library root entry.
            # We'll take up to the second path segment as the site path (/<type>/<site-name>)
            full_path = m.group(1) + (m.group(2) or "")
            segments = [s for s in full_path.split("/") if s]
            # First two segments are typically the site (e.g. ["teams", "SiteName"])
            site_segments = segments[:2]
            folder_segments = segments[2:]
            site_url = f"{parsed.scheme}://{parsed.netloc}/{'/'.join(site_segments)}"
            folder_path = "/".join(folder_segments) if folder_segments else None
            return site_url, folder_path

        return url, None

    @classmethod
    async def create(
        cls,
        *,
        user_token,
        tenant_id=None,
        client_id=None,
        client_secret=None,
        sharepoint_url=None,

        **kwargs,
    ):
        """
        Async factory to handle auto-initialization of IDs.

        Args:
            max_file_size_mb: If set, files larger than this value (in MB) are excluded
                              from listing (frontend) and processing.
            allowed_extensions: Whitelist of file extensions. Defaults to
                                 ALLOWED_EXTENSIONS from SimpleAssistantFileService.
                                 Pass an empty list [] to disable filtering.
                                 Leading dot is optional, matching is case-insensitive.
        """
        t_id = tenant_id or os.getenv("TENANT_ID")
        c_id = client_id or os.getenv("CLIENT_ID")
        c_secret = client_secret or os.getenv("CLIENT_SECRET")

        instance = cls()
        instance.tenant_id = t_id
        instance.client_id = c_id
        instance.client_secret = c_secret

        instance.max_file_size_bytes = kwargs.get("max_file_size_bytes")  # None = no limit
        instance.allowed_extensions = kwargs.get("allowed_extensions")  # None = no filter

        # Get access token using OBO flow
        instance.access_token = await instance._get_obo_token(user_token)

        # Parse URL — detect sharing links and extract folder path
        site_url, folder_path = cls.parse_sharepoint_url(sharepoint_url) if sharepoint_url else (None, None)

        # Set Site ID: use kwarg or fetch from URL
        instance.site_id = kwargs.get('site_id') or await instance.get_site_id(site_url or sharepoint_url)

        # Set Drive ID: use kwarg or fetch default from Site
        instance.drive_id = kwargs.get('drive_id') or await instance.get_drive_id()

        # Resolve root folder if the URL was a sharing link pointing to a subfolder
        if folder_path:
            instance.root_folder_id = await instance.get_folder_id_by_path(folder_path)

        return instance

    async def _get_obo_token(self, user_token: str) -> str:
        """Exchange user token for access token using OBO flow."""
        token_url = f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token"

        data = {
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "assertion": user_token,
            "scope": "https://graph.microsoft.com/.default",
            "requested_token_use": "on_behalf_of"
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(token_url, data=data)
            response.raise_for_status()
            token_data = response.json()
            return token_data["access_token"]

    async def get_site_id(self, sharepoint_url: str) -> str:
        """Resolves URL to Site ID using direct HTTP request."""
        parsed = urlparse(sharepoint_url)
        site_path = f"{parsed.netloc}:{parsed.path.rstrip('/')}:"

        url = f"https://graph.microsoft.com/v1.0/sites/{site_path}"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }

        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            site_data = response.json()
            self.site_id = site_data["id"]
            self.site_name = site_data.get("name", "sharepoint")
            return self.site_id

    async def get_drive_id(self) -> str:
        """Fetches default Drive ID using direct HTTP request."""
        if not self.site_id:
            raise ValueError("Cannot fetch Drive ID: Site ID is not set.")

        url = f"https://graph.microsoft.com/v1.0/sites/{self.site_id}/drive"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }

        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            drive_data = response.json()
            self.drive_id = drive_data["id"]
            return self.drive_id

    async def get_folder_id_by_path(self, folder_path: str) -> str:
        """Resolve a drive-relative folder path to its item ID using Graph API."""
        encoded_path = folder_path.replace(" ", "%20")
        url = f"https://graph.microsoft.com/v1.0/drives/{self.drive_id}/root:/{encoded_path}:"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            data = response.json()
            return data["id"]

    async def check_user_authorization(self) -> dict:
        """
        Checks whether the user is authorized to access the SharePoint site.
        
        This method attempts to access the site using the user's access token
        to verify they have the necessary permissions.
        
        Returns:
            Dictionary with authorization status:
            - authorized: bool - True if user has access, False otherwise
            - site_id: str - Site ID if authorized
            - error: str - Error message if not authorized (optional)
            - status_code: int - HTTP status code from the authorization check (optional)
        """
        if not self.site_id:
            return {
                "authorized": False,
                "error": "Site ID is not set. Cannot verify authorization."
            }

        url = f"https://graph.microsoft.com/v1.0/sites/{self.site_id}"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }

        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(url, headers=headers)
                response.raise_for_status()
                site_data = response.json()

                logger.info(f"User is authorized to access SharePoint site: {self.site_id}")

                return {
                    "authorized": True,
                    "site_id": self.site_id,
                    "site_name": site_data.get("name", ""),
                    "site_url": site_data.get("webUrl", "")
                }

        except httpx.HTTPStatusError as e:
            status_code = e.response.status_code
            error_msg = f"HTTP {status_code}: {e.response.text}"

            logger.warning(f"User authorization check failed for site {self.site_id}: {error_msg}")

            return {
                "authorized": False,
                "site_id": self.site_id,
                "error": error_msg,
                "status_code": status_code
            }

        except Exception as e:
            error_msg = str(e)
            logger.error(f"Error checking user authorization for site {self.site_id}: {error_msg}")

            return {
                "authorized": False,
                "site_id": self.site_id,
                "error": error_msg
            }

    async def list_items_page(self, folder_id: str | None = None, page_token: str | None = None) -> dict:
        """
        Returns one page of direct children of a folder (or the drive root).

        Args:
            folder_id: ID of the folder to list. None means drive root.
            page_token: Opaque continuation token (the @odata.nextLink URL from a previous call).

        Returns:
            {
                "items": [
                    { "id", "name", "type": "file"|"folder", "webUrl",
                      # file-only: "size", "created", "modified"
                      # folder-only: "has_children" }
                ],
                "next_page_token": str | None
            }
        """
        select = "id,name,size,folder,file,webUrl,createdDateTime,lastModifiedDateTime"
        if page_token:
            url = page_token
        elif folder_id:
            url = (
                f"https://graph.microsoft.com/v1.0/drives/{self.drive_id}"
                f"/items/{folder_id}/children?$select={select}"
            )
        elif self.root_folder_id:
            url = (
                f"https://graph.microsoft.com/v1.0/drives/{self.drive_id}"
                f"/items/{self.root_folder_id}/children?$select={select}"
            )
        else:
            url = (
                f"https://graph.microsoft.com/v1.0/drives/{self.drive_id}"
                f"/root/children?$select={select}"
            )

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            data = response.json()

        items = []
        for item in data.get("value", []):
            is_folder = "folder" in item
            if is_folder:
                items.append({
                    "id": item["id"],
                    "name": item["name"],
                    "type": "folder",
                    "webUrl": item.get("webUrl", ""),
                    "has_children": item.get("folder", {}).get("childCount", 0) > 0,
                })
            else:
                if not self._file_passes_filter(item):
                    continue
                items.append({
                    "id": item["id"],
                    "name": item["name"],
                    "type": "file",
                    "size": item.get("size", 0),
                    "created": item.get("createdDateTime"),
                    "modified": item.get("lastModifiedDateTime"),
                    "webUrl": item.get("webUrl", ""),
                })

        return {
            "items": items,
            "next_page_token": data.get("@odata.nextLink"),
        }

    def _file_passes_filter(self, item: dict) -> bool:
        """Returns True if the file item passes the configured size/extension filters.
        Folders always pass — filtering applies to files only."""
        if "folder" in item:
            return True
        if self.max_file_size_bytes is not None and item.get("size", 0) > self.max_file_size_bytes:
            return False
        if self.allowed_extensions is not None:
            ext = os.path.splitext(item.get("name", ""))[1].lower()
            if ext not in self.allowed_extensions:
                return False
        return True

    def _extract_relative_path(self, item: dict) -> str:
        """Extract the drive-relative path using the item's parentReference."""
        parent_ref_path = item.get("parentReference", {}).get("path", "")
        # Graph API path format: /drives/{id}/root:/Folder1/Subfolder
        root_marker = "/root:"
        idx = parent_ref_path.find(root_marker)
        if idx >= 0:
            folder_part = parent_ref_path[idx + len(root_marker):].strip("/")
        else:
            folder_part = ""
        name = item.get("name", "")
        return f"{folder_part}/{name}" if folder_part else name

    async def _expand_folder(self, folder_id: str, folder_path: str = "") -> list[dict]:
        """Recursively lists all files within a folder, handling pagination."""
        import asyncio as _asyncio  # noqa: F401 – asyncio already imported at top level
        files = []
        page_token = None

        while True:
            page = await self.list_items_page(folder_id=folder_id, page_token=page_token)
            for item in page["items"]:
                item_path = f"{folder_path}/{item['name']}" if folder_path else item["name"]
                if item["type"] == "folder":
                    if item.get("has_children"):
                        child_files = await self._expand_folder(item["id"], folder_path=item_path)
                        files.extend(child_files)
                else:
                    # list_items_page already filters files; guard here covers direct calls
                    if not self._file_passes_filter(item):
                        continue
                    files.append({
                        "id": item["id"],
                        "name": item["name"],
                        "relative_path": item_path,
                        "size": item.get("size", 0),
                        "webUrl": item.get("webUrl", ""),
                    })
            page_token = page.get("next_page_token")
            if not page_token:
                break

        return files

    async def _stream_folder_files(self, folder_id: str | None = None, folder_path: str = ""):
        """
        Async generator that yields one file dict at a time, recursively walking a folder.
        Uses the root_folder_id when folder_id is not given. Falls back to drive root.
        Each yielded dict has: id, name, relative_path, size, webUrl.
        """
        effective_folder_id = folder_id or self.root_folder_id
        page_token = None

        while True:
            page = await self.list_items_page(folder_id=effective_folder_id, page_token=page_token)
            for item in page["items"]:
                item_path = f"{folder_path}/{item['name']}" if folder_path else item["name"]
                if item["type"] == "folder":
                    if item.get("has_children"):
                        async for file_dict in self._stream_folder_files(item["id"], folder_path=item_path):
                            yield file_dict
                else:
                    if not self._file_passes_filter(item):
                        continue
                    yield {
                        "id": item["id"],
                        "name": item["name"],
                        "relative_path": item_path,
                        "size": item.get("size", 0),
                        "webUrl": item.get("webUrl", ""),
                    }
            page_token = page.get("next_page_token")
            if not page_token:
                break

    async def fetch_items_by_ids(self, ids: list[str]) -> list[dict]:
        """
        Fetches file metadata for the given IDs, returning a flat list of file dicts.
        Folder IDs are recursively expanded to include all descendant files.
        """
        import asyncio

        if not ids:
            return []

        select = "id,name,size,folder,file,webUrl,createdDateTime,lastModifiedDateTime,parentReference"
        headers = {"Authorization": f"Bearer {self.access_token}"}

        async def fetch_one(item_id: str) -> dict | None:
            url = (
                f"https://graph.microsoft.com/v1.0/drives/{self.drive_id}"
                f"/items/{item_id}?$select={select}"
            )
            async with httpx.AsyncClient() as client:
                resp = await client.get(url, headers=headers)
                resp.raise_for_status()
                return resp.json()

        # Fetch all item metadata concurrently in batches of 10
        fetched = []
        for i in range(0, len(ids), 10):
            batch = ids[i: i + 10]
            results = await asyncio.gather(
                *[fetch_one(item_id) for item_id in batch],
                return_exceptions=True,
            )
            for item_id, result in zip(batch, results):
                if isinstance(result, Exception):
                    logger.error(f"Failed to fetch SharePoint item {item_id}: {result}")
                else:
                    fetched.append(result)

        files = []
        for item in fetched:
            if "folder" in item:
                folder_path = self._extract_relative_path(item)
                child_files = await self._expand_folder(item["id"], folder_path=folder_path)
                files.extend(child_files)
            else:
                relative_path = self._extract_relative_path(item)
                files.append({
                    "id": item["id"],
                    "name": item["name"],
                    "relative_path": relative_path,
                    "size": item.get("size", 0),
                    "webUrl": item.get("webUrl", ""),
                })

        return files

    async def _stream_files_by_ids(self, ids: list[str]):
        """
        Async generator that yields one file dict at a time for the given IDs.
        Folder IDs are recursively expanded via _stream_folder_files.
        Each yielded dict has: id, name, relative_path, size, webUrl.
        """
        select = "id,name,size,folder,file,webUrl,createdDateTime,lastModifiedDateTime,parentReference"
        headers = {"Authorization": f"Bearer {self.access_token}"}

        for item_id in ids:
            url = (
                f"https://graph.microsoft.com/v1.0/drives/{self.drive_id}"
                f"/items/{item_id}?$select={select}"
            )
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.get(url, headers=headers)
                    resp.raise_for_status()
                    item = resp.json()
            except Exception as e:
                logger.error(f"Failed to fetch SharePoint item {item_id}: {e}")
                continue

            if "folder" in item:
                folder_path = self._extract_relative_path(item)
                async for file_dict in self._stream_folder_files(item["id"], folder_path=folder_path):
                    yield file_dict
            else:
                if not self._file_passes_filter(item):
                    logger.debug(f"Skipping file {item.get('name')} — filtered by extension/size")
                    continue
                relative_path = self._extract_relative_path(item)
                yield {
                    "id": item["id"],
                    "name": item["name"],
                    "relative_path": relative_path,
                    "size": item.get("size", 0),
                    "webUrl": item.get("webUrl", ""),
                }

    async def download_files(self, file_ids: list[str] | None = None) -> None:
        """
        Downloads files from SharePoint to the current working directory.

        Args:
            file_ids: Optional list of file/folder IDs to download.
                      Folders are recursively expanded.
                      When None, all files under the configured root are downloaded.
        """
        if file_ids:
            file_stream = self._stream_files_by_ids(file_ids)
        else:
            file_stream = self._stream_folder_files()

        async with httpx.AsyncClient(follow_redirects=True) as client:
            async for file_dict in file_stream:
                file_id = file_dict.get("id")
                file_name = file_dict.get("name")
                if not file_id or not file_name:
                    logger.warning(f"Skipping item with missing id or name: {file_dict}")
                    continue
                try:
                    url = (
                        f"https://graph.microsoft.com/v1.0/drives/{self.drive_id}"
                        f"/items/{file_id}/content"
                    )
                    response = await client.get(
                        url,
                        headers={"Authorization": f"Bearer {self.access_token}"},
                        follow_redirects=True,
                    )
                    response.raise_for_status()
                    with open(file_name, "wb") as f:
                        f.write(response.content)
                    logger.info(f"Downloaded: {file_name} ({len(response.content)} bytes)")
                except Exception as e:
                    logger.error(f"Failed to download {file_name}: {e}")

    async def download_and_upload_to_blob(self, assistant_id: str, user_id: str, concurrency: int = 10, **kwargs):
        """
        Downloads files from SharePoint and uploads them to the simple assistant blob location.
        Up to `concurrency` files are processed in parallel (default: 5).

        Args:
            assistant_id: The assistant ID to associate files with
            user_id: The user/owner ID
            concurrency: Max number of files to download+upload simultaneously (default 5)
            **kwargs: Optional — accepts 'files' (list of file dicts) or 'file_ids' (list of IDs).

        Returns:
            { "successful": int, "failed": int }
        """
        # Get blob storage configuration
        connection_string = os.getenv("BLOB_CONNECTION_STRING")
        container_name = "simple-assistant-files"

        if not connection_string:
            raise ValueError("BLOB_CONNECTION_STRING environment variable is not set")

        # Initialize async blob service client
        blob_service_client = AsyncBlobServiceClient.from_connection_string(connection_string)
        container_client = blob_service_client.get_container_client(container_name)

        # Ensure container exists, create if it doesn't
        try:
            if not await container_client.exists():
                logger.info(f"Container '{container_name}' does not exist. Creating it now.")
                await container_client.create_container()
                logger.info(f"Container '{container_name}' created successfully.")
        except Exception as e:
            logger.error(f"Failed to create container '{container_name}': {str(e)}")
            raise ValueError(f"Failed to ensure container exists: {str(e)}")

        # Resolve the file stream — prefer generator (streaming) over eager list
        file_ids = kwargs.get("file_ids")
        pre_fetched_files = kwargs.get("files")

        if file_ids:
            file_stream = self._stream_files_by_ids(file_ids)
        elif pre_fetched_files:
            async def _list_to_async(lst):
                for item in lst:
                    yield item
            file_stream = _list_to_async(pre_fetched_files)
        else:
            logger.warning(
                "download_and_upload_to_blob called without file_ids — "
                "no files will be processed. Pass explicit file_ids to ingest files."
            )
            return {"successful": 0, "failed": 0}

        import asyncio
        import mimetypes

        auth_headers = {"Authorization": f"Bearer {self.access_token}"}
        blob_prefix = f"{user_id}/{assistant_id}/"
        sharepoint_url = kwargs.get("sharepoint_url")

        metadata = {
            "assistant_id": assistant_id,
            "owner_id": user_id,
            "isDeleted": "false",
            "source": "sharepoint",
        }
        if sharepoint_url:
            metadata["sharepoint_url"] = sharepoint_url

        results = {"successful": 0, "failed": 0}
        semaphore = asyncio.Semaphore(concurrency)

        async def _process_file(file_dict: dict, client: httpx.AsyncClient) -> None:
            async with semaphore:
                file_id = file_dict.get("id")
                file_name = file_dict.get("name")
                try:
                    if not file_id or not file_name:
                        raise ValueError(f"Missing file ID or name for item: {file_dict}")

                    url = f"https://graph.microsoft.com/v1.0/drives/{self.drive_id}/items/{file_id}/content"
                    response = await client.get(url, headers=auth_headers)
                    response.raise_for_status()

                    file_content = io.BytesIO(response.content)
                    file_size = len(response.content)

                    relative_path = file_dict.get("relative_path", file_name)
                    blob_path = f"{blob_prefix}{self.site_name}/{relative_path}"
                    bc = container_client.get_blob_client(blob_path)

                    content_type, _ = mimetypes.guess_type(file_name)
                    content_settings = ContentSettings(content_type=content_type or "application/octet-stream")

                    await bc.upload_blob(
                        file_content,
                        overwrite=True,
                        metadata=metadata,
                        content_settings=content_settings,
                    )

                    results["successful"] += 1
                    logger.info(f"Uploaded to blob: {file_name} ({file_size} bytes)")

                except Exception as e:
                    results["failed"] += 1
                    logger.error(f"Failed to download/upload {file_name}: {e}")

        async with httpx.AsyncClient(follow_redirects=True) as client:
            tasks = [
                asyncio.create_task(_process_file(file_dict, client))
                async for file_dict in file_stream
            ]
            await asyncio.gather(*tasks)

        return results
