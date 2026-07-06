#!/usr/bin/env python3
"""
Advanced Demo: Multi-Agent Business Experimentation System

This sophisticated demo showcases:
1. Multiple experiment scenarios (E-commerce, SaaS, Marketing)
2. Rich console output with progress tracking
3. Detailed stage-by-stage visualization
4. Comparison of different experimental designs
5. Interactive scenario selection

Requirements: Run from project root with `python examples/demo_advanced.py`
"""

import sys
import os
import json
import time
from datetime import datetime
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from enum import Enum

# Add project root to path
sys.path.insert(0, '.')

from src.main import ExperimentationSystem
from src.graph.state import ExperimentationState


# =============================================================================
# RICH CONSOLE OUTPUT UTILITIES
# =============================================================================

class Colors:
    """ANSI color codes for rich terminal output."""
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'
    END = '\033[0m'
    DIM = '\033[2m'


def color(text: str, color_code: str) -> str:
    """Apply color to text."""
    return f"{color_code}{text}{Colors.END}"


def bold(text: str) -> str:
    return color(text, Colors.BOLD)


def dim(text: str) -> str:
    return color(text, Colors.DIM)


def success(text: str) -> str:
    return color(text, Colors.GREEN)


def warning(text: str) -> str:
    return color(text, Colors.YELLOW)


def error(text: str) -> str:
    return color(text, Colors.RED)


def info(text: str) -> str:
    return color(text, Colors.CYAN)


def header(text: str) -> str:
    return color(text, Colors.HEADER + Colors.BOLD)


def print_banner():
    """Print the demo banner."""
    banner = """
    ╔══════════════════════════════════════════════════════════════════════════╗
    ║                                                                          ║
    ║   🧪  MULTI-AGENT BUSINESS EXPERIMENTATION SYSTEM                        ║
    ║       Advanced Demo - Causal Inference & Statistical Rigor               ║
    ║                                                                          ║
    ║   Framework: LangGraph | Agents: 7 | Stages: 9 | Approval Gates: 3       ║
    ║                                                                          ║
    ╚══════════════════════════════════════════════════════════════════════════╝
    """
    print(header(banner))


def print_section(title: str, icon: str = "📌"):
    """Print a section header."""
    width = 74
    print(f"\n{bold('┌' + '─' * (width - 2) + '┐')}")
    print(f"{bold('│')} {icon}  {bold(title.ljust(width - 7))}{bold('│')}")
    print(f"{bold('└' + '─' * (width - 2) + '┘')}")


def print_stage_progress(stage: int, name: str, status: str = "running"):
    """Print stage progress indicator."""
    stages = [
        "Decision Framing",
        "Decision Framing", 
        "Causal Modeling",
        "Experimental Design",
        "Experimental Design",
        "Governance",
        "Monitoring",
        "Statistical Inference",
        "Final Decision",
        "Knowledge Update"
    ]
    
    status_icons = {
        "pending": "⬜",
        "running": "🔄",
        "complete": "✅",
        "error": "❌"
    }
    
    icon = status_icons.get(status, "⬜")
    stage_name = stages[stage] if stage < len(stages) else "Unknown"
    
    print(f"   {icon} Stage {stage}: {stage_name} - {name}")


def print_progress_bar(current: int, total: int, width: int = 40):
    """Print a progress bar."""
    filled = int(width * current / total)
    bar = "█" * filled + "░" * (width - filled)
    percent = current / total * 100
    print(f"\n   Progress: [{info(bar)}] {percent:.0f}%")


def print_key_value(key: str, value: Any, indent: int = 3):
    """Print a key-value pair."""
    prefix = " " * indent
    print(f"{prefix}{dim('•')} {bold(key)}: {value}")


def print_dict_summary(d: Dict[str, Any], title: str = "", max_items: int = 8):
    """Print a formatted dictionary summary."""
    if title:
        print(f"\n   {bold(title)}:")
    
    items = list(d.items())[:max_items]
    for key, value in items:
        if isinstance(value, dict):
            print(f"      {dim('•')} {key}:")
            for k, v in list(value.items())[:3]:
                print(f"         {dim('-')} {k}: {v}")
        elif isinstance(value, list):
            print(f"      {dim('•')} {key}: [{len(value)} items]")
        else:
            print(f"      {dim('•')} {key}: {value}")
    
    if len(d) > max_items:
        print(f"      {dim(f'... and {len(d) - max_items} more')}")


# =============================================================================
# EXPERIMENT SCENARIOS
# =============================================================================

@dataclass
class ExperimentScenario:
    """Defines an experiment scenario."""
    name: str
    icon: str
    business_question: str
    business_goals: List[str]
    constraints: Dict[str, Any]
    description: str
    expected_complexity: str  # low, medium, high


SCENARIOS = {
    "ecommerce": ExperimentScenario(
        name="E-Commerce Checkout Optimization",
        icon="🛒",
        description="Test a streamlined 2-step checkout vs. current 4-step flow",
        business_question="""
Should we launch a new streamlined checkout flow that reduces steps from 4 to 2?

Context:
- Current checkout: Cart → Shipping → Payment → Confirmation (4 steps)
- Proposed checkout: Cart+Shipping → Payment+Confirmation (2 steps)  
- Current conversion rate: 15%
- Target: Detect at least 2% lift (to 17% conversion)
- High traffic allows for user-level randomization
        """,
        business_goals=[
            "Increase checkout conversion rate by at least 2 percentage points",
            "Do not increase cart abandonment rate",
            "Maintain or improve average order value",
            "Keep error rates below current baseline",
        ],
        constraints={
            "can_randomize": True,
            "randomization_unit": "user",
            "timeline_days": 14,
            "budget": 50000,
            "baseline_rate": 0.15,
            "max_sample_size": 100000,
            "guardrail_metrics": ["error_rate", "cart_abandonment", "avg_order_value"],
        },
        expected_complexity="medium"
    ),
    
    "saas": ExperimentScenario(
        name="SaaS Onboarding Flow",
        icon="💻",
        description="Test gamified onboarding vs. traditional tutorial",
        business_question="""
Should we replace our traditional onboarding tutorial with a gamified experience?

Context:
- Current onboarding: 5-minute tutorial video + tooltips
- Proposed onboarding: Interactive gamified journey with achievements
- Current 7-day activation rate: 35%
- Target: Detect at least 5% lift (to 40% activation)
- Need to consider that users within same company may influence each other
        """,
        business_goals=[
            "Increase 7-day activation rate by at least 5 percentage points",
            "Improve time-to-first-value (currently 3 days average)",
            "Do not increase support ticket volume",
            "Maintain or improve 30-day retention",
        ],
        constraints={
            "can_randomize": True,
            "randomization_unit": "company",  # Cluster randomization due to spillovers
            "timeline_days": 21,
            "budget": 75000,
            "baseline_rate": 0.35,
            "max_sample_size": 5000,  # Companies, not users
            "icc": 0.15,  # Intra-cluster correlation
            "guardrail_metrics": ["support_tickets", "30_day_retention"],
        },
        expected_complexity="high"
    ),
    
    "marketing": ExperimentScenario(
        name="Email Subject Line A/B Test",
        icon="📧",
        description="Test personalized vs. generic email subject lines",
        business_question="""
Should we personalize email subject lines with user's first name?

Context:
- Current: Generic subject lines ("Don't miss our sale!")
- Proposed: Personalized subject lines ("John, don't miss our sale!")
- Current open rate: 22%
- Target: Detect at least 1.5% lift (to 23.5% open rate)
- Large email list allows precise measurement
        """,
        business_goals=[
            "Increase email open rate by at least 1.5 percentage points",
            "Do not increase unsubscribe rate",
            "Maintain or improve click-through rate",
        ],
        constraints={
            "can_randomize": True,
            "randomization_unit": "user",
            "timeline_days": 7,
            "budget": 10000,
            "baseline_rate": 0.22,
            "max_sample_size": 500000,
            "guardrail_metrics": ["unsubscribe_rate", "click_through_rate"],
        },
        expected_complexity="low"
    ),
    
    "pricing": ExperimentScenario(
        name="Dynamic Pricing Strategy",
        icon="💰",
        description="Test geo-based dynamic pricing for market expansion",
        business_question="""
Should we implement region-specific pricing for international markets?

Context:
- Current: Single global price point ($99/month)
- Proposed: Localized pricing based on purchasing power parity
- Markets: Western Europe, Eastern Europe, Latin America, Southeast Asia
- Cannot randomize within a market (spillover effects)
- Need synthetic control or difference-in-differences approach
        """,
        business_goals=[
            "Increase overall revenue by 15% in international markets",
            "Achieve at least 10% conversion lift in price-sensitive markets",
            "Do not cannibalize existing high-value customers",
            "Maintain brand perception and pricing integrity",
        ],
        constraints={
            "can_randomize": False,  # Quasi-experiment
            "randomization_unit": "geo",
            "timeline_days": 60,
            "budget": 200000,
            "baseline_rate": 0.08,
            "identification_strategy": "difference_in_differences",
            "guardrail_metrics": ["churn_rate", "customer_ltv", "brand_nps"],
        },
        expected_complexity="high"
    ),
}


# =============================================================================
# WORKFLOW CALLBACKS FOR PROGRESS TRACKING
# =============================================================================

class WorkflowTracker:
    """Track and display workflow progress."""
    
    def __init__(self):
        self.start_time = None
        self.stage_times = {}
        self.current_stage = 0
        
    def start(self):
        """Start tracking."""
        self.start_time = time.time()
        print(f"\n   {info('⏱️  Started at:')} {datetime.now().strftime('%H:%M:%S')}")
    
    def stage_started(self, stage: int, name: str):
        """Called when a stage starts."""
        self.current_stage = stage
        self.stage_times[stage] = {"start": time.time()}
        print_stage_progress(stage, name, "running")
    
    def stage_completed(self, stage: int, name: str):
        """Called when a stage completes."""
        if stage in self.stage_times:
            self.stage_times[stage]["end"] = time.time()
            duration = self.stage_times[stage]["end"] - self.stage_times[stage]["start"]
            print(f"   {success('✅')} Stage {stage}: {name} - {success('completed')} ({duration:.1f}s)")
    
    def finish(self):
        """Finish tracking."""
        total_time = time.time() - self.start_time
        print(f"\n   {success('🏁 Total execution time:')} {total_time:.1f} seconds")
        return total_time


# =============================================================================
# RESULT VISUALIZATION
# =============================================================================

def visualize_dag(state: ExperimentationState):
    """Visualize the causal DAG."""
    dag = state.get("dag", {})
    if not dag:
        print("   No DAG available")
        return
    
    nodes = dag.get("nodes", [])
    edges = dag.get("edges", [])
    
    print(f"\n   {bold('Causal DAG Structure:')}")
    print(f"   {dim('Nodes:')} {len(nodes)} | {dim('Edges:')} {len(edges)}")
    
    # Show node types
    node_types = {}
    for node in nodes:
        ntype = node.get("type", "unknown")
        node_types[ntype] = node_types.get(ntype, 0) + 1
    
    print(f"   {dim('Node types:')}")
    type_icons = {
        "treatment": "💊",
        "outcome": "🎯",
        "confounder": "🔀",
        "mediator": "➡️",
        "collider": "⬅️",
    }
    for ntype, count in node_types.items():
        icon = type_icons.get(ntype, "•")
        print(f"      {icon} {ntype}: {count}")


def visualize_design(state: ExperimentationState):
    """Visualize the experimental design."""
    print(f"\n   {bold('Experimental Design:')}")
    
    design_info = [
        ("Design Family", state.get("design_family", "N/A")),
        ("Assignment Unit", state.get("assignment_unit", state.get("randomization_unit", "N/A"))),
        ("Sample Size/Arm", state.get("sample_size_per_arm", "N/A")),
        ("Statistical Power", f"{state.get('power', 0) * 100:.1f}%" if state.get('power') else "N/A"),
        ("Allocation", state.get("allocation_ratios", "N/A")),
    ]
    
    for label, value in design_info:
        print_key_value(label, value, indent=3)
    
    # Variance reduction
    var_reduction = state.get("variance_reduction_plan", {})
    if var_reduction:
        print(f"\n   {bold('Variance Reduction:')}")
        for method, enabled in var_reduction.items():
            status = success("✓") if enabled else dim("✗")
            print(f"      {status} {method}")


def visualize_results(state: ExperimentationState):
    """Visualize statistical results."""
    print(f"\n   {bold('Statistical Results:')}")
    
    estimate = state.get("primary_estimate")
    se = state.get("standard_error")
    ci = state.get("confidence_interval")
    p_value = state.get("p_value")
    prob_exceeds = state.get("probability_exceeds_threshold")
    
    if estimate is not None:
        # Format estimate with confidence interval
        ci_str = f"[{ci[0]:.4f}, {ci[1]:.4f}]" if ci else "N/A"
        print(f"      {bold('Treatment Effect:')} {estimate:.4f}")
        print(f"      {bold('Standard Error:')} {se:.4f}" if se else "")
        print(f"      {bold('95% CI:')} {ci_str}")
        
        if p_value is not None:
            p_color = success if p_value < 0.05 else warning if p_value < 0.10 else error
            print(f"      {bold('P-value:')} {p_color(f'{p_value:.4f}')}")
        
        if prob_exceeds is not None:
            prob_color = success if prob_exceeds > 0.90 else warning if prob_exceeds > 0.80 else error
            print(f"      {bold('P(Effect > MDE):')} {prob_color(f'{prob_exceeds:.1%}')}")
    
    # Guardrail status
    guardrails = state.get("guardrail_status", {})
    if guardrails:
        print(f"\n   {bold('Guardrail Status:')}")
        for metric, status in guardrails.items():
            if status == "ok":
                icon = success("✅")
            elif status == "warning":
                icon = warning("⚠️")
            else:
                icon = error("❌")
            print(f"      {icon} {metric}: {status}")


def visualize_decision(state: ExperimentationState):
    """Visualize the final decision."""
    decision = state.get("decision_recommendation", "unknown")
    rationale = state.get("decision_rationale", "No rationale provided")
    
    decision_display = {
        "ship": (success("🚀 SHIP"), "Launch the change to all users"),
        "iterate": (warning("🔄 ITERATE"), "Continue experimenting with modifications"),
        "stop": (error("🛑 STOP"), "Do not launch; revert to control"),
    }
    
    display, desc = decision_display.get(decision, (dim("❓ UNKNOWN"), ""))
    
    print(f"\n   {bold('═' * 50)}")
    print(f"   {bold('FINAL RECOMMENDATION:')} {display}")
    print(f"   {dim(desc)}")
    print(f"   {bold('═' * 50)}")
    
    print(f"\n   {bold('Rationale:')}")
    # Word wrap rationale
    words = rationale.split()
    line = "      "
    for word in words:
        if len(line) + len(word) > 70:
            print(line)
            line = "      "
        line += word + " "
    if line.strip():
        print(line)
    
    # Business impact
    impact = state.get("expected_business_impact", {})
    if impact:
        print(f"\n   {bold('Expected Business Impact:')}")
        for metric, value in impact.items():
            if isinstance(value, (int, float)):
                print(f"      {dim('•')} {metric}: {value:,.2f}")
            else:
                print(f"      {dim('•')} {metric}: {value}")


# =============================================================================
# MAIN DEMO RUNNER
# =============================================================================

def select_scenario() -> ExperimentScenario:
    """Interactive scenario selection."""
    print_section("Select Experiment Scenario", "🎯")
    
    print("\n   Available scenarios:\n")
    
    scenarios_list = list(SCENARIOS.items())
    for i, (key, scenario) in enumerate(scenarios_list, 1):
        complexity_color = {
            "low": success,
            "medium": warning,
            "high": error
        }.get(scenario.expected_complexity, dim)
        
        print(f"   {bold(str(i))}. {scenario.icon}  {bold(scenario.name)}")
        print(f"      {dim(scenario.description)}")
        print(f"      Complexity: {complexity_color(scenario.expected_complexity)}")
        print()
    
    # Interactive selection
    while True:
        try:
            choice = input(f"   {info('Enter scenario number (1-4):')} ").strip()
            
            # Allow 'q' to quit
            if choice.lower() == 'q':
                print(f"\n   {dim('Exiting...')}")
                sys.exit(0)
            
            choice_num = int(choice)
            if 1 <= choice_num <= len(scenarios_list):
                selected = scenarios_list[choice_num - 1][1]
                print(f"\n   {success('✓')} Selected: {selected.icon} {selected.name}\n")
                return selected
            else:
                print(f"   {error('Invalid choice. Enter 1-4 or q to quit.')}")
        except ValueError:
            print(f"   {error('Please enter a number (1-4) or q to quit.')}")
        except KeyboardInterrupt:
            print(f"\n\n   {dim('Cancelled.')}")
            sys.exit(0)


def run_experiment(scenario: ExperimentScenario, tracker: WorkflowTracker) -> ExperimentationState:
    """Run the experiment workflow."""
    print_section(f"Running: {scenario.name}", scenario.icon)
    
    print(f"\n   {bold('Business Question:')}")
    for line in scenario.business_question.strip().split('\n'):
        print(f"   {dim(line)}")
    
    print(f"\n   {bold('Goals:')}")
    for i, goal in enumerate(scenario.business_goals, 1):
        print(f"      {i}. {goal}")
    
    print(f"\n   {bold('Constraints:')}")
    for key, value in scenario.constraints.items():
        print_key_value(key, value, indent=6)
    
    # Initialize system
    print_section("Initializing Multi-Agent System", "🤖")
    
    system = ExperimentationSystem(auto_approve=True)
    
    print(f"""
   {bold('Agents Initialized:')}
      • {info('Supervisor Agent')} - Workflow orchestration
      • {info('Planner Agent')} - Decision framing, governance, recommendations  
      • {info('Causal Agent')} - DAG construction, identification strategy
      • {info('DoE Agent')} - Experimental design, power calculations
      • {info('Monitoring Agent')} - Real-time tracking, guardrails
      • {info('Inference Agent')} - Statistical analysis, diagnostics
      • {info('Knowledge Base Agent')} - Institutional learning
    """)
    
    # Run workflow
    print_section("Executing Workflow", "⚡")
    tracker.start()
    
    print(f"\n   {bold('Stage Execution:')}\n")
    
    try:
        final_state = system.run(
            business_question=scenario.business_question,
            business_goals=scenario.business_goals,
            constraints=scenario.constraints,
        )
        
        tracker.finish()
        return final_state
        
    except Exception as e:
        print(f"\n   {error('❌ Error during execution:')} {str(e)}")
        raise


def display_results(state: ExperimentationState, scenario: ExperimentScenario):
    """Display comprehensive results."""
    
    # Causal Model
    print_section("Causal Model", "🔗")
    print(f"\n   {bold('Identification Strategy:')} {state.get('identification_strategy', 'N/A')}")
    print(f"   {bold('Estimands:')} {state.get('estimands', ['N/A'])}")
    print(f"   {bold('Randomization Unit:')} {state.get('randomization_unit', 'N/A')}")
    
    visualize_dag(state)
    
    # Show assumptions
    assumptions = state.get("causal_assumptions", [])
    if assumptions:
        print(f"\n   {bold('Key Assumptions:')}")
        for assumption in assumptions[:5]:
            print(f"      {dim('•')} {assumption}")
    
    # Experimental Design
    print_section("Experimental Design", "🔬")
    visualize_design(state)
    
    # Pre-experiment checks
    checks = state.get("preexperiment_checks", {})
    if checks:
        print(f"\n   {bold('Pre-experiment Checks:')}")
        for check, passed in checks.items():
            status = success("✓ Pass") if passed else error("✗ Fail")
            print(f"      {status} {check}")
    
    # Monitoring Results
    print_section("Monitoring Results", "📊")
    
    print(f"   {bold('Sample Sizes:')}")
    actual_sizes = state.get("actual_sample_sizes", {})
    for group, size in actual_sizes.items():
        print(f"      {dim('•')} {group}: {size:,}")
    
    print(f"\n   {bold('Data Quality:')}")
    print_key_value("Quality Score", f"{state.get('data_quality_score', 0):.2%}", indent=6)
    print_key_value("SRM Detected", "Yes ⚠️" if state.get('srm_detected') else "No ✓", indent=6)
    print_key_value("Compliance Rate", f"{state.get('compliance_rate', 0):.1%}", indent=6)
    
    # Alerts
    alerts = state.get("monitoring_alerts", [])
    if alerts:
        print(f"\n   {warning('Monitoring Alerts:')}")
        for alert in alerts[:3]:
            print(f"      {warning('⚠️')} {alert.get('message', str(alert))}")
    
    # Statistical Analysis
    print_section("Statistical Analysis", "📈")
    visualize_results(state)
    
    # Heterogeneity
    heterogeneity = state.get("effect_heterogeneity", {})
    if heterogeneity:
        print(f"\n   {bold('Effect Heterogeneity (Subgroups):')}")
        subgroups = heterogeneity.get("subgroups", [])
        for sg in subgroups[:4]:
            name = sg.get("name", "Unknown")
            est = sg.get("estimate", 0)
            n = sg.get("n", 0)
            print(f"      {dim('•')} {name}: {est:.4f} (n={n:,})")
    
    # Final Decision
    print_section("Final Decision", "🎯")
    visualize_decision(state)
    
    # Knowledge Base Update
    print_section("Knowledge Base Update", "📚")
    
    learnings = state.get("learnings", [])
    if learnings:
        print(f"\n   {bold('Key Learnings:')}")
        for learning in learnings[:5]:
            print(f"      {dim('•')} {learning}")
    
    print(f"\n   {bold('Experiment Registered:')}")
    print_key_value("Experiment ID", state.get("experiment_id", "N/A"), indent=6)
    
    calibration = state.get("calibration_metrics", {})
    if calibration:
        print(f"\n   {bold('Power Calibration:')}")
        for metric, value in calibration.items():
            print_key_value(metric, f"{value:.2f}" if isinstance(value, float) else value, indent=6)


def save_results(state: ExperimentationState, scenario: ExperimentScenario, output_dir: str = "outputs"):
    """Save results to files."""
    print_section("Saving Results", "💾")
    
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # Helper to make state JSON serializable
    def make_serializable(obj):
        if isinstance(obj, dict):
            return {k: make_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, (list, tuple)):
            return [make_serializable(item) for item in obj]
        elif isinstance(obj, (int, float, str, bool, type(None))):
            return obj
        else:
            return str(obj)
    
    # Show the generated markdown report (generated during workflow)
    report_path = state.get("report_path")
    if report_path:
        print(f"   {success('✓')} Experiment Report: {report_path}")
    else:
        print(f"   {warning('⚠')} Markdown report not generated")
    
    # Save full state
    state_file = os.path.join(output_dir, f"experiment_{timestamp}.json")
    with open(state_file, 'w') as f:
        json.dump(make_serializable(dict(state)), f, indent=2)
    print(f"   {success('✓')} Full state: {state_file}")
    
    # Save executive summary
    summary = {
        "scenario": scenario.name,
        "timestamp": timestamp,
        "decision": state.get("decision_recommendation"),
        "rationale": state.get("decision_rationale"),
        "primary_estimate": state.get("primary_estimate"),
        "confidence_interval": state.get("confidence_interval"),
        "p_value": state.get("p_value"),
        "probability_exceeds_threshold": state.get("probability_exceeds_threshold"),
        "sample_sizes": state.get("actual_sample_sizes"),
        "guardrail_status": state.get("guardrail_status"),
        "expected_impact": state.get("expected_business_impact"),
        "report_path": report_path,
    }
    
    summary_file = os.path.join(output_dir, f"summary_{timestamp}.json")
    with open(summary_file, 'w') as f:
        json.dump(make_serializable(summary), f, indent=2)
    print(f"   {success('✓')} Summary: {summary_file}")
    
    # List visualizations
    experiment_id = state.get("experiment_id", "unknown")
    viz_files = [
        f"{experiment_id}_dag.png",
        f"{experiment_id}_allocation.png",
        f"{experiment_id}_power.png",
        f"{experiment_id}_effect.png",
        f"{experiment_id}_forest.png",
    ]
    
    print(f"\n   {info('Visualizations:')}")
    for viz in viz_files:
        viz_path = os.path.join(output_dir, viz)
        if os.path.exists(viz_path):
            print(f"      {success('✓')} {viz}")
        else:
            print(f"      {dim('○')} {viz} (not generated)")


def main():
    """Main demo entry point."""
    print_banner()
    
    # Select scenario
    scenario = select_scenario()
    
    # Initialize tracker
    tracker = WorkflowTracker()
    
    # Run experiment
    try:
        final_state = run_experiment(scenario, tracker)
        
        # Display results
        display_results(final_state, scenario)
        
        # Save results
        save_results(final_state, scenario)
        
        # Final summary
        print_section("Demo Complete", "🎉")
        
        decision = final_state.get("decision_recommendation", "unknown")
        decision_emoji = {"ship": "🚀", "iterate": "🔄", "stop": "🛑"}.get(decision, "❓")
        
        print(f"""
   {bold('Summary:')}
   
   • Scenario: {scenario.icon} {scenario.name}
   • Decision: {decision_emoji} {decision.upper()}
   • Agents Used: {len(final_state.get('agent_history', []))}
   • Workflow Stages: 9
   • Approval Gates: 2 (auto-approved for demo)
   
   {success('The multi-agent system successfully:')}
   ✓ Framed the business decision and defined KPIs
   ✓ Constructed a causal model with DAG
   ✓ Designed a statistically rigorous experiment
   ✓ Simulated monitoring with data quality checks
   ✓ Performed statistical inference with diagnostics
   ✓ Made a principled ship/no-ship recommendation
   ✓ Updated the knowledge base for future learning
   
   {info('For production use, set auto_approve=False to enable human approval gates.')}
        """)
        
        return final_state
        
    except Exception as e:
        print(f"\n{error('Demo failed:')} {str(e)}")
        import traceback
        traceback.print_exc()
        return None


if __name__ == "__main__":
    result = main()
