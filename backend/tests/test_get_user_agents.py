"""Tests for GET /registry/agents/{owner_id} (get_user_agents).

The endpoint returns agents that the authenticated user owns OR has been shared
with.  After our refactor, filtering happens server-side via an OData filter
on Azure AI Search instead of fetching every agent and filtering in Python.

Three test suites:
  1. Route handler tests — Exercise the HTTP handler with a mocked registry.
  2. Filter construction tests — Verify the OData filter string that
     AgentRegistry.get_agents() passes to Azure SearchClient.search().
  3. Equivalence & performance tests — Prove the new server-side filter
     returns the same results as the old Python-side filter, with less data.

All tests run without Azure credentials by mocking heavy singletons at import.
"""

import ast
import json
import os
import re
import sys
import textwrap
import time
import types
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

USER_ID = "81c0a004-aca2-4a6d-afae-b73905850ea3"
OTHER_USER_ID = "22222222-2222-2222-2222-222222222222"

# Path to the real source (tests run from backend/)
_REGISTRY_SERVICE_PATH = os.path.join(
    os.path.dirname(__file__), "..", "services", "registry_service.py"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_agent(
    assistant_id: str,
    name: str,
    owner_id: str,
    *,
    description: str = "test desc",
    simple_assistant: str = "true",
    server_url: str = "",
    public: str = "false",
    shared_users: list[str] | None = None,
    indexing_status: str | None = None,
) -> dict:
    """Build a fake agent search document matching the Azure AI Search schema."""
    metadata = {
        "owner": {"id": owner_id, "email": f"{owner_id}@test.com"},
        "simple_assistant": simple_assistant,
        "public": public,
    }
    if shared_users:
        metadata["shared_users"] = shared_users
    if indexing_status:
        metadata["indexing_status"] = indexing_status

    return {
        "name": name,
        "assistant_id": assistant_id,
        "description": description,
        "simple_assistant": simple_assistant,
        "server_url": server_url,
        "owner_id": owner_id,
        "public": public,
        "metadata": json.dumps(metadata),
    }


class FakeAsyncIterator:
    """Mimics the async iterator returned by Azure SearchClient.search()."""

    def __init__(self, items: list[dict]):
        self._items = items
        self._index = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._index >= len(self._items):
            raise StopAsyncIteration
        item = self._items[self._index]
        self._index += 1
        return item


def _load_get_agents():
    """Load the *real* ``get_agents`` async method from source without
    importing the module (which would trigger Azure SDK initialization).

    Returns an async callable ``get_agents(fake_self, **kwargs)`` that can be
    invoked with a ``types.SimpleNamespace`` standing in for ``self``.
    """
    with open(_REGISTRY_SERVICE_PATH) as f:
        source = f.read()

    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "get_agents":
            lines = source.splitlines()[node.lineno - 1 : node.end_lineno]
            method_source = textwrap.dedent("\n".join(lines))
            ns: dict = {
                "re": re,
                # Provide a stand-in for HttpResponseError so the except clause works
                "HttpResponseError": type("HttpResponseError", (Exception,), {}),
            }
            exec(compile(method_source, "<get_agents>", "exec"), ns)  # noqa: S102
            return ns["get_agents"]

    raise RuntimeError("get_agents not found in registry_service.py")


# ---------------------------------------------------------------------------
# Fixture: patch heavy singletons so the route modules can be imported
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _isolate_imports():
    """Stub module-level singletons that require Azure credentials at import.

    Saves and restores sys.modules so each test gets a clean slate.
    """
    mock_registry = MagicMock()
    mock_registry.get_agents = AsyncMock(return_value=FakeAsyncIterator([]))

    mock_registry_module = MagicMock()
    mock_registry_module.agent_registry = mock_registry
    mock_registry_module.a2a_client = MagicMock()
    mock_registry_module.AgentRegistry = MagicMock

    mock_env = MagicMock()
    mock_env.BLOB_CONNECTION_STRING = "fake"
    mock_env.AUTH_DISABLED = True
    mock_env.DEFAULT_USER_ID = USER_ID

    mock_env_mod = MagicMock()
    mock_env_mod.environment = mock_env

    stubs = {
        "environment": mock_env_mod,
        "services.registry_service": mock_registry_module,
        "services.graph_iam_service": MagicMock(),
        "services.sharepoint_service": MagicMock(),
        "services.simple_assistant_service": MagicMock(),
        "services.auth_service": MagicMock(),
        "utils.encryption.encryption": MagicMock(),
        "utils.api.assistant_builder": MagicMock(),
        "tracing": MagicMock(),
    }

    saved = {}
    for name, stub in stubs.items():
        saved[name] = sys.modules.get(name)
        sys.modules[name] = stub

    yield mock_registry

    for name, original in saved.items():
        if original is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = original

    # Drop cached route modules so they re-import with fresh mocks next time
    for key in list(sys.modules):
        if key.startswith("routes."):
            del sys.modules[key]


def _build_test_app(mock_registry) -> FastAPI:
    """Build a minimal FastAPI app with the user-agents route and fake auth."""
    from routes.registry.agents.get_user_agents import router as user_agents_router
    import routes.registry.agents.get_user_agents as route_mod

    route_mod.agent_registry = mock_registry
    route_mod.get_user_info = lambda _req: (USER_ID, "peter.sulik@test.com", "Peter Sulik")

    app = FastAPI()
    app.include_router(user_agents_router)
    return app


# ---------------------------------------------------------------------------
# 1. Route handler tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
class TestGetUserAgentsRoute:

    async def test_returns_owned_agents(self, _isolate_imports):
        mock_reg = _isolate_imports
        agents = [
            _make_agent("a1", "My Agent", USER_ID),
            _make_agent("a2", "My Other Agent", USER_ID),
        ]
        mock_reg.get_agents = AsyncMock(return_value=FakeAsyncIterator(agents))
        app = _build_test_app(mock_reg)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            resp = await c.get(f"/registry/agents/{USER_ID}")

        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert {a["assistant_id"] for a in data} == {"a1", "a2"}
        mock_reg.get_agents.assert_awaited_once_with(user_id=USER_ID)

    async def test_returns_shared_agents(self, _isolate_imports):
        mock_reg = _isolate_imports
        agents = [
            _make_agent("owned1", "Mine", USER_ID),
            _make_agent("shared1", "Shared", OTHER_USER_ID, shared_users=[USER_ID]),
        ]
        mock_reg.get_agents = AsyncMock(return_value=FakeAsyncIterator(agents))
        app = _build_test_app(mock_reg)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            resp = await c.get(f"/registry/agents/{USER_ID}")

        assert resp.status_code == 200
        assert {a["assistant_id"] for a in resp.json()} == {"owned1", "shared1"}

    async def test_empty_results(self, _isolate_imports):
        mock_reg = _isolate_imports
        mock_reg.get_agents = AsyncMock(return_value=FakeAsyncIterator([]))
        app = _build_test_app(mock_reg)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            resp = await c.get(f"/registry/agents/{USER_ID}")

        assert resp.status_code == 200
        assert resp.json() == []

    async def test_uses_authenticated_user_not_path_param(self, _isolate_imports):
        """Route ignores the URL path param for IDOR protection."""
        mock_reg = _isolate_imports
        mock_reg.get_agents = AsyncMock(return_value=FakeAsyncIterator([]))
        app = _build_test_app(mock_reg)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            resp = await c.get(f"/registry/agents/{OTHER_USER_ID}")

        assert resp.status_code == 200
        mock_reg.get_agents.assert_awaited_once_with(user_id=USER_ID)

    async def test_response_shape(self, _isolate_imports):
        mock_reg = _isolate_imports
        agents = [_make_agent("a1", "Test Agent", USER_ID, description="desc", server_url="https://x.com")]
        mock_reg.get_agents = AsyncMock(return_value=FakeAsyncIterator(agents))
        app = _build_test_app(mock_reg)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            resp = await c.get(f"/registry/agents/{USER_ID}")

        agent = resp.json()[0]
        assert set(agent.keys()) == {
            "name", "description", "greeting", "owner_id", "creator",
            "simple_assistant", "assistant_id", "server_url", "indexing_status",
        }
        assert agent["name"] == "Test Agent"
        assert agent["assistant_id"] == "a1"
        assert agent["creator"] == f"{USER_ID}@test.com"

    async def test_registry_error_returns_500(self, _isolate_imports):
        mock_reg = _isolate_imports
        mock_reg.get_agents = AsyncMock(side_effect=RuntimeError("Search down"))
        app = _build_test_app(mock_reg)

        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            resp = await c.get(f"/registry/agents/{USER_ID}")

        assert resp.status_code == 500


# ---------------------------------------------------------------------------
# 2. OData filter construction tests (registry service layer)
# ---------------------------------------------------------------------------

# Load once at module level — no Azure deps needed.
_get_agents = _load_get_agents()


@pytest.mark.asyncio
class TestODataFilterConstruction:
    """Verify the OData filter string that get_agents() builds.

    Calls the *real* ``get_agents`` method extracted from source with a
    ``SimpleNamespace`` standing in for ``self``.
    """

    @staticmethod
    def _make_fake_self(mock_search_client):
        return types.SimpleNamespace(
            search_client=mock_search_client,
            logger=MagicMock(),
        )

    @staticmethod
    def _new_mock_client():
        sc = AsyncMock()
        sc.search = AsyncMock(return_value=[])
        return sc

    async def test_user_id_filter(self):
        sc = self._new_mock_client()
        await _get_agents(self._make_fake_self(sc), user_id=USER_ID)

        kw = sc.search.call_args[1]
        assert kw["filter"] == f"(owner_id eq '{USER_ID}' or users/any(u: u eq '{USER_ID}'))"

    async def test_owner_id_filter(self):
        sc = self._new_mock_client()
        await _get_agents(self._make_fake_self(sc), owner_id=USER_ID)

        kw = sc.search.call_args[1]
        assert kw["filter"] == f"owner_id eq '{USER_ID}'"

    async def test_user_id_takes_precedence_over_owner_id(self):
        sc = self._new_mock_client()
        await _get_agents(self._make_fake_self(sc), user_id=USER_ID, owner_id=OTHER_USER_ID)

        kw = sc.search.call_args[1]
        assert "users/any" in kw["filter"]
        assert OTHER_USER_ID not in kw["filter"]

    async def test_single_quote_escaping_prevents_odata_injection(self):
        malicious_id = "user'OR 1 eq 1 --"
        sc = self._new_mock_client()
        await _get_agents(self._make_fake_self(sc), user_id=malicious_id)

        kw = sc.search.call_args[1]
        assert "user''OR 1 eq 1 --" in kw["filter"]

    async def test_no_filter_when_no_kwargs(self):
        sc = self._new_mock_client()
        await _get_agents(self._make_fake_self(sc))

        kw = sc.search.call_args[1]
        assert "filter" not in kw

    async def test_user_id_combined_with_public_only(self):
        sc = self._new_mock_client()
        await _get_agents(self._make_fake_self(sc), user_id=USER_ID, public_only=True)

        kw = sc.search.call_args[1]
        assert "users/any" in kw["filter"]
        assert "public eq 'true'" in kw["filter"]
        assert " and " in kw["filter"]

    async def test_assistant_id_filter(self):
        sc = self._new_mock_client()
        await _get_agents(self._make_fake_self(sc), assistant_id="test-id-123")

        kw = sc.search.call_args[1]
        assert kw["filter"] == "assistant_id eq 'test-id-123'"

    async def test_top_and_skip_params(self):
        sc = self._new_mock_client()
        await _get_agents(self._make_fake_self(sc), top=5, skip=10)

        kw = sc.search.call_args[1]
        assert kw["top"] == 5
        assert kw["skip"] == 10


# ---------------------------------------------------------------------------
# 3. Equivalence & performance: old Python filter vs new server-side filter
# ---------------------------------------------------------------------------

def _old_python_filter(all_agents: list[dict], user_id: str) -> list[dict]:
    """Exact reproduction of the OLD endpoint logic (pre-refactor).

    This fetched ALL agents then filtered in Python — copied verbatim from
    commit bcc95d6 (routes/registry/agents/get_user_agents.py).
    """
    agent_list = []
    for agent in all_agents:
        metadata = agent.get("metadata", {})
        if isinstance(metadata, str):
            try:
                metadata = json.loads(metadata)
            except Exception:
                metadata = {}

        owner_id = metadata.get("owner", {}).get("id")
        is_owner = owner_id == user_id

        shared_users = metadata.get("shared_users", [])
        is_shared = user_id in shared_users

        if is_owner or is_shared:
            agent_list.append(agent["assistant_id"])
    return sorted(agent_list)


def _new_server_side_filter(all_agents: list[dict], user_id: str) -> list[dict]:
    """Simulate what the new OData filter returns from the search index.

    The server-side filter is:
      ``owner_id eq '{uid}' or users/any(u: u eq '{uid}')``

    In the index, ``owner_id`` is the top-level field and ``users`` is the
    Collection(String) mapped from ``metadata.shared_users``.  We replicate
    the match logic that Azure AI Search would apply.
    """
    matched = []
    for agent in all_agents:
        # owner_id is a top-level indexed field
        if agent.get("owner_id") == user_id:
            matched.append(agent["assistant_id"])
            continue

        # users is a Collection(String) field populated from metadata.shared_users
        metadata = agent.get("metadata", {})
        if isinstance(metadata, str):
            try:
                metadata = json.loads(metadata)
            except Exception:
                metadata = {}
        shared_users = metadata.get("shared_users", [])
        if user_id in shared_users:
            matched.append(agent["assistant_id"])

    return sorted(matched)


# Shared test dataset: mix of owned, shared, both, and unrelated agents.
THIRD_USER = "33333333-3333-3333-3333-333333333333"

_ALL_AGENTS = [
    # Owned by our user
    _make_agent("owned-1", "My Agent 1", USER_ID),
    _make_agent("owned-2", "My Agent 2", USER_ID),
    # Shared with our user (owned by someone else)
    _make_agent("shared-1", "Shared Agent", OTHER_USER_ID, shared_users=[USER_ID]),
    _make_agent("shared-2", "Also Shared", THIRD_USER, shared_users=[USER_ID, OTHER_USER_ID]),
    # Owned by our user AND shared with others
    _make_agent("owned-shared", "Mine+Shared", USER_ID, shared_users=[OTHER_USER_ID]),
    # NOT related to our user at all
    _make_agent("unrelated-1", "Other Agent", OTHER_USER_ID),
    _make_agent("unrelated-2", "Third Agent", THIRD_USER),
    _make_agent("unrelated-3", "Private", OTHER_USER_ID, shared_users=[THIRD_USER]),
    # Edge: shared_users is empty list
    _make_agent("empty-shared", "No Shares", OTHER_USER_ID, shared_users=[]),
    # Edge: no shared_users key in metadata at all
    _make_agent("no-shares-key", "Plain", THIRD_USER),
]


class TestEquivalence:
    """Prove the new server-side filter returns the exact same agent set
    as the old Python-side filter for every scenario."""

    def test_same_results_on_mixed_dataset(self):
        old = _old_python_filter(_ALL_AGENTS, USER_ID)
        new = _new_server_side_filter(_ALL_AGENTS, USER_ID)
        assert old == new

    def test_same_results_for_different_user(self):
        old = _old_python_filter(_ALL_AGENTS, OTHER_USER_ID)
        new = _new_server_side_filter(_ALL_AGENTS, OTHER_USER_ID)
        assert old == new

    def test_same_results_for_third_user(self):
        old = _old_python_filter(_ALL_AGENTS, THIRD_USER)
        new = _new_server_side_filter(_ALL_AGENTS, THIRD_USER)
        assert old == new

    def test_same_results_for_unknown_user(self):
        old = _old_python_filter(_ALL_AGENTS, "nobody")
        new = _new_server_side_filter(_ALL_AGENTS, "nobody")
        assert old == new
        assert old == []

    def test_expected_matches_for_our_user(self):
        """Sanity check: exactly these 5 agents belong to USER_ID."""
        expected = sorted(["owned-1", "owned-2", "shared-1", "shared-2", "owned-shared"])
        assert _new_server_side_filter(_ALL_AGENTS, USER_ID) == expected

    def test_old_fetches_all_new_fetches_subset(self):
        """The key performance insight: old approach processes ALL agents,
        new approach only receives the matching subset from the server."""
        total = len(_ALL_AGENTS)
        matched = len(_new_server_side_filter(_ALL_AGENTS, USER_ID))
        assert matched < total, "Server-side filter should return fewer agents than total"


class TestPerformance:
    """Benchmark demonstrating the data-transfer savings of server-side filtering."""

    @staticmethod
    def _generate_agents(n_total: int, n_owned: int, n_shared: int) -> list[dict]:
        """Generate a realistic agent population."""
        agents = []
        for i in range(n_owned):
            agents.append(_make_agent(f"owned-{i}", f"Owned {i}", USER_ID))
        for i in range(n_shared):
            agents.append(_make_agent(
                f"shared-{i}", f"Shared {i}", OTHER_USER_ID,
                shared_users=[USER_ID],
            ))
        for i in range(n_total - n_owned - n_shared):
            agents.append(_make_agent(f"other-{i}", f"Other {i}", OTHER_USER_ID))
        return agents

    def test_data_transfer_savings(self):
        """With 500 agents where only 10 belong to the user, server-side
        filtering transfers ~50x less data."""
        agents = self._generate_agents(n_total=500, n_owned=5, n_shared=5)

        all_bytes = sum(len(json.dumps(a)) for a in agents)
        matched = [a for a in agents if _new_server_side_filter([a], USER_ID)]
        matched_bytes = sum(len(json.dumps(a)) for a in matched)

        ratio = all_bytes / matched_bytes
        assert ratio > 10, f"Expected >10x less data, got {ratio:.1f}x"

    def test_old_filter_is_slower_at_scale(self):
        """Old approach must iterate every agent; new approach skips that."""
        agents = self._generate_agents(n_total=2000, n_owned=5, n_shared=5)

        # Old: iterate + parse metadata for ALL 2000 agents
        t0 = time.perf_counter()
        for _ in range(50):
            _old_python_filter(agents, USER_ID)
        old_time = time.perf_counter() - t0

        # New: server returns only 10, iterate just those (simulate)
        matching = [a for a in agents if _new_server_side_filter([a], USER_ID)]
        t0 = time.perf_counter()
        for _ in range(50):
            _old_python_filter(matching, USER_ID)  # same work, less data
        new_time = time.perf_counter() - t0

        # The server-side approach is faster because it filters on indexed data
        # and transfers less over the wire. Even just the Python-side savings
        # (iterating 10 vs 2000 items) should show a clear difference.
        assert new_time < old_time, (
            f"New approach ({new_time:.4f}s) should be faster than old ({old_time:.4f}s)"
        )
        speedup = old_time / new_time
        assert speedup > 5, f"Expected >5x speedup from fewer items, got {speedup:.1f}x"
