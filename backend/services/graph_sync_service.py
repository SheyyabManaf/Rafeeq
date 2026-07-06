import asyncio
import logging
import time
from datetime import datetime, timedelta
from typing import List, Optional

import requests

from environment import environment
from models.user import GraphUserCreate
from services.mysql_service import mysql_service

logger = logging.getLogger(__name__)

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
SYNC_INTERVAL_MINUTES = 60


class GraphSyncService:
    """Syncs users from backend SP app role assignments into MySQL cache.

    Enabled automatically when CLIENT_ID, CLIENT_SECRET, and TENANT_ID are set.
    The SP Object ID is auto-discovered from CLIENT_ID via the Graph API.
    """

    def __init__(self):
        self._lock = asyncio.Lock()
        self._last_sync: Optional[datetime] = None
        self._last_sync_count: int = 0
        self._task: Optional[asyncio.Task] = None
        self._sp_object_id: Optional[str] = None

    @property
    def is_enabled(self) -> bool:
        return all([
            environment.TENANT_ID,
            environment.CLIENT_ID,
            environment.CLIENT_SECRET,
        ])

    def _get_token(self) -> Optional[str]:
        """Acquire client-credentials token for Graph API."""
        tenant = environment.TENANT_ID
        client_id = environment.CLIENT_ID
        secret = environment.CLIENT_SECRET
        if not all([tenant, client_id, secret]):
            logger.warning("Graph sync: missing credentials")
            return None
        try:
            resp = requests.post(
                f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
                data={
                    "client_id": client_id,
                    "client_secret": secret,
                    "scope": "https://graph.microsoft.com/.default",
                    "grant_type": "client_credentials",
                },
                timeout=15,
            )
            resp.raise_for_status()
            return resp.json().get("access_token")
        except Exception as e:
            logger.error("Graph sync: token acquisition failed: %s", e)
            return None

    def _headers(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}", "ConsistencyLevel": "eventual"}

    def _resolve_sp_object_id(self, token: str) -> Optional[str]:
        """Auto-discover SP Object ID from CLIENT_ID via Graph API."""
        if self._sp_object_id:
            return self._sp_object_id
        client_id = environment.CLIENT_ID
        url = f"{GRAPH_BASE}/servicePrincipals(appId='{client_id}')?$select=id"
        try:
            resp = requests.get(url, headers=self._headers(token), timeout=15)
            if resp.status_code != 200:
                logger.error("Graph sync: SP lookup failed (%s): %s", resp.status_code, resp.text[:300])
                return None
            self._sp_object_id = resp.json().get("id")
            logger.info("Graph sync: resolved SP Object ID %s", self._sp_object_id)
            return self._sp_object_id
        except Exception as e:
            logger.error("Graph sync: SP lookup error: %s", e)
            return None

    def _fetch_sp_assignments(self, token: str) -> List[dict]:
        """Fetch appRoleAssignedTo for the backend service principal."""
        sp_id = self._resolve_sp_object_id(token)
        if not sp_id:
            return []

        url = f"{GRAPH_BASE}/servicePrincipals/{sp_id}/appRoleAssignedTo?$top=100"
        all_assignments = []
        while url:
            for attempt in range(4):
                resp = requests.get(url, headers=self._headers(token), timeout=30)
                if resp.status_code == 200:
                    break
                if resp.status_code == 429 or resp.status_code >= 500:
                    retry_after = int(resp.headers.get("Retry-After", 2 ** attempt))
                    logger.warning("Graph sync: SP assignments %s (attempt %d), retrying in %ds", resp.status_code, attempt + 1, retry_after)
                    time.sleep(retry_after)
                else:
                    logger.error("Graph sync: SP assignments failed (%s): %s", resp.status_code, resp.text[:300])
                    return all_assignments
            else:
                logger.error("Graph sync: SP assignments failed after retries (%s): %s", resp.status_code, resp.text[:300])
                return all_assignments
            data = resp.json()
            all_assignments.extend(data.get("value", []))
            url = data.get("@odata.nextLink")

        logger.info("Graph sync: %d SP assignments fetched", len(all_assignments))
        return all_assignments

    def _fetch_group_members(self, token: str, group_id: str) -> List[dict]:
        """Fetch all user members of a group with pagination and retry."""
        url = (
            f"{GRAPH_BASE}/groups/{group_id}/members"
            "?$select=id,displayName,mail,userPrincipalName,jobTitle,"
            "department,accountEnabled,userType,companyName,officeLocation"
            "&$top=999"
        )
        members = []
        while url:
            for attempt in range(4):
                resp = requests.get(url, headers=self._headers(token), timeout=30)
                if resp.status_code == 200:
                    break
                if resp.status_code == 429 or resp.status_code >= 500:
                    retry_after = int(resp.headers.get("Retry-After", 2 ** attempt))
                    logger.warning("Graph sync: group members %s (attempt %d), retrying in %ds", resp.status_code, attempt + 1, retry_after)
                    time.sleep(retry_after)
                else:
                    logger.error("Graph sync: group members failed (%s): %s", resp.status_code, resp.text[:200])
                    return members
            else:
                logger.error("Graph sync: group members failed after retries (%s): %s", resp.status_code, resp.text[:200])
                return members
            data = resp.json()
            for m in data.get("value", []):
                if m.get("@odata.type") == "#microsoft.graph.user":
                    members.append(m)
            url = data.get("@odata.nextLink")
        return members

    def _graph_user_to_create(self, m: dict, source: str) -> GraphUserCreate:
        """Convert a Graph API user dict to GraphUserCreate."""
        return GraphUserCreate(
            oid=m["id"],
            email=m.get("mail"),
            user_principal_name=m.get("userPrincipalName"),
            display_name=m.get("displayName"),
            job_title=m.get("jobTitle"),
            department=m.get("department"),
            company_name=m.get("companyName"),
            office_location=m.get("officeLocation"),
            account_enabled=m.get("accountEnabled"),
            user_type=m.get("userType"),
            source=source,
        )

    async def sync(self) -> int:
        """Run a full sync. Returns count of users synced."""
        if not self.is_enabled:
            return 0

        if self._lock.locked():
            logger.info("Graph sync: already running, skipping")
            return 0

        async with self._lock:
            logger.info("Graph sync: starting")
            token = await asyncio.to_thread(self._get_token)
            if not token:
                return 0

            assignments = await asyncio.to_thread(self._fetch_sp_assignments, token)
            if not assignments:
                logger.warning("Graph sync: no assignments found")
                return 0

            # Separate direct users and groups
            direct_users = [a for a in assignments if a.get("principalType") == "User"]
            groups = [a for a in assignments if a.get("principalType") == "Group"]

            users_by_oid: dict[str, GraphUserCreate] = {}

            # Resolve direct user assignments (basic info only from assignment)
            for a in direct_users:
                oid = a.get("principalId")
                if oid:
                    users_by_oid[oid] = GraphUserCreate(
                        oid=oid,
                        display_name=a.get("principalDisplayName"),
                        source="direct_assignment",
                    )

            # Resolve group members (richer info)
            for g in groups:
                gid = g["principalId"]
                gname = g.get("principalDisplayName", gid)
                members = await asyncio.to_thread(self._fetch_group_members, token, gid)
                logger.info("Graph sync: group '%s' has %d members", gname, len(members))
                for m in members:
                    oid = m.get("id")
                    if oid and oid not in users_by_oid:
                        users_by_oid[oid] = self._graph_user_to_create(m, f"group:{gname}")

            if not users_by_oid:
                logger.warning("Graph sync: resolved 0 users")
                return 0

            # MySQL stores naive datetimes at second precision in this schema.
            # Reuse one normalized timestamp for both the upsert and stale-delete cutoff
            # so a successful sync cannot immediately delete the rows it just wrote.
            sync_started_at = datetime.utcnow().replace(microsecond=0)
            count = await mysql_service.upsert_graph_users(
                list(users_by_oid.values()),
                synced_at=sync_started_at,
            )
            self._last_sync = datetime.utcnow()
            self._last_sync_count = count
            logger.info("Graph sync: upserted %d users", count)

            # Remove users no longer in SP assignments
            stale = await mysql_service.delete_stale_graph_users(sync_started_at)
            if stale:
                logger.info("Graph sync: removed %d stale users", stale)

            return count

    async def ensure_fresh(self, max_age_minutes: Optional[int] = None) -> None:
        """Trigger sync if cache is stale."""
        if not self.is_enabled:
            return
        max_age = max_age_minutes or SYNC_INTERVAL_MINUTES
        if self._last_sync and (datetime.utcnow() - self._last_sync) < timedelta(minutes=max_age):
            return
        await self.sync()

    async def _periodic_loop(self) -> None:
        """Background periodic sync loop."""
        interval = SYNC_INTERVAL_MINUTES * 60
        while True:
            try:
                await self.sync()
            except Exception as e:
                logger.error("Graph sync periodic error: %s", e)
            await asyncio.sleep(interval)

    def start_periodic(self) -> None:
        """Start periodic sync as background task."""
        if not self.is_enabled:
            logger.info("Graph sync: disabled (missing credentials), skipping periodic start")
            return
        if self._task and not self._task.done():
            return
        self._task = asyncio.create_task(self._periodic_loop())
        logger.info("Graph sync: periodic task started (interval=%dm)", SYNC_INTERVAL_MINUTES)

    def stop_periodic(self) -> None:
        """Stop periodic sync."""
        if self._task and not self._task.done():
            self._task.cancel()
            logger.info("Graph sync: periodic task stopped")


graph_sync_service = GraphSyncService()
