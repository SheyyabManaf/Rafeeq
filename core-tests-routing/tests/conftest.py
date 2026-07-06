"""Global pytest configuration for the Rafeeq graph test suite.

This file owns process-wide test environment defaults, imports the real compiled
`rafeeq.agent.graph` safely, and exposes command-line flags used by both the
deterministic router tests and the end-to-end LLM tests.
"""

from pathlib import Path
import re

import pytest

from tests.test_harness.environment import apply_test_environment, tracing_disabled


apply_test_environment()

# Import harness modules after test environment defaults are in place.
from tests.test_harness.routing.runtime import RouterScenarioRunner


def pytest_addoption(parser):
    """Register custom test-suite command-line flags."""

    parser.addoption(
        "--graph-verbose",
        action="store_true",
        dest="graph_verbose",
        help="Print graph scenario config, input, output, and expected behavior.",
    )
    parser.addoption(
        "--graph-output-dir",
        action="store",
        dest="graph_output_dir",
        default=None,
        help="Save graph scenario reports and JSON records under this directory.",
    )
    parser.addoption(
        "--llm-runs",
        action="store",
        type=int,
        default=5,
        dest="llm_runs",
        help="Number of repeated trials for non-deterministic LLM routing tests.",
    )


@pytest.fixture(scope="session")
def rafeeq_graph():
    """Import and yield the real compiled graph with tracing disabled.

    The tests intentionally exercise `rafeeq.agent.graph`; this fixture only
    stubs tracing so telemetry setup does not leak into local/CI test runs.
    """

    with tracing_disabled():
        from rafeeq.agent import graph

        yield graph


@pytest.fixture(scope="session")
def router_graph(rafeeq_graph):
    """Alias for tests that specifically exercise supervisor routing."""

    return rafeeq_graph


@pytest.fixture
def graph_verbose(request):
    """Whether graph run reports should be printed during tests."""

    return request.config.getoption("graph_verbose")


@pytest.fixture
def graph_report_printer(request):
    """Printer that works with pytest capture when --graph-verbose is enabled."""

    if not request.config.getoption("graph_verbose"):
        return print

    capture = request.getfixturevalue("capfd")

    def write_report(report):
        with capture.disabled():
            print(report)

    return write_report


@pytest.fixture
def graph_output_dir(request):
    """Per-test artifact directory derived from --graph-output-dir."""

    output_root = request.config.getoption("graph_output_dir")
    if not output_root:
        return None
    return Path(output_root) / _safe_artifact_name(request.node.nodeid)


@pytest.fixture
def llm_runs(request):
    """Number of stochastic trials to run for each LLM routing case."""

    runs = request.config.getoption("llm_runs")
    if runs < 1:
        raise pytest.UsageError("--llm-runs must be at least 1.")
    return runs


@pytest.fixture
def router_runner(router_graph, graph_verbose, graph_report_printer, graph_output_dir):
    """RouterScenarioRunner fixture used by deterministic and LLM routing tests."""
    return RouterScenarioRunner(
        router_graph,
        verbose=graph_verbose,
        printer=graph_report_printer,
        output_dir=graph_output_dir,
    )


def _safe_artifact_name(value):
    """Turn a pytest node id into a filesystem-safe directory name."""

    safe_name = re.sub(r"[^a-zA-Z0-9_.-]+", "-", value).strip("-")
    return safe_name or "graph-run"
