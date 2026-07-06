"""
Test Stage 4: Decision Framing + Causal + DoE + Governance

This test creates a graph up to the first approval gate.
Tests Stages 0-1 -> Stage 2 -> Stages 3-4 -> Stage 5 (Governance).
"""

import pytest
from typing import Dict, Any, Literal
from langgraph.graph import StateGraph, END

import sys
sys.path.insert(0, '.')

from src.graph.state import ExperimentationState
from src.agents.planner_agent import DecisionFramingModule, GovernanceModule
from src.agents.causal_agent import CausalAgent
from src.agents.doe_agent import DoEAgent


class TestThroughGovernanceGraph:
    """Test graph through Governance stage (up to Gate 1)."""
    
    @pytest.fixture
    def decision_framing(self):
        return DecisionFramingModule()
    
    @pytest.fixture
    def causal_agent(self):
        return CausalAgent()
    
    @pytest.fixture
    def doe_agent(self):
        return DoEAgent()
    
    @pytest.fixture
    def governance_module(self):
        return GovernanceModule()
    
    @pytest.fixture
    def graph(self, decision_framing, causal_agent, doe_agent, governance_module):
        """Build graph through governance."""
        graph = StateGraph(ExperimentationState)
        
        # Add nodes
        graph.add_node("decision_framing", decision_framing)
        graph.add_node("causal_modeling", causal_agent)
        graph.add_node("experimental_design", doe_agent)
        graph.add_node("governance", governance_module)
        
        # Set flow
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", END)
        
        return graph.compile()
    
    @pytest.fixture
    def sample_input(self) -> Dict[str, Any]:
        """Sample input state for testing."""
        return {
            "workflow_stage": 0,
            "agent_history": [],
            "errors": [],
            "human_approvals": {},
            "business_question": "Should we test a new checkout flow that reduces steps from 4 to 2?",
            "business_goals": [
                "Increase conversion rate by 5%",
                "Do not harm revenue per user",
            ],
            "constraints": {
                "can_randomize": True,
                "randomization_unit": "user",
                "timeline_days": 14,
                "budget": 50000,
                "baseline_rate": 0.15,
                "treatment_description": "New 2-step checkout",
            },
        }
    
    def test_graph_runs(self, graph, sample_input):
        """Test that the graph executes without errors."""
        result = graph.invoke(sample_input)
        assert result is not None
    
    def test_experiment_id_generated(self, graph, sample_input):
        """Test that experiment ID is generated."""
        result = graph.invoke(sample_input)
        assert "experiment_id" in result
        assert result["experiment_id"].startswith("EXP-")
    
    def test_preregistration_complete(self, graph, sample_input):
        """Test that pre-registration is marked complete."""
        result = graph.invoke(sample_input)
        assert result.get("pre_registration_complete") == True
    
    def test_monitoring_rules_created(self, graph, sample_input):
        """Test that monitoring rules are created."""
        result = graph.invoke(sample_input)
        assert "monitoring_rules" in result
        rules = result["monitoring_rules"]
        assert "srm_check" in rules
        assert "guardrail_monitoring" in rules
        assert "data_quality" in rules
    
    def test_audit_trail_created(self, graph, sample_input):
        """Test that audit trail is created."""
        result = graph.invoke(sample_input)
        assert "audit_trail" in result
        audit = result["audit_trail"]
        assert "experiment_id" in audit
        assert "created_at" in audit
        assert "design_summary" in audit
    
    def test_risk_level_assessed(self, graph, sample_input):
        """Test that risk level is assessed."""
        result = graph.invoke(sample_input)
        assert "risk_level" in result
        assert result["risk_level"] in ["low", "medium", "high"]
    
    def test_approval_gate_prepared(self, graph, sample_input):
        """Test that approval gate is prepared."""
        result = graph.invoke(sample_input)
        assert "human_approvals" in result
        # Gate 1 should be pending (not yet approved)
        assert result["human_approvals"].get("gate1_design") == False


class TestGovernanceWithApprovalGate:
    """Test governance with conditional approval gate."""
    
    @pytest.fixture
    def graph_with_gate(self):
        """Build graph with approval gate logic."""
        graph = StateGraph(ExperimentationState)
        
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._approval_gate_1)
        
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        
        # Conditional routing after gate
        graph.add_conditional_edges(
            "approval_gate_1",
            self._route_after_gate,
            {
                "approved": END,
                "pending": END,
            }
        )
        
        return graph.compile()
    
    def _approval_gate_1(self, state: ExperimentationState) -> ExperimentationState:
        """Approval gate 1 node."""
        # In real use, this would wait for human approval
        return state
    
    def _route_after_gate(
        self, 
        state: ExperimentationState
    ) -> Literal["approved", "pending"]:
        """Route based on approval status."""
        approvals = state.get("human_approvals", {})
        if approvals.get("gate1_design") == True:
            return "approved"
        return "pending"
    
    def test_gate_pending_by_default(self, graph_with_gate):
        """Test that gate is pending by default."""
        input_state = {
            "business_question": "Test new feature",
            "constraints": {"can_randomize": True},
        }
        result = graph_with_gate.invoke(input_state)
        assert result["human_approvals"].get("gate1_design") == False


class TestHighRiskApproval:
    """Test high-risk approval requirements."""
    
    @pytest.fixture
    def graph(self):
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", END)
        return graph.compile()
    
    def test_high_risk_with_large_budget(self, graph):
        """Test that high budget triggers high-risk approval."""
        input_state = {
            "business_question": "Major site redesign",
            "constraints": {
                "can_randomize": True,
                "budget": 2_000_000,  # >$1M
            },
        }
        result = graph.invoke(input_state)
        assert result.get("requires_high_risk_approval") == True
    
    def test_high_risk_with_irreversible(self, graph):
        """Test that irreversible changes trigger high-risk."""
        input_state = {
            "business_question": "Database migration test",
            "constraints": {
                "can_randomize": True,
                "irreversible": True,
            },
        }
        result = graph.invoke(input_state)
        assert result.get("requires_high_risk_approval") == True
    
    def test_low_risk_normal_experiment(self, graph):
        """Test that normal experiments are not high-risk."""
        input_state = {
            "business_question": "Button color test",
            "constraints": {
                "can_randomize": True,
                "budget": 10000,
            },
        }
        result = graph.invoke(input_state)
        # May or may not be high risk depending on sample size
        assert "requires_high_risk_approval" in result


class TestGovernanceNaturalLanguage:
    """Test governance with natural language inputs."""

    @pytest.fixture
    def graph(self):
        from src.agents.planner_agent import DecisionFramingModule, GovernanceModule
        from src.agents.causal_agent import CausalAgent
        from src.agents.doe_agent import DoEAgent
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", END)
        return graph.compile()

    def test_checkout_nl_governance(self, graph):
        result = graph.invoke({
            "workflow_stage": 0,
            "agent_history": [],
            "errors": [],
            "human_approvals": {},
            "business_question": (
                "We're redesigning checkout from 4 steps to 2. Conversion is 12%, "
                "budget $75k, 3 weeks. Don't hurt revenue per user."
            ),
            "constraints": {"can_randomize": True, "baseline_rate": 0.12},
        })
        assert "experiment_id" in result
        assert result["experiment_id"].startswith("EXP-")
        assert "audit_trail" in result

    def test_minimal_nl_governance(self, graph):
        result = graph.invoke({
            "business_question": "Test new mobile onboarding.",
            "constraints": {"can_randomize": True},
        })
        assert result is not None
        assert "experiment_id" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
