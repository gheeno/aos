"""
Phase 2 — LangGraph orchestration.

Wires playwright_node → (conditional) → review_node → report_node.
The router checks state["has_failures"] to decide whether review is needed.
"""
from langgraph.graph import StateGraph, END

from orchestrator.state import GraphState
from runners.testrunner_playwright import playwright_node
from agents.agent_review import review_node


def report_node(state: GraphState) -> dict:
    lines = ["=" * 60, "AOS Report", "=" * 60, "", state["test_output"]]
    if state.get("review"):
        lines += ["", "--- Review Agent Analysis ---", "", state["review"]]
    report = "\n".join(lines)
    print(report)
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
