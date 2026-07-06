"""
Live integration test – connects to real Azure Blob Storage and uploads
a test artifact, then verifies retrieval.

Requires the .env file to have valid:
  AZURE_STORAGE_CONNECTION_STRING
  AZURE_STORAGE_ACCOUNT_NAME
  AZURE_STORAGE_ACCOUNT_KEY
  AZURE_STORAGE_CONTAINER_NAME
"""

import os
import sys
import tempfile
import uuid
from datetime import datetime

# Ensure project root is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()


def _check_env():
    """Fail fast if required vars are missing."""
    required = [
        "AZURE_STORAGE_CONNECTION_STRING",
        "AZURE_STORAGE_ACCOUNT_NAME",
        "AZURE_STORAGE_ACCOUNT_KEY",
    ]
    missing = [v for v in required if not os.getenv(v)]
    if missing:
        print(f"SKIP – missing env vars: {', '.join(missing)}")
        sys.exit(0)


def test_live_upload():
    """
    1. Reset singleton so we get a fresh connection.
    2. Create a temp markdown report and a temp PNG file.
    3. Upload both via upload_experiment_artifacts().
    4. Verify SAS URLs are returned and are well-formed.
    5. List blobs under the thread/experiment prefix.
    6. Clean up the test blobs.
    """
    import src.tools.blob_storage as bs

    # ---- reset singleton so the real connection string is used ----
    bs._blob_service_client = None
    bs._container_client = None

    # ---- 1. Verify connection ----
    container = bs._get_container_client()
    if container is None:
        print("FAIL – _get_container_client() returned None despite env vars being set.")
        print("       This means the connection string is invalid or the account is unreachable.")
        sys.exit(1)
    print("OK   – Connected to blob container successfully.")

    # ---- 2. Create temp artifacts ----
    test_id = f"live-test-{uuid.uuid4().hex[:8]}"
    thread_id = "integration-test"
    tmpdir = tempfile.mkdtemp()

    report_path = os.path.join(tmpdir, f"experiment_report_{test_id}.md")
    with open(report_path, "w") as f:
        f.write(f"# Live Upload Test\n\nTimestamp: {datetime.utcnow().isoformat()}\n")

    viz_dir = os.path.join(tmpdir, "visualizations", test_id)
    os.makedirs(viz_dir, exist_ok=True)
    dag_path = os.path.join(viz_dir, "causal_dag.png")
    with open(dag_path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)  # minimal PNG header

    state = {
        "experiment_id": test_id,
        "report_path": report_path,
        "dag_visualization_path": dag_path,
        "design_visualizations": {},
        "analysis_visualizations": {},
    }

    # ---- 3. Upload ----
    print(f"     Uploading artifacts for experiment '{test_id}' …")
    urls = bs.upload_experiment_artifacts(state, thread_id=thread_id)

    if not urls:
        print("FAIL – upload_experiment_artifacts returned empty dict.")
        sys.exit(1)

    print(f"OK   – Uploaded {len(urls)} artifact(s):")
    for name, url in urls.items():
        # Truncate URL for display
        display_url = url[:120] + "…" if len(url) > 120 else url
        print(f"       • {name}: {display_url}")

    account_name = os.getenv("AZURE_STORAGE_ACCOUNT_NAME", "")
    for name, url in urls.items():
        assert f"{account_name}.blob.core.windows.net" in url, f"URL missing account name: {url}"
        assert "sig=" in url, f"URL missing SAS token: {url}"
    print("OK   – All URLs contain account name and SAS token.")

    # ---- 4. List blobs ----
    prefix = f"{thread_id}/{test_id}/"
    blobs = bs.list_blobs(prefix)
    print(f"OK   – list_blobs('{prefix}') returned {len(blobs)} blob(s):")
    for b in blobs:
        print(f"       • {b['name']}  ({b['size']} bytes, {b.get('content_type', '?')})")
    assert len(blobs) >= 2, f"Expected ≥2 blobs, got {len(blobs)}"

    # ---- 5. Cleanup – delete test blobs ----
    print("     Cleaning up test blobs …")
    for b in blobs:
        try:
            blob_client = container.get_blob_client(b["name"])
            blob_client.delete_blob()
        except Exception as e:
            print(f"WARN – could not delete {b['name']}: {e}")
    print("OK   – Cleanup complete.")

    print("\n✅  All live blob storage checks PASSED.")


if __name__ == "__main__":
    _check_env()
    test_live_upload()
