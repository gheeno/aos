"""
Phase 2 — LangGraph orchestration.

Wires playwright_node → (conditional) → review_node → report_node.
The router checks state["has_failures"] and Ollama reachability before
routing to review_node.
"""
import httpx
from langgraph.graph import StateGraph, END

from orchestrator.state import GraphState
from runners.testrunner_playwright import playwright_node
from agents.agent_review import review_node


def _ollama_alive() -> bool:
    try:
        return httpx.get("http://localhost:11434", timeout=2).status_code == 200
    except Exception:
        return False


def report_node(state: GraphState) -> dict:
    lines = ["=" * 60, "AOS Report", "=" * 60, "", state["test_output"]]
    if state.get("review"):
        lines += ["", "--- Review Agent Analysis ---", "", state["review"]]
    elif state["has_failures"] and not state.get("ollama_available", True):
        lines += ["", "--- Review Agent Analysis ---", "", "[LLM unavailable — start Ollama with `ollama serve` and re-run for analysis]"]
    report = "\n".join(lines)
    print(report)
    return {"report": report}


def _route(state: GraphState) -> str:
    if not state["has_failures"]:
        return "report_node"
    alive = _ollama_alive()
    # ponytail: writes ollama_available into state as a side-effect of routing
    state["ollama_available"] = alive
    return "review_node" if alive else "report_node"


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
