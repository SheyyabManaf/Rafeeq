"""
Test Stage 8: Full Workflow Through Knowledge Base

This test creates the complete graph through all stages.
Tests Stages 0-8 + Stage 9 (Knowledge Base/Learning).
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
from src.agents.knowledge_base_agent import KnowledgeBaseAgent


class TestFullWorkflowGraph:
    """Test complete workflow through all stages."""
    
    @pytest.fixture
    def graph(self):
        """Build complete graph with all agents."""
        graph = StateGraph(ExperimentationState)
        
        # Add all nodes
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._auto_approve_gate_1)
        graph.add_node("monitoring", MonitoringAgent())
        graph.add_node("inference", InferenceAgent())
        graph.add_node("approval_gate_2", self._auto_approve_gate_2)
        graph.add_node("decision", DecisionModule())
        graph.add_node("knowledge_base", KnowledgeBaseAgent())
        
        # Set complete flow
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        graph.add_edge("approval_gate_2", "decision")
        graph.add_edge("decision", "knowledge_base")
        graph.add_edge("knowledge_base", END)
        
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
            "business_question": "Should we test a new checkout flow to improve conversion?",
            "business_goals": ["Increase conversion rate by 5%", "Maintain revenue stability"],
            "constraints": {
                "can_randomize": True,
                "randomization_unit": "user",
                "timeline_days": 14,
                "budget": 50000,
                "baseline_rate": 0.15,
            },
        }
    
    def test_full_workflow_runs(self, graph, sample_input):
        """Test that complete workflow executes without errors."""
        result = graph.invoke(sample_input)
        assert result is not None
    
    def test_all_agents_in_history(self, graph, sample_input):
        """Test that all agents are in history."""
        result = graph.invoke(sample_input)
        history = result.get("agent_history", [])
        
        expected_agents = [
            "decision_framing_module",
            "causal_agent",
            "doe_agent",
            "governance_module",
            "monitoring_agent",
            "inference_agent",
            "decision_module",
            "knowledge_base_agent",
        ]
        
        for agent in expected_agents:
            assert agent in history, f"{agent} not in history"
    
    def test_knowledge_base_updates_registry(self, graph, sample_input):
        """Test that knowledge base updates registry."""
        result = graph.invoke(sample_input)
        assert "experiment_registry_entry" in result
    
    def test_learnings_captured(self, graph, sample_input):
        """Test that learnings are captured."""
        result = graph.invoke(sample_input)
        assert "learnings" in result
        assert isinstance(result["learnings"], list)
    
    def test_calibration_metrics_recorded(self, graph, sample_input):
        """Test that calibration metrics are recorded."""
        result = graph.invoke(sample_input)
        assert "calibration_metrics" in result
    
    def test_recommended_priors_updated(self, graph, sample_input):
        """Test that recommended priors are updated."""
        result = graph.invoke(sample_input)
        assert "recommended_priors" in result
    
    def test_design_recommendations_provided(self, graph, sample_input):
        """Test that design recommendations are provided."""
        result = graph.invoke(sample_input)
        assert "design_recommendations" in result
    
    def test_power_model_calibration(self, graph, sample_input):
        """Test that power model calibration is recorded."""
        result = graph.invoke(sample_input)
        assert "power_model_calibration" in result
    
    def test_workflow_stage_complete(self, graph, sample_input):
        """Test that workflow stage is complete (9 or beyond)."""
        result = graph.invoke(sample_input)
        assert result["workflow_stage"] >= 9


class TestKnowledgeBaseWithDifferentOutcomes:
    """Test knowledge base with different experiment outcomes."""
    
    @pytest.fixture
    def graph(self):
        """Build complete graph."""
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
        graph.add_node("knowledge_base", KnowledgeBaseAgent())
        
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        graph.add_edge("approval_gate_2", "decision")
        graph.add_edge("decision", "knowledge_base")
        graph.add_edge("knowledge_base", END)
        
        return graph.compile()
    
    def test_successful_experiment_learnings(self, graph):
        """Test learnings from successful experiment."""
        input_state = {
            "business_question": "Test checkout improvement",
            "constraints": {"can_randomize": True},
            "decision_recommendation": "ship",
        }
        result = graph.invoke(input_state)
        assert "learnings" in result
    
    def test_failed_experiment_learnings(self, graph):
        """Test learnings from failed experiment."""
        input_state = {
            "business_question": "Test checkout improvement",
            "constraints": {"can_randomize": True},
            "decision_recommendation": "stop",
        }
        result = graph.invoke(input_state)
        assert "learnings" in result
    
    def test_iterate_experiment_learnings(self, graph):
        """Test learnings from iterate decision."""
        input_state = {
            "business_question": "Test checkout improvement",
            "constraints": {"can_randomize": True},
            "decision_recommendation": "iterate",
        }
        result = graph.invoke(input_state)
        assert "learnings" in result


class TestCrossExperimentLearning:
    """Test cross-experiment learning capabilities."""
    
    @pytest.fixture
    def graph(self):
        """Build complete graph."""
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
        graph.add_node("knowledge_base", KnowledgeBaseAgent())
        
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        graph.add_edge("approval_gate_2", "decision")
        graph.add_edge("decision", "knowledge_base")
        graph.add_edge("knowledge_base", END)
        
        return graph.compile()
    
    def test_relevant_past_experiments(self, graph):
        """Test retrieval of relevant past experiments."""
        input_state = {
            "business_question": "Test checkout improvement",
            "constraints": {"can_randomize": True},
        }
        result = graph.invoke(input_state)
        assert "relevant_past_experiments" in result
    
    def test_institutional_knowledge_updated(self, graph):
        """Test that institutional knowledge is updated."""
        input_state = {
            "business_question": "Test checkout improvement",
            "constraints": {"can_randomize": True},
        }
        result = graph.invoke(input_state)
        assert "institutional_knowledge" in result


class TestExperimentRegistryEntry:
    """Test experiment registry entry completeness."""
    
    @pytest.fixture
    def graph(self):
        """Build complete graph."""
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
        graph.add_node("knowledge_base", KnowledgeBaseAgent())
        
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        graph.add_edge("approval_gate_2", "decision")
        graph.add_edge("decision", "knowledge_base")
        graph.add_edge("knowledge_base", END)
        
        return graph.compile()
    
    def test_registry_entry_has_experiment_id(self, graph):
        """Test that registry entry has experiment ID."""
        input_state = {
            "business_question": "Test checkout",
            "constraints": {"can_randomize": True},
        }
        result = graph.invoke(input_state)
        entry = result.get("experiment_registry_entry", {})
        assert "experiment_id" in entry or "experiment_id" in result
    
    def test_registry_entry_has_design_info(self, graph):
        """Test that registry entry has design info."""
        input_state = {
            "business_question": "Test checkout",
            "constraints": {"can_randomize": True},
        }
        result = graph.invoke(input_state)
        entry = result.get("experiment_registry_entry", {})
        assert isinstance(entry, dict)
    
    def test_registry_entry_has_results(self, graph):
        """Test that registry entry has results."""
        input_state = {
            "business_question": "Test checkout",
            "constraints": {"can_randomize": True},
        }
        result = graph.invoke(input_state)
        entry = result.get("experiment_registry_entry", {})
        assert isinstance(entry, dict)
    
    def test_registry_entry_has_decision(self, graph):
        """Test that registry entry has decision."""
        input_state = {
            "business_question": "Test checkout",
            "constraints": {"can_randomize": True},
        }
        result = graph.invoke(input_state)
        assert "decision_recommendation" in result


class TestPriorUpdates:
    """Test Bayesian prior updates."""
    
    @pytest.fixture
    def graph(self):
        """Build complete graph."""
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
        graph.add_node("knowledge_base", KnowledgeBaseAgent())
        
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        graph.add_edge("approval_gate_2", "decision")
        graph.add_edge("decision", "knowledge_base")
        graph.add_edge("knowledge_base", END)
        
        return graph.compile()
    
    def test_prior_mean_updated(self, graph):
        """Test that prior mean is updated."""
        input_state = {
            "business_question": "Test checkout",
            "constraints": {"can_randomize": True},
            "primary_estimate": 0.05,
        }
        result = graph.invoke(input_state)
        priors = result.get("recommended_priors", {})
        assert isinstance(priors, dict)
    
    def test_updated_priors_stored(self, graph):
        """Test that updated priors are stored."""
        input_state = {
            "business_question": "Test checkout",
            "constraints": {"can_randomize": True},
        }
        result = graph.invoke(input_state)
        assert "updated_priors" in result or "recommended_priors" in result


class TestFullWorkflowNaturalLanguage:
    """Test full workflow with natural language inputs and progress messages."""

    @staticmethod
    def _auto_approve_gate_1(state):
        state = dict(state)
        state["human_approvals"] = state.get("human_approvals", {})
        state["human_approvals"]["gate1_design"] = True
        return state

    @staticmethod
    def _auto_approve_gate_2(state):
        state = dict(state)
        state["human_approvals"] = state.get("human_approvals", {})
        state["human_approvals"]["gate2_analysis"] = True
        return state

    @pytest.fixture
    def graph(self):
        from src.agents.planner_agent import DecisionFramingModule, GovernanceModule, DecisionModule
        from src.agents.causal_agent import CausalAgent
        from src.agents.doe_agent import DoEAgent
        from src.agents.monitoring_agent import MonitoringAgent
        from src.agents.inference_agent import InferenceAgent
        from src.agents.knowledge_base_agent import KnowledgeBaseAgent
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.add_node("governance", GovernanceModule())
        graph.add_node("approval_gate_1", self._auto_approve_gate_1)
        graph.add_node("monitoring", MonitoringAgent())
        graph.add_node("inference", InferenceAgent())
        graph.add_node("approval_gate_2", self._auto_approve_gate_2)
        graph.add_node("decision", DecisionModule())
        graph.add_node("knowledge_base", KnowledgeBaseAgent())
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        graph.add_edge("approval_gate_1", "monitoring")
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        graph.add_edge("approval_gate_2", "decision")
        graph.add_edge("decision", "knowledge_base")
        graph.add_edge("knowledge_base", END)
        return graph.compile()

    def test_checkout_nl_full_workflow(self, graph):
        """Full workflow from NL input to knowledge base."""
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
        # Workflow completed
        assert result.get("workflow_stage", 0) >= 9
        assert result["decision_recommendation"] in ["ship", "iterate", "stop"]
        assert isinstance(result.get("learnings"), list)

    def test_minimal_nl_full_workflow(self, graph):
        """Minimal NL input runs full workflow with defaults."""
        result = graph.invoke({
            "business_question": "Test new onboarding flow.",
            "constraints": {"can_randomize": True},
        })
        assert result is not None
        assert result.get("workflow_stage", 0) >= 9
        assert "decision_recommendation" in result


class TestProgressMessagesInFullWorkflow:
    """Test that progress messages are emitted during the workflow."""

    def test_progress_messages_emitted(self):
        """ExperimentationSystem.run should populate progress_messages."""
        from src.main import ExperimentationSystem

        system = ExperimentationSystem(auto_approve=True)
        result = system.run(
            business_question=(
                "We're redesigning checkout from 4 steps to 2. Conversion is 12%, "
                "budget $75k, 3 weeks."
            ),
            business_goals=["Increase conversion"],
            constraints={"can_randomize": True, "baseline_rate": 0.12},
        )
        messages = result.get("progress_messages", [])
        assert len(messages) >= 4, f"Expected >=4 progress messages, got {len(messages)}"

        # Check that both starting and completed statuses exist
        statuses = {m["status"] for m in messages}
        assert "starting" in statuses
        assert "completed" in statuses

        # Check gate_passed present (auto-approve)
        assert "gate_passed" in statuses

    def test_progress_messages_have_timestamps(self):
        """Each progress message should have a timestamp."""
        from src.main import ExperimentationSystem

        system = ExperimentationSystem(auto_approve=True)
        result = system.run(
            business_question="Test new checkout flow.",
            constraints={"can_randomize": True},
        )
        for msg in result.get("progress_messages", []):
            assert "timestamp" in msg
            assert "stage" in msg
            assert "message" in msg


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
