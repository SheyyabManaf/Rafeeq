"""
Tests for the optional Dataroom sidecar client.
"""

from io import BytesIO
from zipfile import ZipFile

import httpx
import pytest

from src.tools.dataroom_client import DataroomClient, DataroomJobNotReady


def _zip_bytes() -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("dataroom/reports/SUMMARY.md", "# Summary\nUseful research.")
        archive.writestr("dataroom/OUTLINE.md", "# Outline\n")
        archive.writestr("dataroom/STATUS.md", "STATUS: DONE\n")
    return buffer.getvalue()


def test_create_job_adds_dashboard_url(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/jobs"
        return httpx.Response(200, json={"job_id": "abc123def456", "status": "queued"})

    client = DataroomClient(
        base_url="http://dataroom.local",
        artifact_dir=tmp_path,
        transport=httpx.MockTransport(handler),
    )

    result = client.create_job("Research causal inference patterns", max_seconds=600)

    assert result["job_id"] == "abc123def456"
    assert result["dashboard_url"] == "http://dataroom.local/jobs/abc123def456/dashboard"


def test_download_artifact_extracts_summary(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/jobs/abc123def456/result"
        return httpx.Response(200, content=_zip_bytes())

    client = DataroomClient(
        base_url="http://dataroom.local",
        artifact_dir=tmp_path,
        transport=httpx.MockTransport(handler),
    )

    artifact = client.download_artifact("abc123def456")

    assert "Useful research." in artifact.summary
    assert artifact.status.startswith("STATUS: DONE")
    assert artifact.dataroom_dir.endswith("dataroom")


def test_download_artifact_not_ready_raises(tmp_path):
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(409, json={"detail": "not ready"})

    client = DataroomClient(
        base_url="http://dataroom.local",
        artifact_dir=tmp_path,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(DataroomJobNotReady):
        client.download_artifact("abc123def456")
