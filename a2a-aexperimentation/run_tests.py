#!/usr/bin/env python
"""
Run progressive tests for the experimentation system.

Usage:
    python run_tests.py              # Run all tests
    python run_tests.py --stage 1    # Run tests up to stage 1 (decision framing)
    python run_tests.py --stage 3    # Run tests up to stage 3 (DoE)
    python run_tests.py --verbose    # Run with verbose output
"""

import subprocess
import sys
import argparse


def main():
    parser = argparse.ArgumentParser(description="Run progressive experimentation tests")
    parser.add_argument(
        "--stage", 
        type=int, 
        choices=range(1, 9),
        help="Run tests up to specified stage (1-8)"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Verbose output"
    )
    parser.add_argument(
        "--file", "-f",
        type=int,
        choices=range(1, 9),
        help="Run specific test file (1-8)"
    )
    
    args = parser.parse_args()
    
    test_files = [
        "tests/test_01_decision_framing.py",
        "tests/test_02_causal.py",
        "tests/test_03_doe.py",
        "tests/test_04_governance.py",
        "tests/test_05_monitoring.py",
        "tests/test_06_inference.py",
        "tests/test_07_decision.py",
        "tests/test_08_knowledge_base.py",
    ]
    
    if args.file:
        # Run specific test file
        files_to_run = [test_files[args.file - 1]]
    elif args.stage:
        # Run tests up to specified stage
        files_to_run = test_files[:args.stage]
    else:
        # Run all tests
        files_to_run = test_files
    
    # Build pytest command
    cmd = ["python", "-m", "pytest"]
    
    if args.verbose:
        cmd.append("-v")
    
    cmd.extend(files_to_run)
    
    print(f"Running: {' '.join(cmd)}")
    print("-" * 60)
    
    result = subprocess.run(cmd)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
