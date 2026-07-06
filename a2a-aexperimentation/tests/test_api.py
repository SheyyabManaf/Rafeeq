"""
FastAPI test client for testing the experimentation API.
"""

import pytest
from fastapi.testclient import TestClient

from src.api.app import app


@pytest.fixture
def client():
    """Create a test client."""
    return TestClient(app)


class TestHealthEndpoints:
    """Test health check endpoints."""
    
    def test_health_check(self, client):
        """Test basic health check."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "agents" in data
        assert len(data["agents"]) == 7
    
    def test_detailed_health_check(self, client):
        """Test detailed health check."""
        response = client.get("/health/detailed")
        assert response.status_code == 200
        data = response.json()
        assert "uptime_seconds" in data
        assert "agents" in data
    
    def test_readiness_probe(self, client):
        """Test Kubernetes readiness probe."""
        response = client.get("/ready")
        assert response.status_code == 200
        assert response.json()["ready"] is True
    
    def test_liveness_probe(self, client):
        """Test Kubernetes liveness probe."""
        response = client.get("/live")
        assert response.status_code == 200
        assert response.json()["alive"] is True


class TestDiscoveryEndpoints:
    """Test discovery and info endpoints."""
    
    def test_root(self, client):
        """Test root endpoint."""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["service"] == "Business Experimentation Multi-Agent System API"
        assert "endpoints" in data
    
    def test_system_info(self, client):
        """Test system info endpoint."""
        response = client.get("/system/info")
        assert response.status_code == 200
        data = response.json()
        assert len(data["agents"]) == 7
        assert "workflow_stages" in data
        assert "approval_gates" in data
    
    def test_list_agents(self, client):
        """Test list agents endpoint."""
        response = client.get("/system/agents")
        assert response.status_code == 200
        data = response.json()
        assert len(data["agents"]) == 7
        agent_names = [a["name"] for a in data["agents"]]
        assert "Supervisor" in agent_names
        assert "Planner" in agent_names


class TestExperimentEndpoints:
    """Test experiment endpoints."""
    
    def test_list_experiments_empty(self, client):
        """Test listing experiments when empty."""
        response = client.get("/experiments")
        assert response.status_code == 200
        data = response.json()
        assert "experiments" in data
        assert isinstance(data["experiments"], list)
    
    def test_get_nonexistent_experiment(self, client):
        """Test getting a non-existent experiment."""
        response = client.get("/experiments/nonexistent-123")
        assert response.status_code == 404
    
    def test_create_experiment_validation(self, client):
        """Test experiment creation with invalid data."""
        # Missing required field
        response = client.post("/experiments", json={})
        assert response.status_code == 422  # Validation error
        
        # Business question too short
        response = client.post("/experiments", json={"business_question": "short"})
        assert response.status_code == 422


class TestDataroomResearchEndpoints:
    """Test optional Dataroom research sidecar endpoints."""

    def test_dataroom_health_uses_configured_sidecar(self, client, monkeypatch):
        """Test Dataroom health endpoint with a fake sidecar."""
        class FakeDataroomClient:
            base_url = "http://dataroom.local"

            def health(self):
                return {"base_url": self.base_url, "ok": True, "raw": {"ok": True}}

            def close(self):
                pass

        monkeypatch.setattr(
            "src.api.app.create_dataroom_client",
            lambda base_url=None: FakeDataroomClient(),
        )

        response = client.get("/research/dataroom/health")

        assert response.status_code == 200
        assert response.json()["ok"] is True

    def test_create_dataroom_research_job(self, client, monkeypatch):
        """Test submitting a Dataroom research job."""
        class FakeDataroomClient:
            def create_job(self, query, max_seconds=None, max_turns=None):
                assert query == "Research checkout conversion experiment priors"
                assert max_seconds == 600
                return {
                    "job_id": "abc123def456",
                    "status": "queued",
                    "base_url": "http://dataroom.local",
                    "dashboard_url": "http://dataroom.local/jobs/abc123def456/dashboard",
                }

            def close(self):
                pass

        monkeypatch.setattr(
            "src.api.app.create_dataroom_client",
            lambda base_url=None: FakeDataroomClient(),
        )

        response = client.post(
            "/research/dataroom",
            json={
                "query": "Research checkout conversion experiment priors",
                "max_seconds": 600,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["job_id"] == "abc123def456"
        assert data["status"] == "queued"

    def test_dataroom_download_artifact(self, client, monkeypatch):
        """Test downloading a Dataroom artifact."""
        class FakeArtifact:
            job_id = "abc123def456"
            zip_path = "data/dataroom_artifacts/abc123def456/result.zip"
            extract_dir = "data/dataroom_artifacts/abc123def456/result"
            dataroom_dir = "data/dataroom_artifacts/abc123def456/result/dataroom"
            summary = "# Summary"
            outline = "# Outline"
            status = "STATUS: DONE"

        class FakeDataroomClient:
            def download_artifact(self, job_id, snapshot=False):
                assert job_id == "abc123def456"
                assert snapshot is True
                return FakeArtifact()

            def close(self):
                pass

        monkeypatch.setattr(
            "src.api.app.create_dataroom_client",
            lambda base_url=None: FakeDataroomClient(),
        )

        response = client.post("/research/dataroom/abc123def456/download?snapshot=true")

        assert response.status_code == 200
        data = response.json()
        assert data["summary"] == "# Summary"
        assert data["status"] == "STATUS: DONE"


class TestApprovalEndpoints:
    """Test approval endpoints."""
    
    def test_approve_nonexistent_experiment(self, client):
        """Test approving a non-existent experiment."""
        response = client.post(
            "/experiments/nonexistent-123/approve",
            json={
                "experiment_id": "nonexistent-123",
                "gate": "gate1_design",
                "approved": True
            }
        )
        assert response.status_code == 404
    
    def test_get_approval_status_nonexistent(self, client):
        """Test getting approval status for non-existent experiment."""
        response = client.get("/experiments/nonexistent-123/approval/gate1_design")
        assert response.status_code == 404


class TestErrorHandling:
    """Test error handling."""
    
    def test_404_handler(self, client):
        """Test 404 error handling."""
        response = client.get("/nonexistent-endpoint")
        assert response.status_code == 404
    
    def test_method_not_allowed(self, client):
        """Test method not allowed error."""
        response = client.delete("/health")
        assert response.status_code == 405
