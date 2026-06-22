"""
Phase 2 — Node 1: Playwright test runner.

Runs pytest and captures results. No LLM involved — we don't need one
to execute a shell command. The LLM is only called when reasoning is needed.
"""
import sys
import subprocess

from orchestrator.state import GraphState


def playwright_node(state: GraphState) -> dict:
    cmd = [sys.executable, "-m", "pytest", "playwright_tests/playwright_test_login.py",
           "-v", "--tb=short", "--no-header"]
    if state.get("headed"):
        cmd.append("--headed")
    result = subprocess.run(cmd, capture_output=True, text=True)
    return {
        "test_output": (result.stdout + result.stderr).strip(),
        "has_failures": result.returncode != 0,
    }
