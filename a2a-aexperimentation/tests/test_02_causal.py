"""
Test Stage 2: Decision Framing + Causal Agent

This test creates a graph with Planner Decision Framing followed by Causal Agent.
Tests Stages 0-1 (Decision Framing) -> Stage 2 (Causal Modeling).
"""

import pytest
from typing import Dict, Any
from langgraph.graph import StateGraph, END

import sys
sys.path.insert(0, '.')

from src.graph.state import ExperimentationState
from src.agents.planner_agent import DecisionFramingModule
from src.agents.causal_agent import CausalAgent


class TestDecisionFramingToCausalGraph:
    """Test graph with Decision Framing -> Causal Agent."""
    
    @pytest.fixture
    def decision_framing(self):
        """Create decision framing module."""
        return DecisionFramingModule()
    
    @pytest.fixture
    def causal_agent(self):
        """Create causal agent."""
        return CausalAgent()
    
    @pytest.fixture
    def graph(self, decision_framing, causal_agent):
        """Build graph with decision framing and causal agent."""
        graph = StateGraph(ExperimentationState)
        
        # Add nodes
        graph.add_node("decision_framing", decision_framing)
        graph.add_node("causal_modeling", causal_agent)
        
        # Set flow
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", END)
        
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
                "treatment_description": "New 2-step checkout",
            },
        }
    
    def test_graph_runs(self, graph, sample_input):
        """Test that the graph executes without errors."""
        result = graph.invoke(sample_input)
        assert result is not None
    
    def test_both_agents_in_history(self, graph, sample_input):
        """Test that both agents are recorded in history."""
        result = graph.invoke(sample_input)
        # Decision framing doesn't add to history, but causal does
        assert "causal_agent" in result.get("agent_history", [])
    
    def test_dag_constructed(self, graph, sample_input):
        """Test that DAG is constructed by causal agent."""
        result = graph.invoke(sample_input)
        assert "dag" in result
        assert result["dag"] is not None
        assert "nodes" in result["dag"]
        assert "edges" in result["dag"]
    
    def test_estimands_defined(self, graph, sample_input):
        """Test that estimands are defined."""
        result = graph.invoke(sample_input)
        assert "estimands" in result
        assert len(result["estimands"]) > 0
    
    def test_identification_strategy_selected(self, graph, sample_input):
        """Test that identification strategy is selected."""
        result = graph.invoke(sample_input)
        assert "identification_strategy" in result
        assert result["identification_strategy"] in [
            "randomized_ab", "cluster_randomized", "stepped_wedge",
            "factorial", "did", "rdd", "iv", "synthetic_control"
        ]
    
    def test_randomization_unit_determined(self, graph, sample_input):
        """Test that randomization unit is determined."""
        result = graph.invoke(sample_input)
        assert "randomization_unit" in result
    
    def test_interference_assessed(self, graph, sample_input):
        """Test that interference is assessed."""
        result = graph.invoke(sample_input)
        assert "interference_assessment" in result
    
    def test_required_covariates_extracted(self, graph, sample_input):
        """Test that required covariates are extracted."""
        result = graph.invoke(sample_input)
        assert "required_covariates" in result
        assert isinstance(result["required_covariates"], list)
    
    def test_causal_assumptions_documented(self, graph, sample_input):
        """Test that causal assumptions are documented."""
        result = graph.invoke(sample_input)
        assert "causal_assumptions" in result
        assert isinstance(result["causal_assumptions"], list)
    
    def test_stage_advances_to_doe(self, graph, sample_input):
        """Test that workflow stage advances to 3 (DoE)."""
        result = graph.invoke(sample_input)
        assert result["workflow_stage"] == 3
    
    def test_diagnostic_requirements_specified(self, graph, sample_input):
        """Test that diagnostic requirements are specified."""
        result = graph.invoke(sample_input)
        assert "diagnostic_requirements" in result


class TestCausalAgentWithDifferentStrategies:
    """Test causal agent with different identification strategies."""
    
    @pytest.fixture
    def decision_framing(self):
        return DecisionFramingModule()
    
    @pytest.fixture
    def causal_agent(self):
        return CausalAgent()
    
    @pytest.fixture
    def graph(self, decision_framing, causal_agent):
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", decision_framing)
        graph.add_node("causal_modeling", causal_agent)
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", END)
        return graph.compile()
    
    def test_quasi_experimental_design(self, graph):
        """Test with quasi-experimental constraints (cannot randomize)."""
        input_state = {
            "business_question": "Did our policy change affect outcomes?",
            "constraints": {
                "can_randomize": False,
                "has_pre_post_data": True,
            },
        }
        result = graph.invoke(input_state)
        # Should select DiD or similar quasi-experimental strategy
        assert result["identification_strategy"] in ["did", "rdd", "iv", "synthetic_control"]
    
    def test_cluster_design_with_spillovers(self, graph):
        """Test with expected spillovers."""
        input_state = {
            "business_question": "Test viral feature",
            "constraints": {
                "can_randomize": True,
                "network_effects": True,
            },
        }
        result = graph.invoke(input_state)
        # Should assess interference
        assert result["interference_assessment"]["interference_likely"] == True
    
    def test_multiple_treatments(self, graph):
        """Test with multiple treatments."""
        input_state = {
            "business_question": "Test multiple button colors",
            "constraints": {
                "can_randomize": True,
                "multiple_treatments": True,
            },
        }
        result = graph.invoke(input_state)
        assert result is not None


class TestCausalAgentNaturalLanguage:
    """Test causal modeling with natural language inputs."""

    @pytest.fixture
    def graph(self):
        from src.agents.planner_agent import DecisionFramingModule
        from src.agents.causal_agent import CausalAgent
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.add_node("causal_modeling", CausalAgent())
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", END)
        return graph.compile()

    def test_checkout_nl_produces_dag(self, graph):
        """Checkout experiment in NL produces DAG and identification strategy."""
        result = graph.invoke({
            "workflow_stage": 0,
            "agent_history": [],
            "errors": [],
            "business_question": (
                "We're redesigning our checkout page from 4 steps to 2. "
                "Current conversion is ~12%, budget $75k, 3 weeks. "
                "Don't hurt revenue per user."
            ),
            "constraints": {"can_randomize": True},
        })
        assert "dag" in result
        assert "identification_strategy" in result
        assert "estimands" in result
        assert result["workflow_stage"] == 3

    def test_geo_nl_selects_quasi_strategy(self, graph):
        """Geo experiment NL should select a quasi-experimental strategy."""
        result = graph.invoke({
            "workflow_stage": 0,
            "agent_history": [],
            "errors": [],
            "business_question": (
                "We want to test a 10% price increase in CA, TX, FL vs "
                "control markets NY, IL, PA. Can't randomize users. "
                "Budget $100k, 60 days."
            ),
            "constraints": {"can_randomize": False, "randomization_unit": "geo"},
        })
        assert result["identification_strategy"] in [
            "did", "synthetic_control", "rdd", "iv",
            "difference_in_differences", "diff_in_diff",
        ]

    def test_minimal_nl_still_works(self, graph):
        """Minimal NL description still produces valid causal output."""
        result = graph.invoke({
            "business_question": "Test new onboarding flow for mobile app.",
            "constraints": {"can_randomize": True},
        })
        assert result is not None
        assert "dag" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])