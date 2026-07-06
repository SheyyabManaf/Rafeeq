#!/usr/bin/env python3
"""
Demo: Complex Scenario Comparison
==================================

Demonstrates how the multi-agent experimentation system handles two extremes:

  Scenario 1 – MINIMAL INPUT
    User says: "test new homepage"
    → System must infer everything: KPI, baseline, MDE, budget, timeline, etc.
    → Intent parser detects missing fields, generates follow-up question,
      then fills in sensible defaults.

  Scenario 2 – RICH / COMPLEX INPUT
    User provides a detailed SaaS geo-pricing experiment with:
    can_randomize=False, DiD strategy, 3 guardrails, treatment/control geos,
    historical data, seasonal confounders, spillover concerns.
    → System extracts all parameters directly, picks quasi-experimental
      design (Difference-in-Differences), builds a complex DAG, etc.

Run from project root:
    python examples/demo_complex_scenarios.py [--minimal | --rich | --both]

Requires:
    - AZURE_OPENAI_ENDPOINT + AZURE_OPENAI_API_KEY  (or OPENAI_API_KEY)
    - pip install -r requirements.txt
"""

import sys
import os
import json
import time
import argparse
from datetime import datetime
from typing import Dict, Any, Optional

# ── Project root on path ────────────────────────────────────────────────
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.main import ExperimentationSystem
from src.tools.intent_parser import (
    _extract_parameters,
    _identify_missing_critical_fields,
    _apply_defaults,
    _build_defaults_summary,
    PARAMETER_DEFAULTS,
)


# =====================================================================
#  ANSI HELPERS
# =====================================================================

class C:
    """Compact colour helpers."""
    BOLD = "\033[1m"
    DIM  = "\033[2m"
    RED  = "\033[91m"
    GRN  = "\033[92m"
    YLW  = "\033[93m"
    BLU  = "\033[94m"
    MAG  = "\033[95m"
    CYN  = "\033[96m"
    END  = "\033[0m"


def bold(t):  return f"{C.BOLD}{t}{C.END}"
def dim(t):   return f"{C.DIM}{t}{C.END}"
def grn(t):   return f"{C.GRN}{t}{C.END}"
def red(t):   return f"{C.RED}{t}{C.END}"
def ylw(t):   return f"{C.YLW}{t}{C.END}"
def blu(t):   return f"{C.BLU}{t}{C.END}"
def cyn(t):   return f"{C.CYN}{t}{C.END}"
def mag(t):   return f"{C.MAG}{t}{C.END}"


def banner(text: str, width: int = 78, char: str = "═"):
    bar = char * width
    print(f"\n{C.MAG}{C.BOLD}{bar}")
    print(f"  {text}")
    print(f"{bar}{C.END}\n")


def section(text: str, icon: str = "▸"):
    print(f"\n  {C.CYN}{C.BOLD}{icon} {text}{C.END}")
    print(f"  {C.DIM}{'─' * (len(text) + 4)}{C.END}")


def kv(key: str, value, indent: int = 4):
    prefix = " " * indent
    print(f"{prefix}{C.DIM}•{C.END} {bold(key)}: {value}")


def ok(msg: str):   print(f"    {grn('✓')} {msg}")
def warn(msg: str):  print(f"    {ylw('⚠')} {msg}")
def fail(msg: str):  print(f"    {red('✗')} {msg}")


# =====================================================================
#  SCENARIO DEFINITIONS
# =====================================================================

MINIMAL_INPUT = "test new homepage"

RICH_INPUT = """\
We want to evaluate a new pricing model for our SaaS platform across
different geographic regions.

Context:
- Current pricing: flat $49/month for all regions
- Proposed pricing: region-adjusted pricing ($29-$69/month based on PPP)
- Treatment geos: Brazil, India, Poland, Indonesia
- Control geos: Mexico, Philippines, Romania, Thailand
- We have 18 months of historical revenue data per geo
- Current average monthly conversion from trial to paid: 4.2%
- Minimum detectable effect: 15% relative lift in conversion (≈0.63pp)
- We CANNOT randomize within a region – must use geo-level assignment
- Plan to use Difference-in-Differences approach
- Budget: $200,000
- Timeline: 8 weeks (56 days)

Guardrails:
1. Churn rate must not increase by more than 0.5pp
2. Customer satisfaction (NPS) must not drop below 40
3. Support ticket volume must not increase by more than 10%

Concerns:
- Seasonal effects (Q4 holiday spending) may confound results
- Possible spillover if users use VPN to get different prices
- Exchange rate fluctuations could affect revenue comparisons
"""


# =====================================================================
#  STEP 1: INTENT PARSING DEMO
# =====================================================================

def demo_intent_parsing(user_input: str, label: str) -> Dict[str, Any]:
    """
    Show the intent-parsing flow step by step.

    Returns the extracted dict so it can be reused.
    """
    section(f"Intent Parsing – {label}", "🔍")

    print(f"\n    {bold('User input')} ({len(user_input)} chars):")
    for line in user_input.strip().splitlines():
        print(f"    {dim('│')} {line}")

    # 1️⃣  LLM extraction
    print(f"\n    {cyn('Step 1')}: LLM extraction …")
    t0 = time.time()
    extracted = _extract_parameters(user_input)
    dt = time.time() - t0
    print(f"    Extracted {grn(str(len(extracted)))} fields in {dt:.1f}s")

    for k, v in extracted.items():
        tag = grn("●") if v is not None else ylw("○")
        display = v
        if isinstance(v, str) and len(v) > 80:
            display = v[:77] + "…"
        print(f"      {tag} {k}: {display}")

    # 2️⃣  Missing-field check
    missing = _identify_missing_critical_fields(extracted)
    print(f"\n    {cyn('Step 2')}: Critical-field check")
    if missing:
        for f in missing:
            warn(f"Missing: {f}")
        print(f"    → {ylw('Follow-up would be requested')}")
    else:
        ok("All critical fields present – no follow-up needed")

    # 3️⃣  Default application
    final = _apply_defaults(extracted)
    defaults_summary = _build_defaults_summary(extracted, final)
    print(f"\n    {cyn('Step 3')}: Defaults applied")
    if defaults_summary:
        for line in defaults_summary.splitlines():
            print(f"      {dim(line)}")
    else:
        ok("No defaults needed – user supplied everything")

    return final


# =====================================================================
#  STEP 2: FULL PIPELINE DEMO
# =====================================================================

def demo_pipeline(
    user_input: str,
    label: str,
    constraints_override: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Run the full 9-stage pipeline and display rich progress.
    """
    section(f"Full Pipeline – {label}", "🚀")

    system = ExperimentationSystem(auto_approve=True, verbose=True)

    # Build constraints (merge any overrides)
    constraints: Dict[str, Any] = {}
    if constraints_override:
        constraints.update(constraints_override)

    print(f"\n    Running all 9 stages + 2 approval gates …\n")
    t0 = time.time()

    result = system.run(
        business_question=user_input,
        constraints=constraints,
    )

    elapsed = time.time() - t0
    print(f"\n    {grn('Pipeline complete')} in {elapsed:.1f}s")

    return result


# =====================================================================
#  STEP 3: RESULT DISPLAY
# =====================================================================

def display_results(state: Dict[str, Any], label: str):
    """Pretty-print key outputs from the pipeline."""

    section(f"Results – {label}", "📊")

    # ── Causal model ────────────────────────────────────────────────
    print(f"\n    {bold('Causal Model')}")
    kv("Identification strategy", state.get("identification_strategy", "N/A"))
    kv("Estimands", state.get("estimands", []))
    kv("Randomization unit", state.get("randomization_unit", "N/A"))

    dag = state.get("dag", {})
    nodes = dag.get("nodes", [])
    edges = dag.get("edges", [])
    kv("DAG", f"{len(nodes)} nodes, {len(edges)} edges")

    # Node types breakdown
    if nodes:
        from collections import Counter
        type_counts = Counter(n.get("type", "unknown") for n in nodes)
        for ntype, cnt in type_counts.most_common():
            icons = {"treatment": "💊", "outcome": "🎯", "confounder": "🔀",
                     "mediator": "➡️", "collider": "⬅️"}
            print(f"        {icons.get(ntype, '•')} {ntype}: {cnt}")

    assumptions = state.get("causal_assumptions", [])
    if assumptions:
        kv("Key assumptions", "")
        for a in assumptions[:4]:
            print(f"        {dim('–')} {a}")

    # ── Experimental design ─────────────────────────────────────────
    print(f"\n    {bold('Experimental Design')}")
    kv("Design family", state.get("design_family", "N/A"))
    kv("Sample size / arm", state.get("sample_size_per_arm", "N/A"))
    power_val = state.get("power")
    kv("Power", f"{power_val * 100:.1f}%" if isinstance(power_val, (int, float)) else "N/A")
    kv("Allocation", state.get("allocation_ratios", "N/A"))

    var_red = state.get("variance_reduction_plan", {})
    if var_red:
        kv("Variance reduction", "")
        for method, enabled in (var_red.items() if isinstance(var_red, dict) else []):
            tag = grn("✓") if enabled else dim("✗")
            print(f"        {tag} {method}")

    # ── Monitoring ──────────────────────────────────────────────────
    print(f"\n    {bold('Monitoring')}")
    kv("SRM detected", "Yes ⚠️" if state.get("srm_detected") else "No ✓")
    kv("Compliance rate", f"{state.get('compliance_rate', 0):.1%}")
    kv("Data quality", f"{state.get('data_quality_score', 0):.2%}")

    actual = state.get("actual_sample_sizes", {})
    if actual:
        kv("Actual samples", "")
        for grp, n in actual.items():
            print(f"        {dim('–')} {grp}: {n:,}")

    # ── Statistical inference ───────────────────────────────────────
    print(f"\n    {bold('Statistical Inference')}")
    est = state.get("primary_estimate")
    ci  = state.get("confidence_interval")
    pv  = state.get("p_value")
    prob = state.get("probability_exceeds_threshold")

    kv("Effect estimate", f"{est:.4f}" if est is not None else "N/A")
    if ci:
        kv("95 % CI", f"[{ci[0]:.4f}, {ci[1]:.4f}]")
    if pv is not None:
        colour = grn if pv < 0.05 else ylw if pv < 0.10 else red
        kv("p-value", colour(f"{pv:.4f}"))
    if prob is not None:
        colour = grn if prob > 0.90 else ylw if prob > 0.80 else red
        kv("P(effect > MDE)", colour(f"{prob:.1%}"))

    guardrails = state.get("guardrail_status", {})
    if guardrails:
        kv("Guardrails", "")
        for metric, status in guardrails.items():
            icon = grn("✅") if status == "ok" else ylw("⚠️") if status == "warning" else red("❌")
            print(f"        {icon} {metric}: {status}")

    # ── Decision ────────────────────────────────────────────────────
    print(f"\n    {bold('Decision')}")
    decision = state.get("decision_recommendation", "unknown")
    emoji = {"ship": "🚀", "iterate": "🔄", "stop": "🛑"}.get(decision, "❓")
    colour_fn = {"ship": grn, "iterate": ylw, "stop": red}.get(decision, dim)
    kv("Recommendation", colour_fn(f"{emoji} {decision.upper()}"))

    rationale = state.get("decision_rationale", "")
    if rationale:
        # word-wrap to ~70 chars
        words = rationale.split()
        line = "        "
        for w in words:
            if len(line) + len(w) > 74:
                print(line)
                line = "        "
            line += w + " "
        if line.strip():
            print(line)

    impact = state.get("expected_business_impact", {})
    if impact:
        kv("Expected impact", "")
        for m, v in impact.items():
            if isinstance(v, (int, float)):
                print(f"        {dim('–')} {m}: {v:,.2f}")
            else:
                print(f"        {dim('–')} {m}: {v}")

    # ── Knowledge base ──────────────────────────────────────────────
    learnings = state.get("learnings", [])
    if learnings:
        print(f"\n    {bold('Learnings')}")
        for l in learnings[:5]:
            print(f"        {dim('–')} {l}")

    # ── Progress messages ───────────────────────────────────────────
    progress = state.get("progress_messages", [])
    if progress:
        print(f"\n    {bold('Progress trace')} ({len(progress)} messages)")
        for pm in progress:
            stage = pm.get("stage", "?")
            agent = pm.get("agent", "?")
            status = pm.get("status", "?")
            msg = pm.get("message", "")
            icon = "🟢" if status == "completed" else "🔵" if status == "starting" else "🟡"
            print(f"      {icon} [{stage}] {agent}: {msg[:80]}")


# =====================================================================
#  STEP 4: SIDE-BY-SIDE COMPARISON
# =====================================================================

def compare_scenarios(minimal_state: Dict[str, Any], rich_state: Dict[str, Any]):
    """Print a concise side-by-side comparison table."""

    banner("SIDE-BY-SIDE COMPARISON")

    rows = [
        ("Input length",
         f"{len(MINIMAL_INPUT)} chars",
         f"{len(RICH_INPUT)} chars"),
        ("Identification strategy",
         minimal_state.get("identification_strategy", "N/A"),
         rich_state.get("identification_strategy", "N/A")),
        ("Design family",
         minimal_state.get("design_family", "N/A"),
         rich_state.get("design_family", "N/A")),
        ("Sample / arm",
         str(minimal_state.get("sample_size_per_arm", "N/A")),
         str(rich_state.get("sample_size_per_arm", "N/A"))),
        ("Power",
         f"{minimal_state.get('power', 0) * 100:.0f}%" if minimal_state.get("power") else "N/A",
         f"{rich_state.get('power', 0) * 100:.0f}%" if rich_state.get("power") else "N/A"),
        ("DAG nodes",
         str(len(minimal_state.get("dag", {}).get("nodes", []))),
         str(len(rich_state.get("dag", {}).get("nodes", [])))),
        ("DAG edges",
         str(len(minimal_state.get("dag", {}).get("edges", []))),
         str(len(rich_state.get("dag", {}).get("edges", [])))),
        ("Guardrails",
         str(len(minimal_state.get("guardrail_status", {}))),
         str(len(rich_state.get("guardrail_status", {})))),
        ("Decision",
         minimal_state.get("decision_recommendation", "N/A").upper(),
         rich_state.get("decision_recommendation", "N/A").upper()),
        ("Progress msgs",
         str(len(minimal_state.get("progress_messages", []))),
         str(len(rich_state.get("progress_messages", [])))),
    ]

    # Print header
    col_w = 28
    h1 = "Metric".ljust(col_w)
    h2 = "Minimal".ljust(col_w)
    h3 = "Rich".ljust(col_w)
    print(f"    {bold(h1)} {bold(h2)} {bold(h3)}")
    print(f"    {'─' * col_w} {'─' * col_w} {'─' * col_w}")

    for label_text, mv, rv in rows:
        l = label_text.ljust(col_w)
        m = str(mv).ljust(col_w)
        r = str(rv).ljust(col_w)
        print(f"    {l} {m} {r}")


# =====================================================================
#  MAIN
# =====================================================================

def run_scenario(user_input: str, label: str,
                 constraints_override: Optional[Dict[str, Any]] = None):
    """Run a full scenario: parse → pipeline → display."""
    banner(f"SCENARIO: {label.upper()}", char="═")

    parsed = demo_intent_parsing(user_input, label)
    state = demo_pipeline(user_input, label, constraints_override)
    display_results(state, label)

    return state


def main():
    parser = argparse.ArgumentParser(
        description="Demo: Complex Scenario Comparison for the Experimentation System"
    )
    parser.add_argument(
        "--minimal", action="store_true",
        help="Run only the minimal-input scenario"
    )
    parser.add_argument(
        "--rich", action="store_true",
        help="Run only the rich-input scenario"
    )
    parser.add_argument(
        "--both", action="store_true", default=True,
        help="Run both scenarios and compare (default)"
    )
    args = parser.parse_args()

    # If user picked a single scenario, disable --both
    if args.minimal or args.rich:
        args.both = False

    banner("MULTI-AGENT EXPERIMENTATION SYSTEM  –  COMPLEX SCENARIO DEMO", char="═")
    print(f"    {dim('Date:')} {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"    {dim('Python:')} {sys.version.split()[0]}")
    print()

    minimal_state = None
    rich_state = None

    # ── Scenario 1: Minimal Input ───────────────────────────────────
    if args.minimal or args.both:
        minimal_state = run_scenario(MINIMAL_INPUT, "Minimal Input")

    # ── Scenario 2: Rich Input ──────────────────────────────────────
    if args.rich or args.both:
        rich_constraints = {
            "can_randomize": False,
            "randomization_unit": "geo",
            "timeline_days": 56,
            "budget": 200000,
            "baseline_rate": 0.042,
            "treatment_geos": ["Brazil", "India", "Poland", "Indonesia"],
            "control_geos": ["Mexico", "Philippines", "Romania", "Thailand"],
            "historical_data_months": 18,
            "identification_strategy": "difference_in_differences",
        }
        rich_state = run_scenario(RICH_INPUT, "Rich Input", rich_constraints)

    # ── Comparison ──────────────────────────────────────────────────
    if args.both and minimal_state and rich_state:
        compare_scenarios(minimal_state, rich_state)

    # ── Done ────────────────────────────────────────────────────────
    banner("DEMO COMPLETE", char="═")
    print(f"    The demo showcased how the same {bold('7-agent, 9-stage')} pipeline")
    print(f"    handles vastly different levels of user input:\n")
    print(f"    {cyn('Minimal')}: 3 words → system infers KPI, baseline, MDE, budget,")
    print(f"              timeline, picks simple A/B design.\n")
    print(f"    {cyn('Rich')}:    Complex geo-pricing experiment → system preserves all")
    print(f"              user-supplied detail, picks Difference-in-Differences,")
    print(f"              builds a rich DAG with confounders and mediators.\n")


if __name__ == "__main__":
    main()
