"""
Example: Interactive Chat with Business Experimentation System

This demonstrates how to use the conversational interface to interact
with the multi-agent experimentation system.

Run: python examples/chat_example.py
"""

import sys
import asyncio
sys.path.insert(0, '.')

from src.agent import chat_complete, clear_session


async def chat_demo():
    """
    Demonstrate conversational interaction with the experimentation system.
    """
    print("🧪 Business Experimentation System")
    print("=" * 60)
    print()
    print("  I help you design, run, and analyze rigorous experiments")
    print("  — from simulation DoE to A/B tests and beyond.")
    print()
    print("  Try one of these:")
    print()
    print("  ⛏️  \"I have a mining fleet simulation with 4 factors:")
    print("      truck speed, payload, fleet size, and dispatch priority.")
    print("      I can run 80 simulations. Maximize throughput.\"")
    print()
    print("  🛒  \"Test if reducing checkout steps from 4 to 2 increases")
    print("      conversion. Baseline 3.2%, goal: 0.5% lift, 14 days.\"")
    print()
    print("  Commands: help | examples | guide | status | new | quit")
    print("=" * 60)
    print()
    
    session_id = "demo-session"
    
    while True:
        try:
            user_input = input("👤 You: ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() == 'quit':
                print("\n👋 Goodbye!")
                break
            
            if user_input.lower() == 'new':
                clear_session(session_id)
                print("🔄 Session cleared. Starting fresh conversation.")
                continue
            
            response = await chat_complete(user_input, thread_id=session_id)
            print(f"\n🤖 Assistant: {response}\n")
            
        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"\n❌ Error: {e}")
            print("Please try again.\n")


async def quick_test():
    """
    Quick non-interactive test of the chat system.
    """
    print("🧪 Quick Chat Test")
    print("=" * 50)
    
    test_prompts = [
        "What can you help me with?",
        "I want to test if a new banner increases conversions by 5%",
    ]
    
    session_id = "test-session"
    
    for prompt in test_prompts:
        print(f"\n👤 User: {prompt}")
        response = await chat_complete(prompt, thread_id=session_id)
        print(f"🤖 Assistant: {response}\n")
    
    print("✅ Test complete!")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Chat with the Experimentation System")
    parser.add_argument("--quick", action="store_true", help="Run quick test instead of interactive")
    args = parser.parse_args()
    
    if args.quick:
        asyncio.run(quick_test())
    else:
        asyncio.run(chat_demo())
