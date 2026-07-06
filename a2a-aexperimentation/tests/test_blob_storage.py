"""
Tests for Azure Blob Storage artifact management.

Tests cover:
- Blob client initialization and container creation
- File upload (report + visualization)
- Bytes upload
- SAS URL generation
- Listing blobs by experiment prefix
- upload_experiment_artifacts() end-to-end with a realistic state
- Agent tools: get_artifact_links_tool, list_experiment_artifacts_tool
- Thread-scoped blob paths
- Graceful fallback when connection string is missing
"""

import os
import pytest
import tempfile
from unittest.mock import patch, MagicMock, PropertyMock
from typing import Dict, Any

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state(experiment_id: str = "exp-20260224-abc12345") -> Dict[str, Any]:
    """Create a minimal realistic experiment state with local artifact paths."""
    tmpdir = tempfile.mkdtemp()

    # Create fake report
    report_path = os.path.join(tmpdir, f"experiment_report_{experiment_id}_20260224_120000.md")
    with open(report_path, "w") as f:
        f.write("# Experiment Report\n\nThis is a test report.")

    # Create fake visualizations
    viz_dir = os.path.join(tmpdir, "visualizations", experiment_id)
    os.makedirs(viz_dir, exist_ok=True)

    dag_path = os.path.join(viz_dir, "causal_dag.png")
    with open(dag_path, "wb") as f:
        f.write(b"\x89PNG" + b"\x00" * 100)  # Minimal PNG-like bytes

    alloc_path = os.path.join(viz_dir, "allocation_chart.png")
    with open(alloc_path, "wb") as f:
        f.write(b"\x89PNG" + b"\x00" * 80)

    effect_path = os.path.join(viz_dir, "effect_plot.png")
    with open(effect_path, "wb") as f:
        f.write(b"\x89PNG" + b"\x00" * 90)

    return {
        "experiment_id": experiment_id,
        "business_question": "Does the new checkout increase conversions?",
        "workflow_stage": 9,
        "report_path": report_path,
        "dag_visualization_path": dag_path,
        "design_visualizations": {
            "allocation_chart": alloc_path,
        },
        "analysis_visualizations": {
            "effect_plot": effect_path,
        },
    }


# ---------------------------------------------------------------------------
# Mock blob client
# ---------------------------------------------------------------------------

class MockBlobClient:
    """Mock for BlobClient that tracks uploads."""

    def __init__(self):
        self.uploads = []

    def upload_blob(self, data, overwrite=True, content_settings=None):
        self.uploads.append({
            "data_len": len(data) if isinstance(data, bytes) else "file",
            "overwrite": overwrite,
            "content_type": content_settings.content_type if content_settings else None,
        })


class MockContainerClient:
    """Mock for ContainerClient."""

    def __init__(self):
        self.blobs: Dict[str, MockBlobClient] = {}
        self._listed_blobs = []

    def get_container_properties(self):
        return {"name": "experiment-artifacts"}

    def create_container(self):
        pass

    def get_blob_client(self, blob_name: str) -> MockBlobClient:
        if blob_name not in self.blobs:
            self.blobs[blob_name] = MockBlobClient()
        return self.blobs[blob_name]

    def list_blobs(self, name_starts_with: str = ""):
        return self._listed_blobs


class MockBlobProperties:
    """Mock blob properties for list_blobs()."""

    def __init__(self, name: str, size: int = 1024, content_type: str = "image/png"):
        self.name = name
        self.size = size
        self.last_modified = None
        self.content_settings = MagicMock()
        self.content_settings.content_type = content_type


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestBlobStorageCore:
    """Tests for core blob storage functions."""

    def test_graceful_fallback_no_connection_string(self):
        """When AZURE_STORAGE_CONNECTION_STRING is not set, functions return None gracefully."""
        import src.tools.blob_storage as bs

        # Reset singleton
        bs._blob_service_client = None
        bs._container_client = None

        with patch.dict(os.environ, {}, clear=False):
            # Remove the env var if it exists
            env = os.environ.copy()
            env.pop("AZURE_STORAGE_CONNECTION_STRING", None)
            with patch.dict(os.environ, env, clear=True):
                bs._container_client = None
                bs._blob_service_client = None
                result = bs._get_container_client()
                assert result is None

    def test_upload_file_missing_file(self):
        """Upload of non-existent file returns None."""
        import src.tools.blob_storage as bs

        # Force the container client to exist
        mock_container = MockContainerClient()
        bs._container_client = mock_container

        result = bs.upload_file_to_blob("/nonexistent/file.txt", "test/file.txt")
        assert result is None

    def test_upload_file_success(self):
        """Upload of a real file succeeds and returns a SAS URL."""
        import src.tools.blob_storage as bs

        mock_container = MockContainerClient()
        bs._container_client = mock_container

        # Create a temp file
        with tempfile.NamedTemporaryFile(suffix=".md", delete=False, mode="w") as f:
            f.write("# Test Report")
            tmp_path = f.name

        try:
            with patch.dict(os.environ, {
                "AZURE_STORAGE_ACCOUNT_NAME": "testaccount",
                "AZURE_STORAGE_ACCOUNT_KEY": "dGVzdGtleQ==",  # base64 "testkey"
            }):
                url = bs.upload_file_to_blob(tmp_path, "thread1/exp1/reports/report.md")

            assert url is not None
            assert "testaccount.blob.core.windows.net" in url
            assert "experiment-artifacts" in url
            assert "thread1/exp1/reports/report.md" in url
            assert "sig=" in url  # SAS token present

            # Verify the blob client got the upload
            blob_client = mock_container.blobs.get("thread1/exp1/reports/report.md")
            assert blob_client is not None
            assert len(blob_client.uploads) == 1
            assert blob_client.uploads[0]["content_type"] == "text/markdown"
        finally:
            os.unlink(tmp_path)

    def test_upload_bytes_success(self):
        """Upload raw bytes returns a SAS URL."""
        import src.tools.blob_storage as bs

        mock_container = MockContainerClient()
        bs._container_client = mock_container

        with patch.dict(os.environ, {
            "AZURE_STORAGE_ACCOUNT_NAME": "testaccount",
            "AZURE_STORAGE_ACCOUNT_KEY": "dGVzdGtleQ==",
        }):
            url = bs.upload_bytes_to_blob(
                b"\x89PNG\x00" * 10,
                "thread1/exp1/visualizations/dag.png",
                content_type="image/png",
            )

        assert url is not None
        assert "dag.png" in url

    def test_content_type_detection(self):
        """Content type is auto-detected from file extension."""
        import src.tools.blob_storage as bs

        mock_container = MockContainerClient()
        bs._container_client = mock_container

        extensions = {
            ".md": "text/markdown",
            ".png": "image/png",
            ".json": "application/json",
            ".csv": "text/csv",
            ".pdf": "application/pdf",
        }

        for ext, expected_type in extensions.items():
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False, mode="w") as f:
                f.write("test")
                tmp_path = f.name

            try:
                with patch.dict(os.environ, {
                    "AZURE_STORAGE_ACCOUNT_NAME": "testaccount",
                    "AZURE_STORAGE_ACCOUNT_KEY": "dGVzdGtleQ==",
                }):
                    bs.upload_file_to_blob(tmp_path, f"test/file{ext}")

                blob_name = f"test/file{ext}"
                blob_client = mock_container.blobs.get(blob_name)
                assert blob_client is not None
                assert blob_client.uploads[-1]["content_type"] == expected_type, (
                    f"Expected {expected_type} for {ext}"
                )
            finally:
                os.unlink(tmp_path)

    def test_list_blobs(self):
        """list_blobs returns formatted blob info."""
        import src.tools.blob_storage as bs

        mock_container = MockContainerClient()
        mock_container._listed_blobs = [
            MockBlobProperties("thread1/exp1/reports/report.md", 2048, "text/markdown"),
            MockBlobProperties("thread1/exp1/visualizations/dag.png", 4096, "image/png"),
        ]
        bs._container_client = mock_container

        with patch.dict(os.environ, {
            "AZURE_STORAGE_ACCOUNT_NAME": "testaccount",
            "AZURE_STORAGE_ACCOUNT_KEY": "dGVzdGtleQ==",
        }):
            blobs = bs.list_blobs("thread1/exp1/")

        assert len(blobs) == 2
        assert blobs[0]["name"] == "thread1/exp1/reports/report.md"
        assert blobs[0]["size"] == 2048
        assert blobs[0]["content_type"] == "text/markdown"
        assert "url" in blobs[0]
        assert "sig=" in blobs[0]["url"]

    def test_list_blobs_no_client(self):
        """list_blobs returns [] when blob storage is unavailable."""
        import src.tools.blob_storage as bs

        bs._container_client = None
        bs._blob_service_client = None

        with patch.dict(os.environ, {}, clear=False):
            env = os.environ.copy()
            env.pop("AZURE_STORAGE_CONNECTION_STRING", None)
            with patch.dict(os.environ, env, clear=True):
                bs._container_client = None
                result = bs.list_blobs("any/prefix/")
                assert result == []


class TestUploadExperimentArtifacts:
    """Tests for the upload_experiment_artifacts() orchestrator."""

    def test_full_upload(self):
        """All artifacts in state are uploaded and URLs returned."""
        import src.tools.blob_storage as bs

        mock_container = MockContainerClient()
        bs._container_client = mock_container

        state = _make_state()
        thread_id = "session-abc-123"

        with patch.dict(os.environ, {
            "AZURE_STORAGE_ACCOUNT_NAME": "testaccount",
            "AZURE_STORAGE_ACCOUNT_KEY": "dGVzdGtleQ==",
        }):
            urls = bs.upload_experiment_artifacts(state, thread_id=thread_id)

        # Should have 4 artifacts: report, dag, allocation_chart, effect_plot
        assert len(urls) == 4
        assert "report" in urls
        assert "causal_dag" in urls
        assert "design_allocation_chart" in urls
        assert "analysis_effect_plot" in urls

        # All URLs should be SAS URLs
        for name, url in urls.items():
            assert "testaccount.blob.core.windows.net" in url
            assert "sig=" in url

        # Blob paths should include thread_id
        blob_keys = list(mock_container.blobs.keys())
        for key in blob_keys:
            assert key.startswith(f"{thread_id}/")

        # State should be mutated with artifact_urls
        assert state["artifact_urls"] == urls

    def test_thread_scoping(self):
        """Different thread_ids produce different blob paths."""
        import src.tools.blob_storage as bs

        state1 = _make_state("exp-aaa")
        state2 = _make_state("exp-bbb")

        mock_container = MockContainerClient()
        bs._container_client = mock_container

        with patch.dict(os.environ, {
            "AZURE_STORAGE_ACCOUNT_NAME": "testaccount",
            "AZURE_STORAGE_ACCOUNT_KEY": "dGVzdGtleQ==",
        }):
            bs.upload_experiment_artifacts(state1, thread_id="thread-1")
            bs.upload_experiment_artifacts(state2, thread_id="thread-2")

        blob_keys = list(mock_container.blobs.keys())
        thread1_keys = [k for k in blob_keys if k.startswith("thread-1/")]
        thread2_keys = [k for k in blob_keys if k.startswith("thread-2/")]

        assert len(thread1_keys) > 0
        assert len(thread2_keys) > 0
        assert all("exp-aaa" in k for k in thread1_keys)
        assert all("exp-bbb" in k for k in thread2_keys)

    def test_missing_artifacts_skipped(self):
        """State with no/missing local files uploads nothing."""
        import src.tools.blob_storage as bs

        mock_container = MockContainerClient()
        bs._container_client = mock_container

        state = {
            "experiment_id": "exp-none",
            "report_path": "/nonexistent/report.md",
            "dag_visualization_path": None,
            "design_visualizations": {},
            "analysis_visualizations": {},
        }

        with patch.dict(os.environ, {
            "AZURE_STORAGE_ACCOUNT_NAME": "testaccount",
            "AZURE_STORAGE_ACCOUNT_KEY": "dGVzdGtleQ==",
        }):
            urls = bs.upload_experiment_artifacts(state, thread_id="t1")

        assert len(urls) == 0
        assert state.get("artifact_urls") == {}

    def test_blob_unavailable_graceful(self):
        """When blob is unavailable, upload returns empty dict."""
        import src.tools.blob_storage as bs

        bs._container_client = None
        bs._blob_service_client = None

        state = _make_state()

        with patch.dict(os.environ, {}, clear=False):
            env = os.environ.copy()
            env.pop("AZURE_STORAGE_CONNECTION_STRING", None)
            with patch.dict(os.environ, env, clear=True):
                bs._container_client = None
                urls = bs.upload_experiment_artifacts(state, thread_id="t1")

        assert len(urls) == 0


class TestAgentTools:
    """Tests for the LangChain @tool wrappers."""

    def _make_config(self, thread_id: str = "test-thread") -> dict:
        """Create a RunnableConfig dict with thread_id."""
        return {"configurable": {"thread_id": thread_id}}

    def test_get_artifact_links_with_urls(self):
        """get_artifact_links_tool returns formatted markdown with inline images."""
        from src.tools.blob_storage import get_artifact_links_tool, _get_experiment_store

        store = _get_experiment_store()
        exp_id = "exp-test-links"
        store[exp_id] = {
            "experiment_id": exp_id,
            "artifact_urls": {
                "report": "https://test.blob.core.windows.net/c/t/e/report.md?sig=abc",
                "causal_dag": "https://test.blob.core.windows.net/c/t/e/dag.png?sig=def",
                "design_allocation_chart": "https://test.blob.core.windows.net/c/t/e/alloc.png?sig=ghi",
            },
        }

        result = get_artifact_links_tool.invoke(
            {"experiment_id": exp_id},
            config=self._make_config("test-thread"),
        )

        assert "Experiment Artifacts" in result
        assert "Reports" in result
        assert "Visualizations" in result
        assert "report.md?sig=abc" in result
        assert "dag.png?sig=def" in result
        assert "alloc.png?sig=ghi" in result
        # Images should be rendered inline with ![alt](url)
        assert "![" in result

        # Cleanup
        del store[exp_id]

    def test_get_artifact_links_no_experiment(self):
        """get_artifact_links_tool handles missing experiment gracefully."""
        from src.tools.blob_storage import get_artifact_links_tool

        result = get_artifact_links_tool.invoke(
            {"experiment_id": "nonexistent"},
            config=self._make_config("test"),
        )
        assert "not found" in result

    def test_list_experiment_artifacts(self):
        """list_experiment_artifacts_tool returns blob listing with inline images."""
        import src.tools.blob_storage as bs
        from src.tools.blob_storage import list_experiment_artifacts_tool

        mock_container = MockContainerClient()
        mock_container._listed_blobs = [
            MockBlobProperties("t/exp/reports/report.md", 5000, "text/markdown"),
            MockBlobProperties("t/exp/visualizations/dag.png", 8000, "image/png"),
        ]
        bs._container_client = mock_container

        with patch.dict(os.environ, {
            "AZURE_STORAGE_ACCOUNT_NAME": "testaccount",
            "AZURE_STORAGE_ACCOUNT_KEY": "dGVzdGtleQ==",
        }):
            result = list_experiment_artifacts_tool.invoke(
                {"experiment_id": "exp"},
                config=self._make_config("t"),
            )

        assert "2 files" in result
        assert "report.md" in result
        assert "dag.png" in result
        # Images should be inline, reports should have View link
        assert "View" in result
        assert "![" in result

    def test_list_experiment_artifacts_empty(self):
        """list_experiment_artifacts_tool handles empty storage."""
        import src.tools.blob_storage as bs
        from src.tools.blob_storage import list_experiment_artifacts_tool

        mock_container = MockContainerClient()
        mock_container._listed_blobs = []
        bs._container_client = mock_container

        result = list_experiment_artifacts_tool.invoke(
            {"experiment_id": "empty-exp"},
            config=self._make_config("t"),
        )
        assert "No artifacts found" in result


class TestFormatArtifactUrls:
    """Tests for the _format_artifact_urls helper in experimentation_tools."""

    def test_format_with_urls(self):
        """Artifact URLs are formatted with inline images."""
        from src.tools.experimentation_tools import _format_artifact_urls

        state = {
            "artifact_urls": {
                "report": "https://example.com/report.md?sig=abc",
                "causal_dag": "https://example.com/dag.png?sig=def",
            }
        }

        result = _format_artifact_urls(state)
        assert "Artifacts" in result
        assert "[Report]" in result
        assert "![Causal Dag]" in result  # Images rendered inline
        assert "https://example.com/report.md" in result

    def test_format_no_urls(self):
        """Empty artifact_urls returns empty string."""
        from src.tools.experimentation_tools import _format_artifact_urls

        assert _format_artifact_urls({}) == ""
        assert _format_artifact_urls({"artifact_urls": {}}) == ""


class TestSASUrlGeneration:
    """Tests for SAS URL generation."""

    def test_sas_url_structure(self):
        """SAS URL has correct structure with all required components."""
        import src.tools.blob_storage as bs

        with patch.dict(os.environ, {
            "AZURE_STORAGE_ACCOUNT_NAME": "myaccount",
            "AZURE_STORAGE_ACCOUNT_KEY": "dGVzdGtleQ==",
        }):
            url = bs._generate_sas_url("thread1/exp1/reports/report.md")

        assert url.startswith("https://myaccount.blob.core.windows.net/")
        assert "experiment-artifacts/" in url
        assert "thread1/exp1/reports/report.md" in url
        assert "sig=" in url
        assert "se=" in url  # Expiry
        assert "sp=r" in url  # Read permission

    def test_sas_url_different_expiry(self):
        """Custom expiry hours are respected."""
        import src.tools.blob_storage as bs

        with patch.dict(os.environ, {
            "AZURE_STORAGE_ACCOUNT_NAME": "myaccount",
            "AZURE_STORAGE_ACCOUNT_KEY": "dGVzdGtleQ==",
        }):
            url_short = bs._generate_sas_url("test.txt", expiry_hours=1)
            url_long = bs._generate_sas_url("test.txt", expiry_hours=720)

        # Both should be valid URLs with SAS tokens
        assert "sig=" in url_short
        assert "sig=" in url_long
        # The expiry dates will differ (encoded in 'se' param)
        assert url_short != url_long


class TestEndToEndScenario:
    """Full scenario: experiment creates artifacts → uploads to blob → agent retrieves links."""

    def test_full_scenario(self):
        """
        Simulates:
        1. An experiment runs and produces local artifacts
        2. Artifacts are uploaded to blob storage
        3. Agent tool retrieves clickable links
        4. Links are included in the formatted result
        """
        import src.tools.blob_storage as bs
        from src.tools.blob_storage import get_artifact_links_tool, _get_experiment_store
        from src.tools.experimentation_tools import _format_experiment_result

        # Setup mock blob
        mock_container = MockContainerClient()
        bs._container_client = mock_container

        # 1. Create experiment state with local artifacts
        thread_id = "user-session-xyz"
        state = _make_state("exp-e2e-test")

        with patch.dict(os.environ, {
            "AZURE_STORAGE_ACCOUNT_NAME": "a2aexpsptoraged",
            "AZURE_STORAGE_ACCOUNT_KEY": "dGVzdGtleQ==",
        }):
            # 2. Upload artifacts
            urls = bs.upload_experiment_artifacts(state, thread_id=thread_id)

        # Verify uploads happened
        assert len(urls) == 4
        assert all("a2aexpsptoraged.blob.core.windows.net" in u for u in urls.values())

        # 3. Put state in experiment store and test agent tool
        store = _get_experiment_store()
        store["exp-e2e-test"] = state

        result = get_artifact_links_tool.invoke(
            {"experiment_id": "exp-e2e-test"},
            config={"configurable": {"thread_id": thread_id}},
        )

        assert "Experiment Artifacts" in result
        assert "Reports" in result
        assert "Visualizations" in result
        assert "![" in result  # Images rendered inline

        # 4. Test formatted result includes artifact section and experiment_id prefix
        formatted = _format_experiment_result(state)
        assert "Artifacts" in formatted
        assert "Report" in formatted
        assert "[exp-e2e-test]" in formatted  # experiment_id prefix

        # Cleanup
        del store["exp-e2e-test"]
