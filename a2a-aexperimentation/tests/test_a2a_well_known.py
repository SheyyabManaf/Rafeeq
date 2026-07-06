"""
Validation tests for A2A /.well-known/agent.json discovery endpoints.

Verifies that every agent defined in the system has:
1. An AgentCard in a2a_cards.py
2. Presence in the /.well-known/agents.json consolidated endpoint
3. Individual /.well-known/agent.json served via mounted A2A sub-app
"""

import pytest
from fastapi.testclient import TestClient

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Sub-agents are internal orchestration — NOT exposed as separate A2A agents.
# Only the main composite agent is externally discoverable.
SPEC_AGENTS: set[str] = set()

# The main composite agent exposed as the A2A entry-point
MAIN_AGENT = "Business Experimentation Agent"


# ---------------------------------------------------------------------------
# 1. Agent-card catalogue completeness
# ---------------------------------------------------------------------------

class TestAgentCardCoverage:
    """Every spec agent must have an AgentCard."""

    def _get_all_cards(self):
        try:
            from src.api.a2a_cards import get_all_agent_cards
        except ImportError:
            pytest.skip("a2a-sdk not installed")
        return get_all_agent_cards()

    def test_main_agent_card_exists(self):
        """The main experimentation agent card must be present."""
        cards = self._get_all_cards()
        names = {c.name for c in cards}
        assert MAIN_AGENT in names, (
            f"Main agent card '{MAIN_AGENT}' missing. Found: {names}"
        )

    def test_all_spec_agents_have_cards(self):
        """Sub-agents are internal — only the main card should exist."""
        cards = self._get_all_cards()
        assert len(cards) == 1
        assert cards[0].name == MAIN_AGENT

    def test_every_card_has_at_least_one_skill(self):
        """Each agent card should declare at least one skill."""
        for card in self._get_all_cards():
            assert card.skills and len(card.skills) > 0, (
                f"Agent card '{card.name}' has no skills"
            )

    def test_every_card_has_url(self):
        """Each agent card must have a non-empty URL."""
        for card in self._get_all_cards():
            assert card.url, f"Agent card '{card.name}' has no url"


# ---------------------------------------------------------------------------
# 2. /.well-known/agents.json consolidated endpoint
# ---------------------------------------------------------------------------

class TestWellKnownAgentsJson:
    """The root /.well-known/agents.json must list every agent."""

    @pytest.fixture
    def client(self):
        from src.api.app import app
        return TestClient(app, raise_server_exceptions=False)

    def test_endpoint_returns_200(self, client):
        resp = client.get("/.well-known/agents.json")
        assert resp.status_code == 200, (
            f"/.well-known/agents.json returned {resp.status_code}: {resp.text}"
        )

    def test_response_contains_agents_list(self, client):
        resp = client.get("/.well-known/agents.json")
        data = resp.json()
        assert "agents" in data, (
            f"Response missing 'agents' key. Keys: {list(data.keys())}"
        )
        assert isinstance(data["agents"], list), "'agents' should be a list"

    def test_all_spec_agents_in_consolidated_endpoint(self, client):
        """
        /.well-known/agents.json should contain only the main agent card.
        Sub-agents are internal orchestration and not exposed.
        """
        resp = client.get("/.well-known/agents.json")
        data = resp.json()
        agent_names = {a["name"] for a in data["agents"]}

        assert MAIN_AGENT in agent_names, (
            f"Main agent '{MAIN_AGENT}' not in /.well-known/agents.json. "
            f"Found: {agent_names}"
        )
        assert len(agent_names) == 1, (
            f"Expected only 1 agent (main), found {len(agent_names)}: {agent_names}"
        )

    def test_total_field_matches_agents_count(self, client):
        resp = client.get("/.well-known/agents.json")
        data = resp.json()
        if "total" in data:
            assert data["total"] == len(data["agents"]), (
                f"'total' ({data['total']}) does not match agents count "
                f"({len(data['agents'])})"
            )


# ---------------------------------------------------------------------------
# 3. Individual mounted A2A app serves /.well-known/agent.json
# ---------------------------------------------------------------------------

class TestMountedAgentCardEndpoints:
    """Each mounted A2A sub-app should expose /.well-known/agent.json."""

    @pytest.fixture
    def client(self):
        from src.api.app import app
        return TestClient(app, raise_server_exceptions=False)

    def test_main_agent_well_known(self, client):
        """
        The main agent mounted at /agents/experimentation should serve
        its agent card at /agents/experimentation/.well-known/agent.json.
        """
        resp = client.get("/agents/experimentation/.well-known/agent.json")
        assert resp.status_code == 200, (
            f"/agents/experimentation/.well-known/agent.json returned "
            f"{resp.status_code}: {resp.text}"
        )
        data = resp.json()
        assert "name" in data, "Agent card JSON missing 'name' field"
        assert "skills" in data, "Agent card JSON missing 'skills' field"

    def test_main_agent_card_name_matches(self, client):
        resp = client.get("/agents/experimentation/.well-known/agent.json")
        if resp.status_code != 200:
            pytest.skip("Mounted A2A app not available")
        data = resp.json()
        assert data["name"] == MAIN_AGENT or "Experimentation" in data["name"], (
            f"Agent card name mismatch: expected '{MAIN_AGENT}', got '{data.get('name')}'"
        )

    def test_main_agent_card_has_skills(self, client):
        resp = client.get("/agents/experimentation/.well-known/agent.json")
        if resp.status_code != 200:
            pytest.skip("Mounted A2A app not available")
        data = resp.json()
        assert len(data.get("skills", [])) >= 1, "Agent card should have at least one skill"

    def test_main_agent_card_has_capabilities(self, client):
        resp = client.get("/agents/experimentation/.well-known/agent.json")
        if resp.status_code != 200:
            pytest.skip("Mounted A2A app not available")
        data = resp.json()
        assert "capabilities" in data, "Agent card should declare capabilities"


# ---------------------------------------------------------------------------
# 4. /a2a/info meta-endpoint
# ---------------------------------------------------------------------------

class TestA2AInfoEndpoint:
    """The /a2a/info endpoint should reflect current A2A status."""

    @pytest.fixture
    def client(self):
        from src.api.app import app
        return TestClient(app, raise_server_exceptions=False)

    def test_a2a_info_returns_200(self, client):
        resp = client.get("/a2a/info")
        assert resp.status_code == 200

    def test_a2a_info_shows_enabled(self, client):
        resp = client.get("/a2a/info")
        data = resp.json()
        assert "a2a_enabled" in data

    def test_a2a_info_lists_endpoints(self, client):
        resp = client.get("/a2a/info")
        data = resp.json()
        if data.get("a2a_enabled"):
            # Accept either the "endpoints" dict or flat keys pointing to URLs
            has_endpoints_dict = "endpoints" in data
            has_flat_keys = "agent_card_url" in data or "a2a_endpoint" in data
            assert has_endpoints_dict or has_flat_keys, (
                "When A2A is enabled, endpoint URLs should be listed in the response"
            )
