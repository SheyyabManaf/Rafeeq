"""
Example: Basic Business Experimentation Workflow

This minimal example shows how to use the ExperimentationSystem
for a simple A/B test scenario.

For a more comprehensive demo with rich output, see: demo_advanced.py
"""

import sys
sys.path.insert(0, '.')

from src.main import ExperimentationSystem


def main():
    """
    Minimal example of running an experiment workflow.
    
    This demonstrates the essential steps:
    1. Define business question and goals
    2. Set constraints
    3. Run the system
    4. Get the decision
    """
    
    # Define the experiment
    business_question = """
    Should we show a promotional banner on the homepage?
    Current conversion rate: 10%
    Target: Detect at least 1% lift
    """
    
    business_goals = [
        "Increase homepage conversion rate",
        "Do not increase bounce rate",
    ]
    
    constraints = {
        "can_randomize": True,
        "randomization_unit": "user",
        "timeline_days": 7,
        "budget": 10000,
        "baseline_rate": 0.10,
    }
    
    # Initialize and run
    print("🧪 Running Business Experimentation System...")
    print(f"   Question: {business_question.strip().split(chr(10))[0]}")
    print()
    
    system = ExperimentationSystem(auto_approve=True, verbose=True)
    
    result = system.run(
        business_question=business_question,
        business_goals=business_goals,
        constraints=constraints,
    )
    
    # Show key outputs
    print(f"\n📊 Results:")
    print(f"   Design: {result.get('design_family', 'N/A')}")
    print(f"   Sample Size: {result.get('sample_size_per_arm', 'N/A')} per arm")
    print(f"   Effect Estimate: {result.get('primary_estimate', 'N/A')}")
    print(f"   Decision: {result.get('decision_recommendation', 'N/A').upper()}")
    
    return result


if __name__ == "__main__":
    main()

