#!/usr/bin/env python3
"""Create one readable Markdown report from saved routing graph artifacts.

The report is intentionally conversational: each graph JSON record becomes an
"Input -> Output" section with the emitted text or transfer tool call, expected
route, compact router state, and a link back to the raw artifact.
"""

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

STATE_KEYS = ("current_agent", "deep_research_active", "deep_research_ready", "assistant_exit", "ui_routed")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path, help="Directory containing pytest.log and graph artifacts.")
    parser.add_argument("--output", type=Path, help="Markdown file to write. Defaults to RUN_DIR/summary.md.")
    parser.add_argument("--max-output-chars", type=int, default=1200, help="Maximum characters per output.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output = args.output or args.run_dir / "summary.md"
    records = load_records(args.run_dir / "graph")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_summary(args.run_dir, records, args.max_output_chars), encoding="utf-8")
    print(f"Markdown summary: {output}")
    return 0


def load_records(graph_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
    """Read graph JSON records in stable path order."""

    records = []
    for path in sorted(graph_dir.rglob("*.json")):
        try:
            records.append((path, json.loads(path.read_text(encoding="utf-8"))))
        except json.JSONDecodeError as error:
            records.append((path, {"name": path.stem, "error": f"Invalid JSON: {error}"}))
    return records


def render_summary(run_dir: Path, records: list[tuple[Path, dict[str, Any]]], limit: int) -> str:
    """Render the full Markdown summary."""

    lines = [
        "# Routing Test Conversation Summary",
        "",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"Run directory: `{run_dir}`",
        f"Pytest summary: {pytest_summary(run_dir / 'pytest.log')}",
        f"Graph records: {len(records)}",
        "",
        "This report condenses each saved graph artifact into input -> output form.",
        "",
    ]
    if not records:
        return "\n".join([*lines, "No graph JSON records were found."]) + "\n"
    for index, (path, record) in enumerate(records, start=1):
        lines.extend(render_record(index, path, run_dir, record, limit))
    return "\n".join(lines) + "\n"


def render_record(index: int, path: Path, run_dir: Path, record: dict[str, Any], limit: int) -> list[str]:
    """Render one graph record as a compact conversation."""

    if "error" in record:
        return [f"## {index}. {record['name']}", "", record["error"], ""]

    actual = record.get("actual", {})
    messages = actual.get("messages", [])
    tool_calls = [call for message in messages for call in message.get("tool_calls", [])]
    output = message_text(messages) or tool_text(tool_calls)
    rel_path = path.relative_to(run_dir)
    return [
        f"## {index}. {record.get('name', path.stem)}",
        "",
        f"Purpose: {record.get('measures', 'Not recorded.')}",
        "",
        "**Input -> Output**",
        "",
        "Input:",
        quote(record.get("input", "")),
        "",
        "Output:",
        quote(trim(output, limit)),
        "",
        f"Tool call: {tool_summary(tool_calls)}",
        f"Expected: {expected_text(record.get('expected', {}))}",
        f"State: {state_text(actual.get('state', {}))}",
        f"Interrupted before downstream: `{record.get('interrupted_before_downstream')}`",
        f"Artifact: [{rel_path.as_posix()}]({rel_path.as_posix()})",
        "",
    ]


def pytest_summary(log_path: Path) -> str:
    if not log_path.exists():
        return "pytest.log not found"
    for line in reversed(log_path.read_text(encoding="utf-8", errors="replace").splitlines()):
        if " passed" in line or " failed" in line or " error" in line:
            return line.strip("= ")
    return "summary line not found"


def message_text(messages: list[dict[str, Any]]) -> str:
    return "\n\n".join(message.get("content") or "" for message in messages).strip()


def tool_text(tool_calls: list[dict[str, Any]]) -> str:
    if not tool_calls:
        return "No assistant text or tool call recorded."
    return "\n".join(f"Route via `{call.get('name')}` with args `{call.get('args', {})}`." for call in tool_calls)


def tool_summary(tool_calls: list[dict[str, Any]]) -> str:
    return "none" if not tool_calls else ", ".join(f"`{call.get('name')}`" for call in tool_calls)


def expected_text(expected: dict[str, Any]) -> str:
    tool_call = expected.get("tool_call")
    return "no tool call" if tool_call is None else f"`{tool_call.get('name')}`"


def state_text(state: dict[str, Any]) -> str:
    parts = [f"{key}={state[key]!r}" for key in STATE_KEYS if key in state and state[key] is not None]
    parts.extend(f"{key}={len(state[key])}" for key in ("suitable_agents", "routing_agents") if state.get(key))
    return "; ".join(parts) if parts else "base state"


def quote(value: Any) -> str:
    text = str(value).strip() or "(empty)"
    return "\n".join(f"> {line}" if line else ">" for line in text.splitlines())


def trim(value: str, limit: int) -> str:
    return value if limit <= 0 or len(value) <= limit else value[: limit - 3].rstrip() + "..."


if __name__ == "__main__":
    raise SystemExit(main())
