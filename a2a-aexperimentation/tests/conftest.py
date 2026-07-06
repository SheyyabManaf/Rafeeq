"""
Pytest configuration and shared fixtures for experimentation tests.
"""

import pytest
import sys
from typing import Dict, Any
from datetime import datetime

# Add src to path
sys.path.insert(0, '.')

from src.graph.state import ExperimentationState


@pytest.fixture
def base_input_state() -> Dict[str, Any]:
    """Base input state with minimal required fields."""
    return {
        "workflow_stage": 0,
        "agent_history": [],
        "errors": [],
        "human_approvals": {},
        "business_question": "Should we test a new feature?",
        "constraints": {"can_randomize": True},
    }


@pytest.fixture
def full_input_state() -> Dict[str, Any]:
    """Complete input state with all typical fields."""
    return {
        "workflow_stage": 0,
        "agent_history": [],
        "errors": [],
        "human_approvals": {},
        "approval_timestamps": {},
        "business_question": "Should we test a new checkout flow to improve conversion?",
        "business_goals": ["Increase conversion rate by 5%", "Maintain revenue stability"],
        "constraints": {
            "can_randomize": True,
            "randomization_unit": "user",
            "timeline_days": 14,
            "budget": 50000,
            "baseline_rate": 0.15,
            "max_sample_size": 100000,
        },
        "sla_requirements": {
            "max_latency_ms": 200,
            "min_uptime": 0.999,
        },
        "stakeholders": ["product_manager", "engineering_lead", "data_science"],
    }


@pytest.fixture
def ecommerce_experiment_state() -> Dict[str, Any]:
    """State for e-commerce experiment scenario."""
    return {
        "workflow_stage": 0,
        "agent_history": [],
        "errors": [],
        "human_approvals": {},
        "business_question": "Will a new checkout page design increase conversion rate?",
        "business_goals": [
            "Increase checkout conversion by 3%",
            "Reduce cart abandonment by 5%",
        ],
        "constraints": {
            "can_randomize": True,
            "randomization_unit": "user",
            "timeline_days": 21,
            "budget": 75000,
            "baseline_rate": 0.12,
        },
    }


@pytest.fixture
def geo_experiment_state() -> Dict[str, Any]:
    """State for geo-based experiment scenario."""
    return {
        "workflow_stage": 0,
        "agent_history": [],
        "errors": [],
        "human_approvals": {},
        "business_question": "Will a pricing change increase revenue in test markets?",
        "business_goals": ["Increase revenue by 5%"],
        "constraints": {
            "can_randomize": False,
            "randomization_unit": "geo",
            "timeline_days": 60,
            "budget": 100000,
            "baseline_rate": None,
            "treatment_geos": ["CA", "TX", "FL"],
            "control_geos": ["NY", "IL", "PA"],
        },
    }


@pytest.fixture
def quasi_experiment_state() -> Dict[str, Any]:
    """State for quasi-experimental design scenario."""
    return {
        "workflow_stage": 0,
        "agent_history": [],
        "errors": [],
        "human_approvals": {},
        "business_question": "What was the impact of the policy change on user behavior?",
        "business_goals": ["Measure policy impact"],
        "constraints": {
            "can_randomize": False,
            "has_pre_post_data": True,
            "has_control_group": True,
            "timeline_days": 90,
        },
    }


# ── Natural Language input fixtures (production-like) ────────────────────

@pytest.fixture
def nl_checkout_input() -> Dict[str, Any]:
    """Natural language input for checkout conversion experiment."""
    return {
        "workflow_stage": 0,
        "agent_history": [],
        "errors": [],
        "business_question": (
            "We're thinking about redesigning our checkout page from 4 steps to 2. "
            "Currently our conversion rate is around 12%. We'd like to see at least a "
            "3% improvement. Budget is $75k and we need results in 3 weeks. "
            "Make sure we don't hurt revenue per user or average order value."
        ),
        "business_goals": [],
        "constraints": {"can_randomize": True},
    }


@pytest.fixture
def nl_pricing_input() -> Dict[str, Any]:
    """Natural language input for a pricing experiment."""
    return {
        "workflow_stage": 0,
        "agent_history": [],
        "errors": [],
        "business_question": (
            "We want to test a 10% price increase on our premium plan in select "
            "markets. We can't randomize individual users because of legal constraints, "
            "so we'll need to do this by geography. Test markets would be CA, TX, FL "
            "and control markets NY, IL, PA. We have about $100k budget and can run "
            "for 2 months. Main metric is revenue, don't harm subscriber retention."
        ),
        "business_goals": [],
        "constraints": {
            "can_randomize": False,
            "randomization_unit": "geo",
        },
    }


@pytest.fixture
def nl_minimal_input() -> Dict[str, Any]:
    """Deliberately vague natural language input — system must use defaults."""
    return {
        "workflow_stage": 0,
        "agent_history": [],
        "errors": [],
        "business_question": (
            "We want to test a new onboarding flow for our mobile app."
        ),
        "business_goals": [],
        "constraints": {"can_randomize": True},
    }


# ── Progress message assertion helpers ───────────────────────────────────

def assert_has_progress_messages(state: Dict[str, Any], min_count: int = 1):
    """Assert that progress messages were emitted."""
    messages = state.get("progress_messages", [])
    assert len(messages) >= min_count, (
        f"Expected at least {min_count} progress messages, got {len(messages)}"
    )


def assert_progress_stages(state: Dict[str, Any], expected_stages: list):
    """Assert progress messages were emitted for specific stages."""
    messages = state.get("progress_messages", [])
    stages_seen = {m.get("stage") for m in messages}
    for stage in expected_stages:
        assert stage in stages_seen, (
            f"Expected progress message for stage {stage}, "
            f"but only saw stages: {stages_seen}"
        )


# Auto-approval gate helpers
def auto_approve_gate_1(state: ExperimentationState) -> ExperimentationState:
    """Auto-approve gate 1 for testing."""
    state = dict(state)
    state["human_approvals"] = state.get("human_approvals", {})
    state["human_approvals"]["gate1_design"] = True
    state["approval_timestamps"] = state.get("approval_timestamps", {})
    state["approval_timestamps"]["gate1_design"] = datetime.utcnow().isoformat()
    return state


def auto_approve_gate_2(state: ExperimentationState) -> ExperimentationState:
    """Auto-approve gate 2 for testing."""
    state = dict(state)
    state["human_approvals"] = state.get("human_approvals", {})
    state["human_approvals"]["gate2_analysis"] = True
    state["approval_timestamps"] = state.get("approval_timestamps", {})
    state["approval_timestamps"]["gate2_analysis"] = datetime.utcnow().isoformat()
    return state


def auto_approve_all_gates(state: ExperimentationState) -> ExperimentationState:
    """Auto-approve all gates for testing."""
    state = dict(state)
    state["human_approvals"] = {
        "gate1_design": True,
        "gate2_analysis": True,
        "high_risk": True,
    }
    state["approval_timestamps"] = {
        "gate1_design": datetime.utcnow().isoformat(),
        "gate2_analysis": datetime.utcnow().isoformat(),
        "high_risk": datetime.utcnow().isoformat(),
    }
    return state
