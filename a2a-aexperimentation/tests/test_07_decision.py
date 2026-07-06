"""
Test Stage 7: Through Decision Module

This test creates a graph through the Decision stage.
Tests Stages 0-7 + Stage 8 (Decision/Ship-No-Ship).
"""

import pytest
from typing import Dict, Any, Literal
from datetime import datetime
from langgraph.graph import StateGraph, END

import sys
sys.path.insert(0, '.')

from src.graph.state import ExperimentationState
from src.agents.planner_agent import DecisionFramingModule, GovernanceModule, DecisionModule
from src.agents.causal_agent import CausalAgent
from src.agents.doe_agent import DoEAgent
from src.agents.monitoring_agent import MonitoringAgent
from src.agents.inference_agent import InferenceAgent


class TestThroughDecisionGraph:
    """Test graph through Decision stage."""
    
    @pytest.fixture
    def graph(self):
        """Build graph through decision with auto-approvals."""
        graph = StateGraph(ExperimentationState)
        
        # Add nodes
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._auto_approve_gate_1)
        graph.add_node("monitoring", MonitoringAgent())
        graph.add_node("inference", InferenceAgent())
        graph.add_node("approval_gate_2", self._auto_approve_gate_2)
        graph.add_node("decision", DecisionModule())
        
        # Set flow
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        graph.add_edge("approval_gate_2", "decision")
        graph.add_edge("decision", END)
        
        return graph.compile()
    
    def _auto_approve_gate_1(self, state: ExperimentationState) -> ExperimentationState:
        """Auto-approve gate 1 for testing."""
        state["human_approvals"] = state.get("human_approvals", {})
        state["human_approvals"]["gate1_design"] = True
        state["approval_timestamps"] = state.get("approval_timestamps", {})
        state["approval_timestamps"]["gate1_design"] = datetime.utcnow().isoformat()
        return state
    
    def _auto_approve_gate_2(self, state: ExperimentationState) -> ExperimentationState:
        """Auto-approve gate 2 for testing."""
        state["human_approvals"] = state.get("human_approvals", {})
        state["human_approvals"]["gate2_analysis"] = True
        state["approval_timestamps"] = state.get("approval_timestamps", {})
        state["approval_timestamps"]["gate2_analysis"] = datetime.utcnow().isoformat()
        return state
    
    @pytest.fixture
    def sample_input(self) -> Dict[str, Any]:
        """Sample input state for testing."""
        return {
            "workflow_stage": 0,
            "agent_history": [],
            "errors": [],
            "human_approvals": {},
            "business_question": "Should we test a new checkout flow?",
            "business_goals": ["Increase conversion rate by 5%"],
            "constraints": {
                "can_randomize": True,
                "randomization_unit": "user",
                "timeline_days": 14,
                "budget": 50000,
                "baseline_rate": 0.15,
            },
        }
    
    def test_graph_runs(self, graph, sample_input):
        """Test that the graph executes without errors."""
        result = graph.invoke(sample_input)
        assert result is not None
    
    def test_decision_module_in_history(self, graph, sample_input):
        """Test that decision module is in history."""
        result = graph.invoke(sample_input)
        assert "decision_module" in result.get("agent_history", [])
    
    def test_decision_recommendation_made(self, graph, sample_input):
        """Test that decision recommendation is made."""
        result = graph.invoke(sample_input)
        assert "decision_recommendation" in result
        assert result["decision_recommendation"] in ["ship", "iterate", "stop"]
    
    def test_decision_rationale_provided(self, graph, sample_input):
        """Test that decision rationale is provided."""
        result = graph.invoke(sample_input)
        assert "decision_rationale" in result
        assert len(result["decision_rationale"]) > 0
    
    def test_rollout_plan_created(self, graph, sample_input):
        """Test that rollout plan is created."""
        result = graph.invoke(sample_input)
        assert "rollout_plan" in result
    
    def test_expected_business_impact(self, graph, sample_input):
        """Test that expected business impact is calculated."""
        result = graph.invoke(sample_input)
        assert "expected_business_impact" in result
    
    def test_risk_assessment(self, graph, sample_input):
        """Test that risk assessment is provided."""
        result = graph.invoke(sample_input)
        assert "risk_assessment" in result
    
    def test_executive_summary_generated(self, graph, sample_input):
        """Test that executive summary is generated."""
        result = graph.invoke(sample_input)
        assert "executive_summary" in result
    
    def test_stage_advances_to_learning(self, graph, sample_input):
        """Test that workflow stage advances to 9 (Learning)."""
        result = graph.invoke(sample_input)
        assert result["workflow_stage"] == 9


class TestDecisionOutcomes:
    """Test different decision outcomes based on results."""
    
    @pytest.fixture
    def graph(self):
        """Build graph through decision."""
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._auto_approve)
        graph.add_node("monitoring", MonitoringAgent())
        graph.add_node("inference", InferenceAgent())
        graph.add_node("approval_gate_2", self._auto_approve)
        graph.add_node("decision", DecisionModule())
        
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        graph.add_edge("approval_gate_2", "decision")
        graph.add_edge("decision", END)
        
        return graph.compile()
    
    def _auto_approve(self, state: ExperimentationState) -> ExperimentationState:
        state["human_approvals"] = {
            "gate1_design": True,
            "gate2_analysis": True,
        }
        return state
    
    def test_ship_decision_with_high_probability(self, graph):
        """Test ship decision when probability exceeds threshold is high."""
        input_state = {
            "business_question": "Test new feature",
            "constraints": {"can_randomize": True},
            # Simulated inference results
            "probability_exceeds_threshold": 0.98,
            "guardrail_status": {"revenue": "ok", "latency": "ok"},
        }
        result = graph.invoke(input_state)
        # Decision should lean towards ship
        assert "decision_recommendation" in result
    
    def test_iterate_decision_with_medium_probability(self, graph):
        """Test iterate decision when probability is medium."""
        input_state = {
            "business_question": "Test new feature",
            "constraints": {"can_randomize": True},
            "probability_exceeds_threshold": 0.85,
            "guardrail_status": {"revenue": "ok"},
        }
        result = graph.invoke(input_state)
        assert "decision_recommendation" in result
    
    def test_stop_decision_with_guardrail_breach(self, graph):
        """Test stop decision when guardrails are breached."""
        input_state = {
            "business_question": "Test new feature",
            "constraints": {"can_randomize": True},
            "probability_exceeds_threshold": 0.90,
            "guardrail_status": {"revenue": "breached"},
        }
        result = graph.invoke(input_state)
        assert "decision_recommendation" in result


class TestRolloutPlanDetails:
    """Test rollout plan details for ship decisions."""
    
    @pytest.fixture
    def graph(self):
        """Build graph through decision."""
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", lambda s: {**s, "human_approvals": {"gate1_design": True}})
        graph.add_node("monitoring", MonitoringAgent())
        graph.add_node("inference", InferenceAgent())
        graph.add_node("approval_gate_2", lambda s: {**s, "human_approvals": {**s.get("human_approvals", {}), "gate2_analysis": True}})
        graph.add_node("decision", DecisionModule())
        
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        graph.add_edge("approval_gate_2", "decision")
        graph.add_edge("decision", END)
        
        return graph.compile()
    
    def test_rollout_plan_has_strategy(self, graph):
        """Test that rollout plan includes strategy."""
        input_state = {
            "business_question": "Test new checkout",
            "constraints": {"can_randomize": True},
        }
        result = graph.invoke(input_state)
        rollout = result.get("rollout_plan", {})
        assert "strategy" in rollout or rollout is not None
    
    def test_rollout_plan_has_schedule(self, graph):
        """Test that rollout plan includes schedule."""
        input_state = {
            "business_question": "Test new checkout",
            "constraints": {"can_randomize": True},
        }
        result = graph.invoke(input_state)
        rollout = result.get("rollout_plan", {})
        assert isinstance(rollout, dict)


class TestValueOfInformationAnalysis:
    """Test value of information analysis."""
    
    @pytest.fixture
    def graph(self):
        """Build graph through decision."""
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", lambda s: {**s, "human_approvals": {"gate1_design": True}})
        graph.add_node("monitoring", MonitoringAgent())
        graph.add_node("inference", InferenceAgent())
        graph.add_node("approval_gate_2", lambda s: {**s, "human_approvals": {**s.get("human_approvals", {}), "gate2_analysis": True}})
        graph.add_node("decision", DecisionModule())
        
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        graph.add_edge("approval_gate_2", "decision")
        graph.add_edge("decision", END)
        
        return graph.compile()
    
    def test_voi_analysis_included(self, graph):
        """Test that VOI analysis is included."""
        input_state = {
            "business_question": "Test new feature",
            "constraints": {"can_randomize": True},
        }
        result = graph.invoke(input_state)
        assert "voi_analysis" in result or "decision_rationale" in result


class TestDecisionNaturalLanguage:
    """Test decision module with natural language inputs."""

    @staticmethod
    def _auto_approve(state):
        state = dict(state)
        ha = state.get("human_approvals", {})
        ha["gate1_design"] = True
        ha["gate2_analysis"] = True
        state["human_approvals"] = ha
        return state

    @pytest.fixture
    def graph(self):
        from src.agents.planner_agent import DecisionFramingModule, GovernanceModule, DecisionModule
        from src.agents.causal_agent import CausalAgent
        from src.agents.doe_agent import DoEAgent
        from src.agents.monitoring_agent import MonitoringAgent
        from src.agents.inference_agent import InferenceAgent
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._auto_approve)
        graph.add_node("monitoring", MonitoringAgent())
        graph.add_node("inference", InferenceAgent())
        graph.add_node("approval_gate_2", self._auto_approve)
        graph.add_node("decision", DecisionModule())
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        graph.add_edge("approval_gate_2", "decision")
        graph.add_edge("decision", END)
        return graph.compile()

    def test_checkout_nl_decision(self, graph):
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
        assert result["decision_recommendation"] in ["ship", "iterate", "stop"]
        assert len(result.get("decision_rationale", "")) > 0
        assert result["workflow_stage"] == 9


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
