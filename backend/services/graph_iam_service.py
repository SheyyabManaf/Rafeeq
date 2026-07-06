import logging
import os
from typing import Optional, List

import requests
from environment import environment

logger = logging.getLogger(__name__)


class GraphService:
    """Service for interacting with Microsoft Graph API using client credentials."""

    def __init__(self):
        self.tenant_id = os.getenv('TENANT_ID')  # environment.TENANT_ID
        self.client_id = os.getenv('CLIENT_ID')  # environment.CLIENT_ID
        self.client_secret = os.getenv('CLIENT_SECRET')  # environment.CLIENT_SECRET
        self.graph_base_url = "https://graph.microsoft.com/v1.0"
        self._access_token: Optional[str] = None

    def _get_access_token(self) -> Optional[str]:
        """
        Acquire an access token using client credentials flow.
        
        Returns:
            Access token string or None if acquisition fails
        """
        if not all([self.tenant_id, self.client_id, self.client_secret]):
            logger.warning("Missing Azure AD credentials for Graph API access")
            return None

        try:
            token_url = f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token"
            data = {
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "scope": "https://graph.microsoft.com/.default",
                "grant_type": "client_credentials",
            }

            response = requests.post(token_url, data=data, timeout=10)
            response.raise_for_status()

            token_data = response.json()
            self._access_token = token_data.get("access_token")
            logger.debug("Successfully acquired Graph API access token")
            return self._access_token

        except requests.RequestException as e:
            logger.error(f"Failed to acquire Graph API access token: {e}")
            return None

    def get_group_members(self, group_name: str) -> List[dict]:
        """
        Fetch members of a specific Azure AD group by group name.
        
        Args:
            group_name: The display name of the Azure AD group
            
        Returns:
            List of user dictionaries with 'email' and 'oid' keys
        """
        token = self._get_access_token()
        if not token:
            logger.warning("Cannot fetch group members without access token")
            return []

        try:
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }

            # First, find the group by name
            search_url = f"{self.graph_base_url}/groups?$filter=displayName eq '{group_name}'"
            response = requests.get(search_url, headers=headers, timeout=30)
            response.raise_for_status()

            groups_data = response.json()
            groups = groups_data.get("value", [])

            if not groups:
                logger.warning(f"Group '{group_name}' not found")
                return []

            group_id = groups[0]["id"]
            logger.info(f"Found group '{group_name}' with ID: {group_id}")

            # Fetch all members of the group with pagination
            members_url = f"{self.graph_base_url}/groups/{group_id}/members"
            all_members = []

            while members_url:
                response = requests.get(members_url, headers=headers, timeout=30)
                response.raise_for_status()

                members_data = response.json()
                members = members_data.get("value", [])

                # Extract user information
                for member in members:
                    # Only include users (not groups or other member types)
                    if member.get("@odata.type") == "#microsoft.graph.user":
                        user_email = member.get("mail") or member.get("userPrincipalName")
                        user_oid = member.get("id")
                        name = member.get("displayName")

                        if user_email and user_oid:
                            all_members.append({
                                "email": user_email,
                                "oid": user_oid,
                                "name": name
                            })

                # Handle pagination
                members_url = members_data.get("@odata.nextLink")

            logger.info(f"Retrieved {len(all_members)} members from group '{group_name}'")
            return all_members

        except requests.RequestException as e:
            logger.error(f"Error fetching group members: {e}")
            return []

    def get_user_by_email(self, email: str) -> Optional[dict]:
        """
        Fetch full user information from Microsoft Graph by email.
        
        Args:
            email: The email address or userPrincipalName of the user
            
        Returns:
            Dictionary containing full user information from Graph API, or None if not found/error
        """
        token = self._get_access_token()
        if not token:
            logger.warning("Cannot fetch user information without access token")
            return None

        try:
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }

            # Query user by userPrincipalName or mail
            # Using $filter to search by mail or userPrincipalName
            search_url = f"{self.graph_base_url}/users?$filter=mail eq '{email}' or userPrincipalName eq '{email}'"
            response = requests.get(search_url, headers=headers, timeout=30)
            response.raise_for_status()

            users_data = response.json()
            users = users_data.get("value", [])

            if not users:
                logger.warning(f"User with email '{email}' not found")
                return None

            # Return the first matching user with all available information
            user_info = users[0]
            logger.info(f"Retrieved user information for email: {email}")
            return user_info

        except requests.RequestException as e:
            logger.error(f"Error fetching user information for email '{email}': {e}")
            return None

    def get_user_manager(self, email: str) -> Optional[dict]:
        """fetch user's manager information from Microsoft Graph by email."""
        token = self._get_access_token()
        if not token:
            logger.warning("Cannot fetch manager information without access token")
            return None

        try:
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }

            # First get the user ID
            search_url = f"{self.graph_base_url}/users?$filter=mail eq '{email}' or userPrincipalName eq '{email}'"
            response = requests.get(search_url, headers=headers, timeout=30)
            response.raise_for_status()

            users_data = response.json()
            users = users_data.get("value", [])

            if not users:
                logger.warning(f"User with email '{email}' not found")
                return None

            user_id = users[0].get("id")
            
            # Get manager using the user ID
            manager_url = f"{self.graph_base_url}/users/{user_id}/manager"
            manager_response = requests.get(manager_url, headers=headers, timeout=30)
            manager_response.raise_for_status()

            manager_data = manager_response.json()
            
            # Extract manager information
            manager_info = {
                "name": manager_data.get("displayName", ""),
                "email": manager_data.get("mail") or manager_data.get("userPrincipalName", "")
            }
            
            logger.info(f"Retrieved manager information for user: {email}")
            return manager_info

        except requests.HTTPError as e:
            if e.response.status_code == 404:
                logger.info(f"No manager assigned for user: {email}")
            else:
                logger.error(f"HTTP error fetching manager for '{email}': {e}")
            return None
        except requests.RequestException as e:
            logger.error(f"Error fetching manager information for '{email}': {e}")
            return None


    def search_users_by_name(self, query: str, top: int = 10) -> List[dict]:
        """Search users by displayName using MS Graph $search."""
        token = self._get_access_token()
        if not token:
            logger.warning("Cannot search users without access token")
            return []

        try:
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "ConsistencyLevel": "eventual",
            }

            search_url = (
                f'{self.graph_base_url}/users?$search="displayName:{query}"'
                f"&$top={top}&$count=true"
                f"&$select=id,displayName,mail,userPrincipalName,jobTitle,department"
            )
            response = requests.get(search_url, headers=headers, timeout=30)
            response.raise_for_status()

            data = response.json()
            users = data.get("value", [])
            logger.info(f"Search for '{query}' returned {len(users)} users")
            return users

        except requests.RequestException as e:
            logger.error(f"Error searching users by name '{query}': {e}")
            return []


# Singleton instance
graph_service = GraphService()
