"""
Phase 3 — Node 1: Playwright test runner.

Reads test_path from state so the caller controls what runs.
No LLM involved — shell commands need no reasoning.
"""
import os
import sys
import subprocess

from orchestrator.state import GraphState


def playwright_node(state: GraphState) -> dict:
    test_path = state.get("test_path", "playwright_tests/")

    if not os.path.exists(test_path):
        return {
            "test_output": f"Error: test path '{test_path}' does not exist.",
            "has_failures": False,
        }

    cmd = [sys.executable, "-m", "pytest", test_path,
           "-v", "--tb=short", "--no-header"]
    if state.get("headed"):
        cmd.append("--headed")

    result = subprocess.run(cmd, capture_output=True, text=True)

    output = (result.stdout + result.stderr).strip()
    if not output:
        output = "No test output captured."

    return {
        "test_output": output,
        "has_failures": result.returncode != 0,
    }
