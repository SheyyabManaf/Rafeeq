"""
Test Stage 1: Decision Framing Only

This test creates a minimal graph with just the Planner's Decision Framing module.
Tests the intake and decision framing stage (Stage 0-1).
"""

import pytest
from typing import Dict, Any
from langgraph.graph import StateGraph, END

# Import state and agent
import sys
sys.path.insert(0, '.')

from src.graph.state import ExperimentationState
from src.agents.planner_agent import DecisionFramingModule


class TestDecisionFramingGraph:
    """Test graph with only Decision Framing module."""
    
    @pytest.fixture
    def decision_framing_module(self):
        """Create decision framing module."""
        return DecisionFramingModule()
    
    @pytest.fixture
    def graph(self, decision_framing_module):
        """Build graph with only decision framing."""
        graph = StateGraph(ExperimentationState)
        
        # Add single node
        graph.add_node("decision_framing", decision_framing_module)
        
        # Set entry and exit
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", END)
        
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
                "timeline_days": 14,
                "budget": 50000,
            },
        }
    
    def test_graph_runs(self, graph, sample_input):
        """Test that the graph executes without errors."""
        result = graph.invoke(sample_input)
        assert result is not None
    
    def test_decision_brief_created(self, graph, sample_input):
        """Test that decision brief is created."""
        result = graph.invoke(sample_input)
        assert "decision_brief" in result
        assert result["decision_brief"] is not None
    
    def test_target_kpi_extracted(self, graph, sample_input):
        """Test that target KPI is extracted."""
        result = graph.invoke(sample_input)
        assert "target_kpi" in result
        assert result["target_kpi"] is not None
    
    def test_guardrail_metrics_set(self, graph, sample_input):
        """Test that guardrail metrics are set."""
        result = graph.invoke(sample_input)
        assert "guardrail_metrics" in result
        assert isinstance(result["guardrail_metrics"], list)
    
    def test_mde_calculated(self, graph, sample_input):
        """Test that MDE is calculated."""
        result = graph.invoke(sample_input)
        assert "minimum_detectable_effect" in result
        assert result["minimum_detectable_effect"] > 0
    
    def test_paradigm_selected(self, graph, sample_input):
        """Test that analysis paradigm is selected."""
        result = graph.invoke(sample_input)
        assert "paradigm" in result
        assert result["paradigm"] in ["frequentist", "bayesian"]
    
    def test_stopping_rules_defined(self, graph, sample_input):
        """Test that stopping rules are defined."""
        result = graph.invoke(sample_input)
        assert "stopping_rules" in result
        assert result["stopping_rules"] is not None
    
    def test_stage_advances(self, graph, sample_input):
        """Test that workflow stage advances to 2 (Causal)."""
        result = graph.invoke(sample_input)
        assert result["workflow_stage"] == 2


class TestDecisionFramingEdgeCases:
    """Test edge cases for decision framing."""
    
    @pytest.fixture
    def decision_framing_module(self):
        return DecisionFramingModule()
    
    @pytest.fixture
    def graph(self, decision_framing_module):
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", decision_framing_module)
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", END)
        return graph.compile()
    
    def test_minimal_input(self, graph):
        """Test with minimal input."""
        minimal_input = {
            "business_question": "Test new feature",
        }
        result = graph.invoke(minimal_input)
        assert result is not None
        assert "decision_brief" in result
    
    def test_empty_business_question(self, graph):
        """Test with empty business question."""
        empty_input = {
            "business_question": "",
        }
        result = graph.invoke(empty_input)
        # Should still produce output, possibly with defaults
        assert result is not None
    
    def test_with_explicit_constraints(self, graph):
        """Test with explicit constraints."""
        input_with_constraints = {
            "business_question": "Test pricing change",
            "constraints": {
                "can_randomize": False,
                "has_pre_post_data": True,
                "budget": 100000,
            },
        }
        result = graph.invoke(input_with_constraints)
        assert result is not None


class TestDecisionFramingNaturalLanguage:
    """Test decision framing with natural language inputs (production-like)."""

    @pytest.fixture
    def graph(self):
        graph = StateGraph(ExperimentationState)
        graph.add_node("decision_framing", DecisionFramingModule())
        graph.set_entry_point("decision_framing")
        graph.add_edge("decision_framing", END)
        return graph.compile()

    def test_verbose_checkout_description(self, graph):
        """Natural language checkout experiment runs through decision framing."""
        nl_input = {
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
        result = graph.invoke(nl_input)
        assert result is not None
        assert "decision_brief" in result
        assert "target_kpi" in result
        assert result["workflow_stage"] == 2

    def test_minimal_natural_language(self, graph):
        """Very short description still produces a decision brief."""
        nl_input = {
            "business_question": "We want to test a new onboarding flow for our mobile app.",
        }
        result = graph.invoke(nl_input)
        assert result is not None
        assert "decision_brief" in result

    def test_pricing_natural_language(self, graph):
        """Pricing experiment in natural language."""
        nl_input = {
            "workflow_stage": 0,
            "agent_history": [],
            "errors": [],
            "business_question": (
                "We want to test a 10% price increase on our premium plan in select "
                "markets. Main metric is revenue, don't harm subscriber retention."
            ),
            "constraints": {"can_randomize": False},
        }
        result = graph.invoke(nl_input)
        assert "decision_brief" in result
        assert "guardrail_metrics" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
