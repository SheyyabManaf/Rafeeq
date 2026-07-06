"""
Test Stage 6: Through Inference Agent

This test creates a graph through the Inference stage.
Tests Stages 0-6 + Stage 7 (Inference/Analysis).
"""

import pytest
from typing import Dict, Any, Literal
from datetime import datetime
from langgraph.graph import StateGraph, END

import sys
sys.path.insert(0, '.')

from src.graph.state import ExperimentationState
from src.agents.planner_agent import DecisionFramingModule, GovernanceModule
from src.agents.causal_agent import CausalAgent
from src.agents.doe_agent import DoEAgent
from src.agents.monitoring_agent import MonitoringAgent
from src.agents.inference_agent import InferenceAgent


class TestThroughInferenceGraph:
    """Test graph through Inference stage."""
    
    @pytest.fixture
    def graph(self):
        """Build graph through inference with auto-approval."""
        graph = StateGraph(ExperimentationState)
        
        # Add nodes
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._auto_approve_gate_1)
        graph.add_node("monitoring", MonitoringAgent())
        graph.add_node("inference", InferenceAgent())
        
        # Set flow
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", END)
        
        return graph.compile()
    
    def _auto_approve_gate_1(self, state: ExperimentationState) -> ExperimentationState:
        """Auto-approve gate 1 for testing."""
        state["human_approvals"] = state.get("human_approvals", {})
        state["human_approvals"]["gate1_design"] = True
        state["approval_timestamps"] = state.get("approval_timestamps", {})
        state["approval_timestamps"]["gate1_design"] = datetime.utcnow().isoformat()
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
    
    def test_inference_agent_in_history(self, graph, sample_input):
        """Test that inference agent is in history."""
        result = graph.invoke(sample_input)
        assert "inference_agent" in result.get("agent_history", [])
    
    def test_primary_estimate_calculated(self, graph, sample_input):
        """Test that primary estimate is calculated."""
        result = graph.invoke(sample_input)
        assert "primary_estimate" in result
        assert isinstance(result["primary_estimate"], (int, float))
    
    def test_standard_error_calculated(self, graph, sample_input):
        """Test that standard error is calculated."""
        result = graph.invoke(sample_input)
        assert "standard_error" in result
        assert result["standard_error"] > 0
    
    def test_confidence_interval_calculated(self, graph, sample_input):
        """Test that confidence interval is calculated."""
        result = graph.invoke(sample_input)
        assert "confidence_interval" in result
        ci = result["confidence_interval"]
        assert len(ci) == 2
        assert ci[0] < ci[1]  # Lower < Upper
    
    def test_p_value_calculated(self, graph, sample_input):
        """Test that p-value is calculated."""
        result = graph.invoke(sample_input)
        assert "p_value" in result
        assert 0 <= result["p_value"] <= 1
    
    def test_probability_exceeds_threshold(self, graph, sample_input):
        """Test that probability exceeds threshold is calculated."""
        result = graph.invoke(sample_input)
        assert "probability_exceeds_threshold" in result
        assert 0 <= result["probability_exceeds_threshold"] <= 1
    
    def test_guardrail_status_reported(self, graph, sample_input):
        """Test that guardrail status is reported."""
        result = graph.invoke(sample_input)
        assert "guardrail_status" in result
    
    def test_diagnostic_results_reported(self, graph, sample_input):
        """Test that diagnostic results are reported."""
        result = graph.invoke(sample_input)
        assert "diagnostic_results" in result
    
    def test_heterogeneity_analysis(self, graph, sample_input):
        """Test that heterogeneity analysis is performed."""
        result = graph.invoke(sample_input)
        assert "effect_heterogeneity" in result
    
    def test_stage_advances_to_decision(self, graph, sample_input):
        """Test that workflow stage advances to 8 (Decision)."""
        result = graph.invoke(sample_input)
        assert result["workflow_stage"] == 8


class TestInferenceWithDifferentParadigms:
    """Test inference agent with different analysis paradigms."""
    
    @pytest.fixture
    def graph(self):
        """Build graph through inference."""
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._auto_approve)
        graph.add_node("monitoring", MonitoringAgent())
        graph.add_node("inference", InferenceAgent())
        
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", END)
        
        return graph.compile()
    
    def _auto_approve(self, state: ExperimentationState) -> ExperimentationState:
        state["human_approvals"] = {"gate1_design": True}
        return state
    
    def test_frequentist_inference(self, graph):
        """Test with frequentist paradigm."""
        input_state = {
            "business_question": "Test new feature",
            "constraints": {"can_randomize": True},
            "paradigm": "frequentist",
        }
        result = graph.invoke(input_state)
        assert "p_value" in result
        assert "confidence_interval" in result
    
    def test_bayesian_inference(self, graph):
        """Test with Bayesian paradigm."""
        input_state = {
            "business_question": "Test new feature",
            "constraints": {"can_randomize": True},
            "paradigm": "bayesian",
        }
        result = graph.invoke(input_state)
        assert "probability_exceeds_threshold" in result


class TestInferenceWithApprovalGate2:
    """Test inference with approval gate 2."""
    
    @pytest.fixture
    def graph_with_gate(self):
        """Build graph with approval gate 2."""
        graph = StateGraph(ExperimentationState)
        
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._auto_approve_gate_1)
        graph.add_node("monitoring", MonitoringAgent())
        graph.add_node("inference", InferenceAgent())
        graph.add_node("approval_gate_2", self._approval_gate_2)
        
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        
        graph.add_conditional_edges(
            "approval_gate_2",
            self._route_after_gate_2,
            {
                "approved": END,
                "pending": END,
            }
        )
        
        return graph.compile()
    
    def _auto_approve_gate_1(self, state: ExperimentationState) -> ExperimentationState:
        state["human_approvals"] = state.get("human_approvals", {})
        state["human_approvals"]["gate1_design"] = True
        return state
    
    def _approval_gate_2(self, state: ExperimentationState) -> ExperimentationState:
        """Gate 2 - analysis approval (not auto-approved)."""
        state["human_approvals"] = state.get("human_approvals", {})
        if "gate2_analysis" not in state["human_approvals"]:
            state["human_approvals"]["gate2_analysis"] = False
        return state
    
    def _route_after_gate_2(
        self, 
        state: ExperimentationState
    ) -> Literal["approved", "pending"]:
        if state.get("human_approvals", {}).get("gate2_analysis") == True:
            return "approved"
        return "pending"
    
    def test_gate_2_pending(self, graph_with_gate):
        """Test that gate 2 is pending by default."""
        input_state = {
            "business_question": "Test new feature",
            "constraints": {"can_randomize": True},
        }
        result = graph_with_gate.invoke(input_state)
        assert result["human_approvals"].get("gate2_analysis") == False


class TestInferenceNaturalLanguage:
    """Test inference with natural language inputs."""

    @staticmethod
    def _auto_approve(state):
        state = dict(state)
        state["human_approvals"] = state.get("human_approvals", {})
        state["human_approvals"]["gate1_design"] = True
        return state

    @pytest.fixture
    def graph(self):
        from src.agents.planner_agent import DecisionFramingModule, GovernanceModule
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
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", END)
        return graph.compile()

    def test_checkout_nl_inference(self, graph):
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
        assert isinstance(result.get("primary_estimate"), float)
        assert isinstance(result.get("standard_error"), float)
        assert result["standard_error"] > 0
        ci = result.get("confidence_interval")
        assert ci is not None and len(ci) == 2
        assert result["workflow_stage"] == 8


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
