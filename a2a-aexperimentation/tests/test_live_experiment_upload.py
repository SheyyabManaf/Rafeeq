"""
Live integration test – runs the MINIMAL complex scenario ("test new homepage")
through the full 9-stage pipeline, then uploads all artifacts to Azure Blob
Storage under the ``experiment-artifacts`` container using the experiment_id
as the top-level folder.

Requires a valid .env with Azure OpenAI + Azure Blob Storage credentials.
"""

import os
import sys
import time
import json
from datetime import datetime

# Project root on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()


# ── Pre-flight checks ──────────────────────────────────────────────────

def _check_env():
    required = [
        "AZURE_STORAGE_CONNECTION_STRING",
        "AZURE_STORAGE_ACCOUNT_NAME",
        "AZURE_STORAGE_ACCOUNT_KEY",
    ]
    missing = [v for v in required if not os.getenv(v)]
    if missing:
        print(f"SKIP – missing env vars: {', '.join(missing)}")
        sys.exit(0)


# ── Main test ───────────────────────────────────────────────────────────

def test_live_experiment_and_upload():
    """
    1. Run the minimal complex scenario (``test new homepage``) end-to-end.
    2. Upload the resulting report + visualizations to blob storage
       with the experiment_id as the top-level folder:
           {experiment_id}/reports/...
           {experiment_id}/visualizations/...
    3. Verify the blobs exist and print SAS URLs.
    """
    import src.tools.blob_storage as bs
    from src.main import ExperimentationSystem

    # ── 1. Run pipeline ─────────────────────────────────────────────
    print("=" * 72)
    print("  LIVE EXPERIMENT TEST – Minimal Complex Scenario")
    print("=" * 72)
    print(f"  Timestamp : {datetime.now().isoformat()}")
    print(f"  Input     : \"test new homepage\"")
    print()

    system = ExperimentationSystem(auto_approve=True, verbose=True)

    t0 = time.time()
    final_state = system.run(business_question="test new homepage")
    elapsed = time.time() - t0

    experiment_id = final_state.get("experiment_id", "unknown")
    print(f"\n  Pipeline complete in {elapsed:.1f}s")
    print(f"  Experiment ID : {experiment_id}")

    # Quick sanity checks on the result
    assert experiment_id and experiment_id != "unknown", "No experiment_id in final state"
    assert final_state.get("workflow_stage", -1) >= 9, (
        f"Workflow did not reach stage 9 (got {final_state.get('workflow_stage')})"
    )
    decision = final_state.get("decision_recommendation", "")
    assert decision in ("ship", "iterate", "stop"), f"Unexpected decision: {decision}"
    print(f"  Decision      : {decision.upper()}")
    print(f"  Report path   : {final_state.get('report_path', 'N/A')}")

    # ── 2. Upload artifacts to blob (experiment_id as folder) ────────
    print("\n  Uploading artifacts to blob storage …")

    # Reset blob singleton so real credentials are picked up
    bs._blob_service_client = None
    bs._container_client = None

    container = bs._get_container_client()
    assert container is not None, "Could not connect to blob storage"

    # Upload each artifact directly under {experiment_id}/...
    # (avoids the leading-slash issue from upload_experiment_artifacts with empty thread_id)
    urls: dict[str, str] = {}
    prefix = experiment_id

    # Report
    report_path = final_state.get("report_path")
    if report_path and os.path.exists(report_path):
        blob_name = f"{prefix}/reports/{os.path.basename(report_path)}"
        url = bs.upload_file_to_blob(report_path, blob_name)
        if url:
            urls["report"] = url

    # Causal DAG visualization
    dag_path = final_state.get("dag_visualization_path")
    if dag_path and os.path.exists(dag_path):
        blob_name = f"{prefix}/visualizations/{os.path.basename(dag_path)}"
        url = bs.upload_file_to_blob(dag_path, blob_name)
        if url:
            urls["causal_dag"] = url

    # Design visualizations
    for name, entry in (final_state.get("design_visualizations") or {}).items():
        path = entry.get("file_path") if isinstance(entry, dict) else entry
        if path and isinstance(path, str) and os.path.exists(path):
            blob_name = f"{prefix}/visualizations/{os.path.basename(path)}"
            url = bs.upload_file_to_blob(path, blob_name)
            if url:
                urls[f"design_{name}"] = url

    # Analysis visualizations
    for name, entry in (final_state.get("analysis_visualizations") or {}).items():
        path = entry.get("file_path") if isinstance(entry, dict) else entry
        if path and isinstance(path, str) and os.path.exists(path):
            blob_name = f"{prefix}/visualizations/{os.path.basename(path)}"
            url = bs.upload_file_to_blob(path, blob_name)
            if url:
                urls[f"analysis_{name}"] = url

    # JSON snapshot of experiment state for reproducibility
    state_json = json.dumps(
        {k: v for k, v in final_state.items()
         if not callable(v) and k != "experiment_data"},
        indent=2,
        default=str,
    )
    state_url = bs.upload_bytes_to_blob(
        state_json.encode(),
        f"{prefix}/state/experiment_state.json",
        content_type="application/json",
    )
    if state_url:
        urls["state_snapshot"] = state_url

    if not urls:
        print("  WARN – No artifacts were uploaded (files may not exist on disk).")
    else:
        print(f"  Uploaded {len(urls)} artifact(s):\n")
        for name, url in urls.items():
            short = url[:110] + "…" if len(url) > 110 else url
            print(f"    • {name}")
            print(f"      {short}\n")

    # ── 3. List blobs under experiment_id to confirm ─────────────────
    blob_prefix = f"{experiment_id}/"
    blobs = bs.list_blobs(blob_prefix)
    print(f"  Blobs stored under '{blob_prefix}': {len(blobs)}")
    for b in blobs:
        size_kb = (b["size"] or 0) / 1024
        ctype = b.get("content_type", "?")
        print(f"    – {b['name']}  ({size_kb:.1f} KB, {ctype})")

    assert len(blobs) >= 1, f"Expected ≥1 blob under {blob_prefix}, got {len(blobs)}"

    print(f"\n{'=' * 72}")
    print("  ✅  Live experiment + blob upload PASSED")
    print(f"{'=' * 72}\n")


if __name__ == "__main__":
    _check_env()
    test_live_experiment_and_upload()
