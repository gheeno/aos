"""
Phase 3 — LangGraph orchestration.

Wires playwright_node → (conditional) → review_node → report_node.
report_node saves a timestamped Markdown file to reports/ in addition to printing.
"""
import os
import datetime

from langgraph.graph import StateGraph, END

from orchestrator.state import GraphState
from runners.testrunner_playwright import playwright_node
from agents.agent_review import review_node


def report_node(state: GraphState) -> dict:
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    filename_ts = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    lines = [
        "# AOS Report",
        "",
        f"**Run**: {timestamp}",
        f"**Test path**: `{state.get('test_path', 'playwright_tests/')}`",
        "",
        "## Test Output",
        "",
        f"```\n{state['test_output']}\n```",
    ]

    if state.get("review"):
        lines += ["", "## Review Agent Analysis", "", state["review"]]
    elif state["test_output"].startswith("Error:"):
        lines += ["", "## Review Agent Analysis", "", "Skipped — no tests ran (see error above)."]
    else:
        lines += ["", "## Review Agent Analysis", "", "All tests passed — no review needed."]

    report = "\n".join(lines)
    print(report)

    os.makedirs("reports", exist_ok=True)
    report_path = f"reports/{filename_ts}.md"
    with open(report_path, "w") as f:
        f.write(report)
    print(f"\nReport saved → {report_path}")

    return {"report": report}


def _route(state: GraphState) -> str:
    return "review_node" if state["has_failures"] else "report_node"


graph = StateGraph(GraphState)

graph.add_node("playwright_node", playwright_node)
graph.add_node("review_node", review_node)
graph.add_node("report_node", report_node)

graph.set_entry_point("playwright_node")

graph.add_conditional_edges(
    "playwright_node",
    _route,
    {"review_node": "review_node", "report_node": "report_node"},
)

graph.add_edge("review_node", "report_node")
graph.add_edge("report_node", END)

app = graph.compile()
