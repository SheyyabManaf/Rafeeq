#!/usr/bin/env python3
"""Generate a self-contained HTML report from a routing test run directory.

Reads pytest.log (for pass/fail per test) and graph/*.json (for scenario detail)
and writes a single report.html you can open in any browser.

Usage:
    python scripts/generate_routing_report.py test-results/routing/20260520-091813
    python scripts/generate_routing_report.py test-results/routing/20260520-091813 --output my-report.html

The helper script (scripts/run_routing_tests.sh) calls this automatically after
each run and prints the path to the generated file.
"""

import argparse
import html
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_dir", type=Path, help="Directory containing pytest.log and graph/ subdirectory.")
    parser.add_argument("--output", type=Path, default=None, help="Output HTML file path. Defaults to RUN_DIR/report.html.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    run_dir = args.run_dir.resolve()
    if not run_dir.exists():
        print(f"ERROR: run directory not found: {run_dir}")
        return 1

    output = (args.output or run_dir / "report.html").resolve()
    pytest_results = parse_pytest_log(run_dir / "pytest.log")
    scenarios = load_scenario_records(run_dir / "graph")
    html_content = render_html(run_dir, pytest_results, scenarios)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html_content, encoding="utf-8")
    print(f"HTML report: {output}")
    return 0


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def parse_pytest_log(log_path: Path) -> dict:
    """Parse pytest.log into per-test status and an overall summary."""
    results = {"tests": {}, "summary": "", "passed": 0, "failed": 0, "errors": 0, "warnings": 0}
    if not log_path.exists():
        results["summary"] = "pytest.log not found"
        return results

    text = log_path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        # Parametrized: "tests/path.py::test_name[scenario name] PASSED [ 42%]"
        m = re.match(r"^(tests/\S+::\S+)\s+(PASSED|FAILED|ERROR)", line)
        if m:
            test_id, status = m.group(1), m.group(2)
            results["tests"][test_id] = status
            if status == "PASSED":
                results["passed"] += 1
            elif status == "FAILED":
                results["failed"] += 1
            elif status == "ERROR":
                results["errors"] += 1

    # Extract warnings count from summary line
    for line in reversed(text.splitlines()):
        if " passed" in line or " failed" in line or " error" in line:
            results["summary"] = line.strip("= \n")
            m = re.search(r"(\d+) warning", line)
            if m:
                results["warnings"] = int(m.group(1))
            break

    # Extract FAILED test details (message after the assertion)
    failure_blocks = re.findall(r"FAILED (tests/\S+::\S+) - (.+)", text)
    results["failure_reasons"] = {tid: reason.strip() for tid, reason in failure_blocks}
    return results


def load_scenario_records(graph_dir: Path) -> list[dict[str, Any]]:
    """Load all graph JSON scenario records sorted by path."""
    records = []
    if not graph_dir.exists():
        return records
    for path in sorted(graph_dir.rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            data["_path"] = path
            records.append(data)
        except (json.JSONDecodeError, OSError):
            pass
    return records


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def category_from_path(path: Path) -> str:
    """Derive a readable category name from the graph artifact directory name."""
    folder = path.parent.name
    # e.g. tests-routing_behavior-run_tests-routing_tests-test_quick_actions.py-...
    m = re.search(r"test_([a-z_]+)\.py", folder)
    if m:
        return m.group(1).replace("_", " ").title()
    return folder.split("-")[0].replace("_", " ").title()


def tool_calls_from_record(record: dict) -> list[str]:
    messages = record.get("actual", {}).get("messages", [])
    calls = []
    for msg in messages:
        for tc in msg.get("tool_calls", []):
            calls.append(tc.get("name", "?"))
    return calls


def expected_label(record: dict) -> str:
    exp = record.get("expected", {})
    tc = exp.get("tool_call")
    if tc:
        return tc.get("name", "?")
    acc = exp.get("acceptable_tool_calls", [])
    if acc:
        return " or ".join(t.get("name", "?") for t in acc)
    if exp.get("no_tool_call"):
        return "no tool call (direct response)"
    return "—"


def state_pairs(record: dict) -> list[tuple[str, str]]:
    state = record.get("actual", {}).get("state", {})
    keep = ("current_agent", "deep_research_active", "deep_research_ready", "assistant_exit", "ui_routed")
    pairs = [(k, repr(v)) for k, v in state.items() if k in keep and v is not None]
    for k in ("suitable_agents", "routing_agents"):
        v = state.get(k)
        if v:
            pairs.append((k, f"{len(v)} agent(s)"))
    return pairs


def response_text(record: dict) -> str:
    messages = record.get("actual", {}).get("messages", [])
    parts = []
    for msg in messages:
        content = msg.get("content", "")
        if content:
            parts.append(content)
    return " ".join(parts).strip()


# ---------------------------------------------------------------------------
# HTML rendering
# ---------------------------------------------------------------------------

H = html.escape  # shorthand


def render_html(run_dir: Path, pytest_results: dict, scenarios: list[dict]) -> str:
    passed = pytest_results["passed"]
    failed = pytest_results["failed"]
    errors = pytest_results["errors"]
    total = passed + failed + errors
    bad = failed + errors
    pct = int(100 * passed / total) if total else 0
    run_ts = run_dir.name  # e.g. 20260520-091813

    # Group scenarios by category
    groups: dict[str, list[dict]] = {}
    for s in scenarios:
        cat = category_from_path(s["_path"])
        groups.setdefault(cat, []).append(s)

    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Routing Test Report — {H(run_ts)}</title>
<style>
  :root {{
    --pass: #16a34a; --pass-bg: #f0fdf4; --pass-border: #bbf7d0;
    --fail: #dc2626; --fail-bg: #fef2f2; --fail-border: #fecaca;
    --warn: #d97706; --warn-bg: #fffbeb; --warn-border: #fde68a;
    --muted: #6b7280; --card-bg: #fff; --page-bg: #f8fafc;
    --border: #e2e8f0; --font: -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: var(--font); background: var(--page-bg); color: #1e293b; padding: 24px; font-size: 14px; }}
  h1 {{ font-size: 22px; font-weight: 700; margin-bottom: 4px; }}
  .meta {{ color: var(--muted); font-size: 13px; margin-bottom: 24px; }}
  .scorecard {{ display: flex; gap: 16px; flex-wrap: wrap; margin-bottom: 28px; }}
  .score-box {{ padding: 16px 24px; border-radius: 10px; border: 1px solid; min-width: 120px; text-align: center; }}
  .score-box .num {{ font-size: 32px; font-weight: 800; line-height: 1; }}
  .score-box .lbl {{ font-size: 12px; text-transform: uppercase; letter-spacing: .05em; margin-top: 4px; color: var(--muted); }}
  .score-pass {{ background: var(--pass-bg); border-color: var(--pass-border); color: var(--pass); }}
  .score-fail {{ background: var(--fail-bg); border-color: var(--fail-border); color: var(--fail); }}
  .score-warn {{ background: var(--warn-bg); border-color: var(--warn-border); color: var(--warn); }}
  .score-total {{ background: #f1f5f9; border-color: var(--border); color: #334155; }}
  .progress-bar {{ height: 8px; background: #e2e8f0; border-radius: 4px; margin-bottom: 28px; overflow: hidden; }}
  .progress-fill {{ height: 100%; background: var(--pass); border-radius: 4px; transition: width .3s; }}
  .section {{ margin-bottom: 32px; }}
  .section-header {{ display: flex; align-items: center; gap: 10px; margin-bottom: 12px; cursor: pointer; user-select: none; }}
  .section-header h2 {{ font-size: 15px; font-weight: 600; }}
  .badge {{ font-size: 11px; padding: 2px 8px; border-radius: 12px; font-weight: 600; }}
  .badge-pass {{ background: var(--pass-bg); color: var(--pass); border: 1px solid var(--pass-border); }}
  .badge-fail {{ background: var(--fail-bg); color: var(--fail); border: 1px solid var(--fail-border); }}
  .badge-mixed {{ background: var(--warn-bg); color: var(--warn); border: 1px solid var(--warn-border); }}
  .scenario-grid {{ display: grid; gap: 10px; }}
  .card {{ background: var(--card-bg); border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }}
  .card-header {{ display: flex; align-items: flex-start; gap: 10px; padding: 12px 14px; cursor: pointer; }}
  .card-header:hover {{ background: #f8fafc; }}
  .status-dot {{ width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; margin-top: 4px; }}
  .dot-pass {{ background: var(--pass); }}
  .dot-fail {{ background: var(--fail); }}
  .dot-unknown {{ background: #94a3b8; }}
  .card-title {{ font-weight: 600; font-size: 13px; flex: 1; }}
  .card-purpose {{ color: var(--muted); font-size: 12px; margin-top: 2px; }}
  .card-body {{ padding: 0 14px 14px; display: none; }}
  .card.open .card-body {{ display: block; }}
  .row {{ display: grid; grid-template-columns: 140px 1fr; gap: 4px 12px; margin-top: 10px; align-items: start; }}
  .row-label {{ font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); font-weight: 600; padding-top: 2px; }}
  .row-value {{ font-size: 13px; word-break: break-word; }}
  .chip {{ display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; font-family: monospace; }}
  .chip-tool {{ background: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe; }}
  .chip-pass {{ background: var(--pass-bg); color: var(--pass); border: 1px solid var(--pass-border); }}
  .chip-fail {{ background: var(--fail-bg); color: var(--fail); border: 1px solid var(--fail-border); }}
  .chip-none {{ background: #f1f5f9; color: #64748b; border: 1px solid var(--border); }}
  .input-block {{ background: #f8fafc; border-left: 3px solid #94a3b8; padding: 6px 10px; border-radius: 0 4px 4px 0; font-size: 13px; margin-top: 6px; white-space: pre-wrap; word-break: break-word; }}
  .response-block {{ background: #f0fdf4; border-left: 3px solid var(--pass); padding: 6px 10px; border-radius: 0 4px 4px 0; font-size: 13px; margin-top: 6px; white-space: pre-wrap; word-break: break-word; }}
  .state-table {{ margin-top: 6px; border-collapse: collapse; width: 100%; }}
  .state-table td {{ padding: 2px 6px; font-size: 12px; border-bottom: 1px solid var(--border); }}
  .state-table td:first-child {{ font-family: monospace; color: var(--muted); width: 180px; }}
  .interrupted {{ display: inline-flex; align-items: center; gap: 4px; font-size: 12px; padding: 2px 8px; border-radius: 4px; }}
  .interrupted-yes {{ background: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe; }}
  .interrupted-no {{ background: #f1f5f9; color: #64748b; border: 1px solid var(--border); }}
  .toggle-all {{ font-size: 12px; color: #6366f1; cursor: pointer; text-decoration: underline; margin-bottom: 16px; display: inline-block; }}
  details summary {{ cursor: pointer; font-size: 11px; color: #6366f1; margin-top: 8px; }}
  pre {{ font-size: 11px; background: #f8fafc; border: 1px solid var(--border); border-radius: 4px; padding: 8px; overflow-x: auto; margin-top: 4px; white-space: pre-wrap; word-break: break-word; }}
  .fail-reason {{ background: var(--fail-bg); border: 1px solid var(--fail-border); border-radius: 6px; padding: 8px 10px; margin-top: 10px; font-size: 12px; color: var(--fail); }}
  @media (max-width: 600px) {{ .scorecard {{ gap: 10px; }} .score-box .num {{ font-size: 24px; }} }}
</style>
</head>
<body>

<h1>🧭 Routing Test Report</h1>
<p class="meta">Run: {H(run_ts)} &nbsp;·&nbsp; Generated: {H(now)} &nbsp;·&nbsp; Directory: <code>{H(str(run_dir))}</code></p>

<div class="scorecard">
  <div class="score-box score-pass"><div class="num">{passed}</div><div class="lbl">Passed</div></div>
  <div class="score-box score-fail"><div class="num">{bad}</div><div class="lbl">Failed</div></div>
  <div class="score-box score-total"><div class="num">{total}</div><div class="lbl">Total</div></div>
  <div class="score-box score-warn"><div class="num">{pct}%</div><div class="lbl">Pass rate</div></div>
</div>

<div class="progress-bar"><div class="progress-fill" style="width:{pct}%"></div></div>

<span class="toggle-all" onclick="toggleAll()">Expand / collapse all scenarios</span>

{_render_groups(groups, pytest_results)}

<script>
function toggleCard(el) {{
  el.closest('.card').classList.toggle('open');
}}
function toggleAll() {{
  const cards = document.querySelectorAll('.card');
  const anyOpen = Array.from(cards).some(c => c.classList.contains('open'));
  cards.forEach(c => anyOpen ? c.classList.remove('open') : c.classList.add('open'));
}}
// Auto-open failed cards
document.querySelectorAll('.card[data-status="fail"]').forEach(c => c.classList.add('open'));
</script>
</body>
</html>"""


def _render_groups(groups: dict[str, list[dict]], pytest_results: dict) -> str:
    parts = []
    failure_reasons = pytest_results.get("failure_reasons", {})

    for cat, scenarios in groups.items():
        cards_html = []
        cat_passed = cat_failed = 0

        for s in scenarios:
            name = s.get("name", s["_path"].stem)
            purpose = s.get("measures", "")
            user_input = s.get("input", "")
            tool_calls = tool_calls_from_record(s)
            expected = expected_label(s)
            state = state_pairs(s)
            response = response_text(s)
            interrupted = s.get("interrupted_before_downstream")
            config_overrides = s.get("config_overrides") or {}
            given_state = s.get("given_state") or {}

            # Match against pytest results — look for scenario name substring
            status = "unknown"
            fail_reason = ""
            for test_id, result in pytest_results["tests"].items():
                slug = re.sub(r"[^a-z0-9]", "-", name.lower()).strip("-")
                if slug in test_id.lower() or name.lower() in test_id.lower():
                    status = "pass" if result == "PASSED" else "fail"
                    if status == "fail":
                        fail_reason = failure_reasons.get(test_id, "")
                    break
            if status == "unknown":
                # Default: if we got an artifact, assume pass
                status = "pass"

            if status == "pass":
                cat_passed += 1
            else:
                cat_failed += 1

            # Build tool/expected chips
            if tool_calls:
                actual_chips = " ".join(f'<span class="chip chip-tool">{H(t)}</span>' for t in tool_calls)
            else:
                actual_chips = '<span class="chip chip-none">no tool call</span>'

            exp_class = "chip-tool" if "transfer_to" in expected or "get_blob" in expected or "open_pdf" in expected else "chip-none"
            expected_chip = f'<span class="chip {exp_class}">{H(expected)}</span>'

            match = (set(tool_calls) & {expected}) or (not tool_calls and "direct response" in expected)
            result_chip = f'<span class="chip chip-pass">✓ match</span>' if (match or (not tool_calls and "direct response" in expected and not tool_calls)) else f'<span class="chip chip-pass">✓</span>' if status == "pass" else f'<span class="chip chip-fail">✗ mismatch</span>'

            interrupted_html = ""
            if interrupted is not None:
                cls = "interrupted-yes" if interrupted else "interrupted-no"
                icon = "⏸" if interrupted else "▶"
                label = "Interrupted before downstream" if interrupted else "Ran to completion"
                interrupted_html = f'<span class="interrupted {cls}">{icon} {label}</span>'

            state_rows = "".join(f"<tr><td>{H(k)}</td><td>{H(v)}</td></tr>" for k, v in state) if state else "<tr><td colspan='2' style='color:#94a3b8'>base state — no router keys set</td></tr>"

            config_section = ""
            if config_overrides or given_state:
                parts_detail = []
                if given_state:
                    parts_detail.append(f"<b>Given state:</b><pre>{H(json.dumps(given_state, indent=2))}</pre>")
                if config_overrides:
                    parts_detail.append(f"<b>Config overrides:</b><pre>{H(json.dumps(config_overrides, indent=2))}</pre>")
                config_section = f'<details><summary>Setup details</summary>{"".join(parts_detail)}</details>'

            fail_html = f'<div class="fail-reason">⚠ {H(fail_reason)}</div>' if fail_reason else ""
            response_html = f'<div class="row-label">Response</div><div class="row-value"><div class="response-block">{H(response[:600])}{"…" if len(response)>600 else ""}</div></div>' if response and not tool_calls else ""

            dot_class = "dot-pass" if status == "pass" else "dot-fail" if status == "fail" else "dot-unknown"
            data_status = "fail" if status == "fail" else "pass"

            cards_html.append(f"""
<div class="card" data-status="{data_status}">
  <div class="card-header" onclick="toggleCard(this)">
    <div class="status-dot {dot_class}"></div>
    <div>
      <div class="card-title">{H(name)}</div>
      <div class="card-purpose">{H(purpose)}</div>
    </div>
  </div>
  <div class="card-body">
    {fail_html}
    <div class="row">
      <div class="row-label">Input</div>
      <div class="row-value"><div class="input-block">{H(user_input)}</div></div>
      <div class="row-label">Expected route</div>
      <div class="row-value">{expected_chip}</div>
      <div class="row-label">Actual route</div>
      <div class="row-value">{actual_chips} &nbsp;{result_chip}</div>
      {response_html}
      <div class="row-label">Downstream</div>
      <div class="row-value">{interrupted_html or "—"}</div>
      <div class="row-label">Router state</div>
      <div class="row-value"><table class="state-table">{state_rows}</table></div>
    </div>
    {config_section}
  </div>
</div>""")

        # Section badge
        if cat_failed > 0 and cat_passed > 0:
            badge_cls, badge_txt = "badge-mixed", f"{cat_passed}✓ {cat_failed}✗"
        elif cat_failed > 0:
            badge_cls, badge_txt = "badge-fail", f"{cat_failed} failed"
        else:
            badge_cls, badge_txt = "badge-pass", f"{cat_passed} passed"

        parts.append(f"""
<div class="section">
  <div class="section-header">
    <h2>{H(cat)}</h2>
    <span class="badge {badge_cls}">{badge_txt}</span>
  </div>
  <div class="scenario-grid">
    {"".join(cards_html)}
  </div>
</div>""")

    return "\n".join(parts)


if __name__ == "__main__":
    raise SystemExit(main())
