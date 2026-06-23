"""
AOS — entry point.

Run with:
    python main.py            # headless (default)
    python main.py --headed   # show the browser window
"""
import sys
from orchestrator.graph import app

if __name__ == "__main__":
    app.invoke({
        "task": "Run the Playwright login tests and review any failures.",
        "headed": "--headed" in sys.argv,
        "test_output": "",
        "has_failures": False,
        "ollama_available": True,
        "review": "",
        "report": "",
    })
