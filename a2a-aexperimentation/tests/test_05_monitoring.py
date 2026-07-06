"""
Test Stage 5: Through Monitoring Agent

This test creates a graph through the Monitoring stage.
Tests Stages 0-5 + Stage 6 (Monitoring).
Includes Gate 1 approval bypass for testing.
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


class TestThroughMonitoringGraph:
    """Test graph through Monitoring stage."""
    
    @pytest.fixture
    def graph(self):
        """Build graph through monitoring with auto-approval."""
        graph = StateGraph(ExperimentationState)
        
        # Add nodes
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._auto_approve_gate_1)
        graph.add_node("monitoring", MonitoringAgent())
        
        # Set flow
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", END)
        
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
    
    def test_monitoring_agent_in_history(self, graph, sample_input):
        """Test that monitoring agent is in history."""
        result = graph.invoke(sample_input)
        assert "monitoring_agent" in result.get("agent_history", [])
    
    def test_sample_sizes_tracked(self, graph, sample_input):
        """Test that actual sample sizes are tracked."""
        result = graph.invoke(sample_input)
        assert "actual_sample_sizes" in result
    
    def test_srm_check_performed(self, graph, sample_input):
        """Test that SRM check is performed."""
        result = graph.invoke(sample_input)
        assert "srm_detected" in result
        assert isinstance(result["srm_detected"], bool)
    
    def test_compliance_rate_calculated(self, graph, sample_input):
        """Test that compliance rate is calculated."""
        result = graph.invoke(sample_input)
        assert "compliance_rate" in result
        assert 0 <= result["compliance_rate"] <= 1
    
    def test_data_quality_score_calculated(self, graph, sample_input):
        """Test that data quality score is calculated."""
        result = graph.invoke(sample_input)
        assert "data_quality_score" in result
        assert 0 <= result["data_quality_score"] <= 1
    
    def test_monitoring_alerts_generated(self, graph, sample_input):
        """Test that monitoring alerts list is created."""
        result = graph.invoke(sample_input)
        assert "monitoring_alerts" in result
        assert isinstance(result["monitoring_alerts"], list)
    
    def test_stop_recommendation_made(self, graph, sample_input):
        """Test that stop recommendation is made."""
        result = graph.invoke(sample_input)
        assert "stop_recommendation" in result
        assert isinstance(result["stop_recommendation"], bool)
    
    def test_experiment_data_prepared(self, graph, sample_input):
        """Test that experiment data is prepared for inference."""
        result = graph.invoke(sample_input)
        assert "experiment_data" in result
    
    def test_stage_advances_to_inference(self, graph, sample_input):
        """Test that workflow stage advances to 7 (Inference)."""
        result = graph.invoke(sample_input)
        assert result["workflow_stage"] == 7


class TestMonitoringAlerts:
    """Test monitoring alert scenarios."""
    
    @pytest.fixture
    def monitoring_agent(self):
        return MonitoringAgent()
    
    def test_srm_detection(self, monitoring_agent):
        """Test SRM detection directly."""
        result = monitoring_agent.detect_srm(
            observed_control=5000,
            observed_treatment=5500,  # Significant imbalance
            expected_ratio=0.5,
        )
        # With 10% imbalance, SRM might be detected
        assert "srm_detected" in result
        assert "p_value" in result
    
    def test_no_srm_balanced(self, monitoring_agent):
        """Test no SRM with balanced samples."""
        result = monitoring_agent.detect_srm(
            observed_control=5000,
            observed_treatment=5010,  # Very close to 50/50
            expected_ratio=0.5,
        )
        # Should not detect SRM
        assert result["srm_detected"] == False
    
    def test_guardrail_check(self, monitoring_agent):
        """Test guardrail checking."""
        guardrail_data = {
            "revenue": {
                "control_mean": 100,
                "treatment_mean": 95,  # 5% drop
                "se": 2,
            },
        }
        result = monitoring_agent.check_guardrails(guardrail_data)
        # 5% drop should trigger at least a warning
        assert "guardrail_results" in result


class TestMonitoringWithConditionalStop:
    """Test monitoring with conditional stop on critical issues."""
    
    @pytest.fixture
    def graph_with_stop(self):
        """Build graph with stop condition."""
        graph = StateGraph(ExperimentationState)
        
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._auto_approve_gate_1)
        graph.add_node("monitoring", MonitoringAgent())
        
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        
        # Conditional routing based on stop recommendation
        graph.add_conditional_edges(
            "monitoring",
            self._route_after_monitoring,
            {
                "continue": END,
                "stop": END,
            }
        )
        
        return graph.compile()
    
    def _auto_approve_gate_1(self, state: ExperimentationState) -> ExperimentationState:
        state["human_approvals"] = state.get("human_approvals", {})
        state["human_approvals"]["gate1_design"] = True
        return state
    
    def _route_after_monitoring(
        self, 
        state: ExperimentationState
    ) -> Literal["continue", "stop"]:
        if state.get("stop_recommendation", False):
            return "stop"
        return "continue"
    
    def test_continues_on_healthy_experiment(self, graph_with_stop):
        """Test that healthy experiment continues."""
        input_state = {
            "business_question": "Test new feature",
            "constraints": {"can_randomize": True},
        }
        result = graph_with_stop.invoke(input_state)
        # Should complete without errors
        assert result is not None


class TestMonitoringNaturalLanguage:
    """Test monitoring with natural language inputs."""

    @staticmethod
    def _auto_approve_gate_1(state):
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
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._auto_approve_gate_1)
        graph.add_node("monitoring", MonitoringAgent())
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", END)
        return graph.compile()

    def test_checkout_nl_monitoring(self, graph):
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
        assert "actual_sample_sizes" in result
        assert isinstance(result.get("compliance_rate", 0), float)
        assert 0 <= result.get("data_quality_score", 0) <= 1
        assert result["workflow_stage"] == 7


if __name__ == "__main__":
    pytest.main([__file__, "-v"])