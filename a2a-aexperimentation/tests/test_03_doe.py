"""
Test Stage 3: Decision Framing + Causal + DoE Agent

This test creates a graph with three agents in sequence.
Tests Stages 0-1 -> Stage 2 -> Stages 3-4 (Experimental Design).
"""

import pytest
from typing import Dict, Any
from langgraph.graph import StateGraph, END

import sys
sys.path.insert(0, '.')

from src.graph.state import ExperimentationState
from src.agents.planner_agent import DecisionFramingModule
from src.agents.causal_agent import CausalAgent
from src.agents.doe_agent import DoEAgent


class TestDecisionToCausalToDoEGraph:
    """Test graph with Decision Framing -> Causal -> DoE."""
    
    @pytest.fixture
    def decision_framing(self):
        """Create decision framing module."""
        return DecisionFramingModule()
    
    @pytest.fixture
    def causal_agent(self):
        """Create causal agent."""
        return CausalAgent()
    
    @pytest.fixture
    def doe_agent(self):
        """Create DoE agent."""
        return DoEAgent()
    
    @pytest.fixture
    def graph(self, decision_framing, causal_agent, doe_agent):
        """Build graph with three agents."""
        graph = StateGraph(ExperimentationState)
        
        # Add nodes
        graph.add_node("decision_framing", decision_framing)
        graph.add_node("causal_modeling", causal_agent)
        graph.add_node("experimental_design", doe_agent)
        
        # Set flow
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", END)
        
        return graph.compile()
    
    @pytest.fixture
    def sample_input(self) -> Dict[str, Any]:
        """Sample input state for testing."""
        return {
            "workflow_stage": 0,
            "agent_history": [],
            "errors": [],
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
    
    def test_all_agents_in_history(self, graph, sample_input):
        """Test that all agents are recorded in history."""
        result = graph.invoke(sample_input)
        history = result.get("agent_history", [])
        assert "causal_agent" in history
        assert "doe_agent" in history
    
    def test_design_family_selected(self, graph, sample_input):
        """Test that design family is selected."""
        result = graph.invoke(sample_input)
        assert "design_family" in result
        assert result["design_family"] in [
            "simple_ab", "multi_arm", "factorial", "split_plot",
            "cluster", "stepped_wedge", "sequential", "adaptive"
        ]
    
    def test_sample_size_calculated(self, graph, sample_input):
        """Test that sample size is calculated."""
        result = graph.invoke(sample_input)
        assert "sample_size_per_arm" in result
        assert result["sample_size_per_arm"] > 0
    
    def test_power_calculated(self, graph, sample_input):
        """Test that power is calculated."""
        result = graph.invoke(sample_input)
        assert "power" in result
        assert 0 < result["power"] <= 1
    
    def test_allocation_ratios_defined(self, graph, sample_input):
        """Test that allocation ratios are defined."""
        result = graph.invoke(sample_input)
        assert "allocation_ratios" in result
        ratios = result["allocation_ratios"]
        # Ratios should sum to 1
        assert abs(sum(ratios.values()) - 1.0) < 0.01
    
    def test_randomization_seed_set(self, graph, sample_input):
        """Test that randomization seed is set."""
        result = graph.invoke(sample_input)
        assert "randomization_seed" in result
        assert isinstance(result["randomization_seed"], int)
    
    def test_variance_reduction_planned(self, graph, sample_input):
        """Test that variance reduction is planned."""
        result = graph.invoke(sample_input)
        assert "variance_reduction_plan" in result
    
    def test_data_schema_defined(self, graph, sample_input):
        """Test that data schema is defined."""
        result = graph.invoke(sample_input)
        assert "data_schema" in result
        assert "required_fields" in result["data_schema"]
    
    def test_execution_schedule_created(self, graph, sample_input):
        """Test that execution schedule is created."""
        result = graph.invoke(sample_input)
        assert "execution_schedule" in result
        assert "start_date" in result["execution_schedule"]
        assert "end_date" in result["execution_schedule"]
    
    def test_preexperiment_checks_defined(self, graph, sample_input):
        """Test that pre-experiment checks are defined."""
        result = graph.invoke(sample_input)
        assert "preexperiment_checks" in result
        assert "aa_test" in result["preexperiment_checks"]
    
    def test_stage_advances_to_governance(self, graph, sample_input):
        """Test that workflow stage advances to 5 (Governance)."""
        result = graph.invoke(sample_input)
        assert result["workflow_stage"] == 5
    
    def test_blocking_strategy_defined(self, graph, sample_input):
        """Test that blocking strategy is defined."""
        result = graph.invoke(sample_input)
        assert "blocking_strategy" in result


class TestDoEWithDifferentDesigns:
    """Test DoE agent with different design requirements."""
    
    @pytest.fixture
    def graph(self):
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", END)
        return graph.compile()
    
    def test_cluster_design(self, graph):
        """Test with cluster randomization."""
        input_state = {
            "business_question": "Test store-level intervention",
            "constraints": {
                "can_randomize": True,
                "randomization_unit": "store",
                "network_effects": True,
                "icc": 0.05,
                "cluster_size": 100,
            },
        }
        result = graph.invoke(input_state)
        # Should account for clustering
        assert result is not None
    
    def test_sequential_design(self, graph):
        """Test with sequential monitoring."""
        input_state = {
            "business_question": "Test with early stopping",
            "constraints": {
                "can_randomize": True,
                "sequential_monitoring": True,
            },
        }
        result = graph.invoke(input_state)
        assert result is not None
    
    def test_multi_arm_design(self, graph):
        """Test with multiple treatment arms."""
        input_state = {
            "business_question": "Test multiple variations",
            "constraints": {
                "can_randomize": True,
                "multiple_variants": True,
                "n_arms": 4,
            },
        }
        result = graph.invoke(input_state)
        assert result is not None
    
    def test_low_power_warning(self, graph):
        """Test with constrained sample size."""
        input_state = {
            "business_question": "Test with limited users",
            "constraints": {
                "can_randomize": True,
                "baseline_rate": 0.01,  # Very low baseline
                "timeline_days": 7,     # Short timeline
            },
        }
        result = graph.invoke(input_state)
        # Should still produce design, even if underpowered
        assert result is not None


class TestDoENaturalLanguage:
    """Test experiment design with natural language inputs."""

    @pytest.fixture
    def graph(self):
        from src.agents.planner_agent import DecisionFramingModule
        from src.agents.causal_agent import CausalAgent
        from src.agents.doe_agent import DoEAgent
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.add_node("experimental_design", DoEAgent())
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", END)
        return graph.compile()

    def test_checkout_nl_produces_design(self, graph):
        result = graph.invoke({
            "workflow_stage": 0,
            "agent_history": [],
            "errors": [],
            "business_question": (
                "We're redesigning checkout from 4 steps to 2. Conversion is 12%, "
                "budget $75k, 3 weeks. Don't hurt RPU."
            ),
            "constraints": {"can_randomize": True, "baseline_rate": 0.12},
        })
        assert "design_family" in result
        assert "sample_size_per_arm" in result
        assert isinstance(result["sample_size_per_arm"], int)
        assert result["sample_size_per_arm"] > 0
        assert 0 < result["power"] <= 1

    def test_minimal_nl_produces_design(self, graph):
        result = graph.invoke({
            "business_question": "Test new onboarding flow.",
            "constraints": {"can_randomize": True},
        })
        assert result is not None
        assert "design_family" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])