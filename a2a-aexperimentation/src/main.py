"""
Business Experimentation Multi-Agent System

Main entry point for the LangGraph-based experimentation system.
Orchestrates 7 specialized agents across 9 workflow stages with 3 human approval gates.
"""

from typing import Dict, Any, Optional, Literal, cast
from datetime import datetime

from langgraph.graph import StateGraph, END

# Import state schema
from src.graph.state import ExperimentationState

# Import base utilities for LLM creation
from src.agents.base import create_llm, sanitize_state

# Import agents
from src.agents.supervisor_agent import SupervisorAgent
from src.agents.planner_agent import (
    PlannerAgent,
)
from src.agents.causal_agent import CausalAgent
from src.agents.doe_agent import DoEAgent
from src.agents.inference_agent import InferenceAgent
from src.agents.monitoring_agent import MonitoringAgent
from src.agents.knowledge_base_agent import KnowledgeBaseAgent

# Import report generator
from src.tools.report_generator import generate_experiment_report


class ExperimentationSystem:
    """
    Main system orchestrating the multi-agent business experimentation workflow.
    
    This system coordinates 7 agents across 9 stages:
    - Stage 0-1: Planner (DecisionFraming) - Intake and decision framing
    - Stage 2: Causal Agent - Identification strategy and DAG
    - Stage 3-4: DoE Agent - Design and randomization
    - Stage 5: Planner (Governance) - Pre-registration & approval
    - [APPROVAL GATE 1]
    - Stage 6: Monitoring Agent - Real-time tracking during execution
    - Stage 7: Inference Agent - Statistical analysis
    - [APPROVAL GATE 2]
    - Stage 8: Planner (Decision) - Ship/no-ship recommendation
    - Stage 9: Knowledge Base Agent - Learning and registry update
    """
    
    def __init__(
        self,
        llm=None,
        auto_approve: bool = False,
        verbose: bool = False,
    ):
        """
        Initialize the experimentation system.
        
        Args:
            llm: Language model to use for all agents (uses Azure OpenAI by default)
            auto_approve: If True, automatically approve all gates (for testing)
            verbose: If True, print progress checkpoints during execution
        """
        self.llm = llm or create_llm(temperature=0.2)
        self.auto_approve = auto_approve
        self.verbose = verbose
        
        # Initialize agents (pass verbose to agents with detailed logging)
        self.supervisor = SupervisorAgent()
        self.planner = PlannerAgent(llm=self.llm)
        self.causal = CausalAgent(llm=self.llm, verbose=self.verbose)
        self.doe = DoEAgent(llm=self.llm, verbose=self.verbose)
        self.inference = InferenceAgent(llm=self.llm)
        self.monitoring = MonitoringAgent(llm=self.llm)
        self.knowledge_base = KnowledgeBaseAgent(llm=self.llm)
        
        # Build the graph
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph state graph."""
        
        # Create state graph
        graph = StateGraph(ExperimentationState)
        
        # Add nodes for each agent/stage
        graph.add_node("decision_framing", self._decision_framing_node)
        graph.add_node("causal_modeling", self._causal_node)
        graph.add_node("experimental_design", self._doe_node)
        graph.add_node("governance", self._governance_node)
        graph.add_node("approval_gate_1", self._approval_gate_1)
        graph.add_node("monitoring", self._monitoring_node)
        graph.add_node("inference", self._inference_node)
        graph.add_node("approval_gate_2", self._approval_gate_2)
        graph.add_node("decision", self._decision_node)
        graph.add_node("knowledge_update", self._knowledge_base_node)
        
        # Set entry point
        graph.set_entry_point("decision_framing")
        
        # Add edges (sequential workflow)
        graph.add_edge("decision_framing", "causal_modeling")
        graph.add_edge("causal_modeling", "experimental_design")
        graph.add_edge("experimental_design", "governance")
        graph.add_edge("governance", "approval_gate_1")
        
        # Conditional edge after approval gate 1
        graph.add_conditional_edges(
            "approval_gate_1",
            self._route_after_gate_1,
            {
                "approved": "monitoring",
                "rejected": END,
                "pending": "approval_gate_1",
            }
        )
        
        graph.add_edge("monitoring", "inference")
        graph.add_edge("inference", "approval_gate_2")
        
        # Conditional edge after approval gate 2
        graph.add_conditional_edges(
            "approval_gate_2",
            self._route_after_gate_2,
            {
                "approved": "decision",
                "rejected": END,
                "pending": "approval_gate_2",
            }
        )
        
        graph.add_edge("decision", "knowledge_update")
        graph.add_edge("knowledge_update", END)
        
        return graph.compile()
    
    def _log(self, message: str, icon: str = "📍"):
        """Print a checkpoint message if verbose mode is enabled."""
        if self.verbose:
            print(f"{icon} {message}")

    @staticmethod
    def _emit_progress(
        state: ExperimentationState,
        stage: int,
        agent: str,
        status: str,
        message: str,
    ) -> None:
        """Append a progress message to state for UI consumption."""
        msgs = state.get("progress_messages", [])
        msgs.append({
            "stage": stage,
            "agent": agent,
            "status": status,
            "message": message,
            "timestamp": datetime.utcnow().isoformat(),
        })
        state["progress_messages"] = msgs
    
    # Node implementations
    def _decision_framing_node(self, state: ExperimentationState) -> ExperimentationState:
        """Decision framing node - Stage 0-1."""
        self._log("Stage 0-1: Decision Framing", "🎯")
        self._emit_progress(state, 0, "planner_decision_framing", "starting",
                           "Starting experiment intake and decision framing...")
        state["workflow_stage"] = 0
        result = self.planner.decision_framing(state)
        self._emit_progress(result, 1, "planner_decision_framing", "completed",
                           f"Decision framing complete. Target KPI: {result.get('target_kpi', 'N/A')}, "
                           f"Paradigm: {result.get('paradigm', 'N/A')}")
        return sanitize_state(result)
    
    def _causal_node(self, state: ExperimentationState) -> ExperimentationState:
        """Causal modeling node - Stage 2."""
        self._log("Stage 2: Causal Modeling", "🔬")
        self._emit_progress(state, 2, "causal_agent", "starting",
                           "Building causal model and DAG...")
        state["workflow_stage"] = 2
        result = self.causal(state)
        self._emit_progress(result, 2, "causal_agent", "completed",
                           f"Causal model complete. Strategy: {result.get('identification_strategy', 'N/A')}")
        return sanitize_state(result)
    
    def _doe_node(self, state: ExperimentationState) -> ExperimentationState:
        """Experimental design node - Stage 3-4."""
        self._log("Stage 3-4: Experimental Design - Starting (detailed logging below)", "📐")
        self._emit_progress(state, 3, "doe_agent", "starting",
                           "Designing experiment: sample size, power, randomization...")
        state["workflow_stage"] = 3
        result = self.doe(state)
        self._log(f"Stage 3-4: Complete → Design: {result.get('design_family', 'N/A')}, Sample/Arm: {result.get('sample_size_per_arm', 'N/A')}, Power: {result.get('power', 'N/A')}", "✅")
        self._emit_progress(result, 4, "doe_agent", "completed",
                           f"Design complete. Family: {result.get('design_family', 'N/A')}, "
                           f"Sample/arm: {result.get('sample_size_per_arm', 'N/A')}, "
                           f"Power: {result.get('power', 'N/A')}")
        return sanitize_state(result)
    
    def _governance_node(self, state: ExperimentationState) -> ExperimentationState:
        """Governance node - Stage 5."""
        self._log("Stage 5: Governance - Pre-registration and compliance check...", "📋")
        self._emit_progress(state, 5, "planner_governance", "starting",
                           "Running governance checks and pre-registration...")
        state["workflow_stage"] = 5
        result = self.planner.governance(state)
        self._log(f"Stage 5: Governance - Complete (Experiment ID: {result.get('experiment_id', 'N/A')}, High-Risk: {result.get('requires_high_risk_approval', False)})", "✅")
        self._emit_progress(result, 5, "planner_governance", "completed",
                           f"Governance complete. Experiment ID: {result.get('experiment_id', 'N/A')}")
        return sanitize_state(result)
    
    def _approval_gate_1(self, state: ExperimentationState) -> ExperimentationState:
        """Approval Gate 1 - Design approval."""
        self._log("🚦 APPROVAL GATE 1: Design Review", "🚦")
        if self.auto_approve:
            human_approvals = state.get("human_approvals", {})
            human_approvals["gate1_design"] = True
            state["human_approvals"] = human_approvals
            state["approval_timestamps"] = state.get("approval_timestamps", {})
            state["approval_timestamps"]["gate1_design"] = datetime.utcnow().isoformat()
            self._log("🚦 APPROVAL GATE 1: Auto-approved ✓", "✅")
            self._emit_progress(state, 5, "approval_gate_1", "gate_passed",
                               "Gate 1 (Design Approval) passed. Proceeding to experiment execution.")
        else:
            self._log("🚦 APPROVAL GATE 1: Awaiting human approval...", "⏳")
            self._emit_progress(state, 5, "approval_gate_1", "gate_pending",
                               "Gate 1 (Design Approval) awaiting human review.")
        return state
    
    def _monitoring_node(self, state: ExperimentationState) -> ExperimentationState:
        """Monitoring node - Stage 6."""
        self._log("Stage 6: Monitoring - Simulating experiment execution...", "📊")
        self._emit_progress(state, 6, "monitoring_agent", "starting",
                           "Experiment execution started. Monitoring SRM, guardrails, and data quality...")
        state["workflow_stage"] = 6
        result = self.monitoring(state)
        srm = "⚠️ SRM Detected!" if result.get('srm_detected') else "No SRM"
        self._log(f"Stage 6: Monitoring - Complete (Compliance: {result.get('compliance_rate', 'N/A')}, {srm})", "✅")
        self._emit_progress(result, 6, "monitoring_agent", "completed",
                           f"Monitoring complete. Compliance: {result.get('compliance_rate', 'N/A')}, {srm}")
        return sanitize_state(result)
    
    def _inference_node(self, state: ExperimentationState) -> ExperimentationState:
        """Inference node - Stage 7."""
        self._log("Stage 7: Statistical Inference - Running analysis...", "📈")
        self._emit_progress(state, 7, "inference_agent", "starting",
                           "Running statistical analysis and diagnostics...")
        state["workflow_stage"] = 7
        result = self.inference(state)
        est = result.get('primary_estimate')
        ci = result.get('confidence_interval')
        ci_str = f"[{ci[0]:.4f}, {ci[1]:.4f}]" if ci else "N/A"
        est_str = f"{est:.4f}" if est is not None else "N/A"
        self._log(f"Stage 7: Statistical Inference - Complete (Effect: {est_str}, 95% CI: {ci_str})", "✅")
        self._emit_progress(result, 7, "inference_agent", "completed",
                           f"Analysis complete. Effect: {est_str}, 95% CI: {ci_str}")
        return sanitize_state(result)
    
    def _approval_gate_2(self, state: ExperimentationState) -> ExperimentationState:
        """Approval Gate 2 - Analysis approval."""
        self._log("🚦 APPROVAL GATE 2: Analysis Review", "🚦")
        if self.auto_approve:
            human_approvals = state.get("human_approvals", {})
            human_approvals["gate2_analysis"] = True
            state["human_approvals"] = human_approvals
            state["approval_timestamps"] = state.get("approval_timestamps", {})
            state["approval_timestamps"]["gate2_analysis"] = datetime.utcnow().isoformat()
            self._log("🚦 APPROVAL GATE 2: Auto-approved ✓", "✅")
            self._emit_progress(state, 7, "approval_gate_2", "gate_passed",
                               "Gate 2 (Analysis Approval) passed. Proceeding to decision.")
        else:
            self._log("🚦 APPROVAL GATE 2: Awaiting human approval...", "⏳")
            self._emit_progress(state, 7, "approval_gate_2", "gate_pending",
                               "Gate 2 (Analysis Approval) awaiting human review.")
        return state
    
    def _decision_node(self, state: ExperimentationState) -> ExperimentationState:
        """Decision node - Stage 8."""
        self._log("Stage 8: Decision - Generating ship/no-ship recommendation...", "🎲")
        self._emit_progress(state, 8, "planner_decision", "starting",
                           "Generating ship/iterate/stop recommendation...")
        state["workflow_stage"] = 8
        result = self.planner.decision(state)
        rec = result.get('decision_recommendation', 'N/A').upper()
        self._log(f"Stage 8: Decision - Complete (Recommendation: {rec})", "✅")
        self._emit_progress(result, 8, "planner_decision", "completed",
                           f"Decision complete. Recommendation: {rec}")
        return sanitize_state(result)
    
    def _knowledge_base_node(self, state: ExperimentationState) -> ExperimentationState:
        """Knowledge base node - Stage 9."""
        self._log("Stage 9: Knowledge Base - Updating experiment registry and priors...", "📚")
        self._emit_progress(state, 9, "knowledge_base_agent", "starting",
                           "Updating experiment registry, priors, and institutional knowledge...")
        state["workflow_stage"] = 9
        updated_state = self.knowledge_base(state)
        
        # Generate comprehensive markdown report
        self._log("Stage 9: Generating experiment report...", "📝")
        try:
            report_path = generate_experiment_report(updated_state)
            updated_state["report_path"] = report_path
            self._log(f"Stage 9: Report saved to {report_path}", "📄")
        except Exception as e:
            # Don't fail the workflow if report generation fails
            errors = updated_state.get("errors", [])
            errors.append(f"Report generation failed: {str(e)}")
            updated_state["errors"] = errors
            self._log(f"Stage 9: Report generation failed: {e}", "⚠️")
        
        self._log("Stage 9: Knowledge Base - Complete", "✅")
        self._emit_progress(updated_state, 9, "knowledge_base_agent", "completed",
                           "Workflow complete. Experiment registered and learnings captured.")
        return sanitize_state(updated_state)
    
    # Routing functions
    def _route_after_gate_1(
        self, 
        state: ExperimentationState
    ) -> Literal["approved", "rejected", "pending"]:
        """Route after approval gate 1."""
        human_approvals = state.get("human_approvals", {})
        
        if human_approvals.get("gate1_design") == True:
            return "approved"
        elif human_approvals.get("gate1_design") == False:
            return "rejected"
        else:
            return "pending"
    
    def _route_after_gate_2(
        self,
        state: ExperimentationState
    ) -> Literal["approved", "rejected", "pending"]:
        """Route after approval gate 2."""
        human_approvals = state.get("human_approvals", {})
        
        if human_approvals.get("gate2_analysis") == True:
            return "approved"
        elif human_approvals.get("gate2_analysis") == False:
            return "rejected"
        else:
            return "pending"
    
    def run(
        self,
        business_question: str,
        business_goals: Optional[list] = None,
        constraints: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> ExperimentationState:
        """
        Run the full experimentation workflow.
        
        Args:
            business_question: The business question to experiment on
            business_goals: List of business goals/KPIs
            constraints: Constraints for the experiment
            **kwargs: Additional state fields
            
        Returns:
            Final state after workflow completion
        """
        # Initialize state
        initial_state_dict: Dict[str, Any] = {
            "workflow_stage": 0,
            "agent_history": [],
            "current_agent": "planner",
            "iteration_count": 0,
            "errors": [],
            "human_approvals": {},
            "approval_comments": {},
            "approval_timestamps": {},
            "requires_high_risk_approval": False,
            "progress_messages": [],
            "business_question": business_question,
            "business_goals": business_goals or [],
            "constraints": constraints or {},
            **kwargs,
        }
        initial_state = cast(ExperimentationState, initial_state_dict)
        
        # Run the graph
        final_state = self.graph.invoke(initial_state)
        
        # Sanitize all numpy types before returning to callers (API, tools, etc.)
        # This is a safety net — individual nodes also sanitize, but LangGraph
        # state reconstruction can re-introduce numpy types via reducers/channels.
        return sanitize_state(final_state)
    
    def run_until_gate(
        self,
        business_question: str,
        gate: int = 1,
        **kwargs
    ) -> ExperimentationState:
        """
        Run the workflow until a specific approval gate.
        
        Useful for getting design ready for review.
        
        Args:
            business_question: The business question
            gate: Which gate to stop at (1 or 2)
            **kwargs: Additional state fields
            
        Returns:
            State at the approval gate
        """
        # Create a modified system that stops at gates
        state_dict: Dict[str, Any] = {
            "workflow_stage": 0,
            "agent_history": [],
            "business_question": business_question,
            "human_approvals": {},
            **kwargs,
        }
        state = cast(ExperimentationState, state_dict)
        
        # Run stage by stage
        state = self._decision_framing_node(state)
        state = self._causal_node(state)
        state = self._doe_node(state)
        state = self._governance_node(state)
        
        if gate == 1:
            return state
        
        # Auto-approve gate 1 to continue
        if "human_approvals" not in state:
            state["human_approvals"] = {}
        state["human_approvals"]["gate1_design"] = True
        state = self._monitoring_node(state)
        state = self._inference_node(state)
        
        if gate == 2:
            return state
        
        # Auto-approve gate 2 and continue
        if "human_approvals" not in state:
            state["human_approvals"] = {}
        state["human_approvals"]["gate2_analysis"] = True
        state = self._decision_node(state)
        state = self._knowledge_base_node(state)
        
        return state
    
    def approve_gate(
        self,
        state: ExperimentationState,
        gate: int,
        approved: bool = True,
        comment: Optional[str] = None,
    ) -> ExperimentationState:
        """
        Approve or reject an approval gate.
        
        Args:
            state: Current state
            gate: Gate number (1, 2, or 3 for high-risk)
            approved: Whether to approve
            comment: Optional comment
            
        Returns:
            Updated state
        """
        gate_key = {
            1: "gate1_design",
            2: "gate2_analysis",
            3: "high_risk",
        }.get(gate)
        
        if not gate_key:
            raise ValueError(f"Invalid gate number: {gate}")
        
        state["human_approvals"] = state.get("human_approvals", {})
        state["human_approvals"][gate_key] = approved
        
        state["approval_timestamps"] = state.get("approval_timestamps", {})
        state["approval_timestamps"][gate_key] = datetime.utcnow().isoformat()
        
        if comment:
            state["approval_comments"] = state.get("approval_comments", {})
            state["approval_comments"][gate_key] = comment
        
        return state
    
    def get_experiment_summary(self, state: ExperimentationState) -> str:
        """
        Generate a human-readable summary of the experiment state.
        """
        summary = f"""
=== Experiment Summary ===

Experiment ID: {state.get('experiment_id', 'Not assigned')}
Business Question: {state.get('business_question', 'Not specified')}
Current Stage: {state.get('workflow_stage', 0)}

--- Design ---
Target KPI: {state.get('target_kpi', 'Not specified')}
Design Family: {state.get('design_family', 'Not specified')}
Sample Size per Arm: {state.get('sample_size_per_arm', 'Not calculated')}
Power: {state.get('power', 'Not calculated')}

--- Causal Model ---
Identification Strategy: {state.get('identification_strategy', 'Not specified')}
Estimands: {state.get('estimands', [])}

--- Results ---
Primary Estimate: {state.get('primary_estimate', 'Not available')}
Confidence Interval: {state.get('confidence_interval', 'Not available')}
P-value: {state.get('p_value', 'Not available')}

--- Decision ---
Recommendation: {state.get('decision_recommendation', 'Not made')}
Rationale: {state.get('decision_rationale', 'Not available')}

--- Approvals ---
Gate 1 (Design): {state.get('human_approvals', {}).get('gate1_design', 'Pending')}
Gate 2 (Analysis): {state.get('human_approvals', {}).get('gate2_analysis', 'Pending')}

--- Agent History ---
{' -> '.join(state.get('agent_history', []))}
"""
        return summary


def main():
    """
    Example usage of the Experimentation System.
    """
    print("=" * 60)
    print("Business Experimentation Multi-Agent System")
    print("=" * 60)
    
    # Initialize system with auto-approve for demo
    system = ExperimentationSystem(auto_approve=True)
    
    # Example experiment
    business_question = """
    We want to test whether a new checkout flow increases conversion rate.
    The new flow reduces the number of steps from 4 to 2.
    """
    
    business_goals = [
        "Increase checkout conversion rate by at least 5%",
        "Do not harm revenue per user",
        "Do not increase cart abandonment",
    ]
    
    constraints = {
        "can_randomize": True,
        "randomization_unit": "user",
        "timeline_days": 14,
        "budget": 50000,
        "baseline_rate": 0.15,
        "treatment_description": "New 2-step checkout flow",
        "expected_noncompliance": False,
    }
    
    print("\n--- Running Experiment Workflow ---\n")
    print(f"Business Question: {business_question.strip()}")
    print(f"Goals: {business_goals}")
    print(f"Timeline: {constraints['timeline_days']} days")
    print()
    
    # Run the full workflow
    try:
        final_state = system.run(
            business_question=business_question,
            business_goals=business_goals,
            constraints=constraints,
        )
        
        # Print summary
        print(system.get_experiment_summary(final_state))
        
        # Print executive summary if available
        executive_summary = final_state.get("executive_summary")
        if executive_summary:
            print("\n--- Executive Summary ---")
            print(executive_summary)
        
        # Print learnings if available
        learnings = final_state.get("learnings")
        if learnings:
            print("\n--- Key Learnings ---")
            for learning in learnings:
                print(f"• {learning}")
                
    except Exception as e:
        print(f"\nError running workflow: {e}")
        print("This may be due to missing dependencies or API keys.")
        print("\nTo run this system, ensure you have:")
        print("1. Set OPENAI_API_KEY environment variable")
        print("2. Installed all dependencies: pip install -r requirements.txt")
    
    print("\n" + "=" * 60)
    print("System Components:")
    print("=" * 60)
    print("""
Agents:
  • Supervisor: Workflow orchestration and routing
  • Planner (3 modules): Decision framing, governance, decisions
  • Causal: DAG construction and identification strategies
  • DoE: Experimental design with visualization
  • Inference: Statistical analysis and diagnostics
  • Monitoring: Real-time SRM detection and guardrails
  • Knowledge Base: Institutional learning and priors

Workflow Stages:
  Stage 0-1: Intake and Decision Framing
  Stage 2:   Causal Modeling
  Stage 3-4: Experimental Design
  Stage 5:   Governance and Pre-registration
  [Gate 1]   Design Approval
  Stage 6:   Experiment Execution & Monitoring
  Stage 7:   Statistical Analysis
  [Gate 2]   Analysis Approval
  Stage 8:   Ship/No-Ship Decision
  Stage 9:   Knowledge Base Update

Features:
  ✓ Causal DAG visualization
  ✓ DoE matrix and power curve visualization
  ✓ Bayesian and frequentist inference
  ✓ SRM detection and guardrail monitoring
  ✓ Institutional learning and prior updates
""")


if __name__ == "__main__":
    main()
