# Phase 2 Plan — Review Agent + LangGraph Orchestration

**Status**: COMPLETE  
**Goal of this phase**: Wire both agents together with LangGraph so the system can run Playwright tests, detect failures, route to a Review Agent for analysis, and print a unified report.

---

## What We're Building in Phase 2

By the end of Phase 2 you will have:

1. A `GraphState` TypedDict — the shared memory that flows between agents
2. `runners/testrunner_playwright.py` — the playwright node (no LLM, just runs pytest)
3. `agents/agent_review.py` — a new agent that reads test output and diagnoses failures
4. `orchestrator/graph.py` — the StateGraph that wires both nodes with a conditional router
5. `main.py` — the single entry point that kicks off the whole graph

**What we are NOT building in Phase 2**: Prompt tuning, HTML reports, CI integration. That's Phase 3.

---

## Why LangGraph Instead of the Manual Loop?

In Phase 1 you wrote the ReAct loop by hand — the `for step in range(...)` loop in `playwright_agent_v1.py`. That was intentional. You needed to see what an "agent loop" actually is before a framework hides it.

LangGraph replaces the manual loop with a graph of nodes and edges. The benefit isn't magic — it's that:
- State flows between agents automatically (no passing dicts by hand)
- Conditional routing is declared in one place, not scattered in if/else
- Each node is a pure function: easy to test, easy to replace

---

## Architecture

```
main.py
  └── orchestrator/graph.py  ← StateGraph definition
        ├── playwright_node   ← Agent 1: runs tests, extracts failures
        │     [conditional edge: has_failures?]
        ├── review_node       ← Agent 2: diagnoses failures (skipped if all pass)
        └── report_node       ← Plain function: formats + prints final output
```

Data flows as `GraphState` through every node. Nodes read what they need, write what they produce.

---

## Shared State

```python
# orchestrator/state.py
from typing import TypedDict

class GraphState(TypedDict):
    task: str           # Initial human request
    headed: bool        # True = show browser window; False = headless
    test_output: str    # Raw pytest output from playwright_node
    has_failures: bool  # True if pytest exited non-zero
    review: str         # Review Agent's analysis (empty string if no failures)
    report: str         # Final formatted output
```

One file, one TypedDict. No classes, no Pydantic, no inheritance — TypedDict is all LangGraph needs.

---

## Node Breakdown

### Node 1: `playwright_node` (runners/testrunner_playwright.py)

**What it does**: Runs the Playwright tests, captures output, sets `has_failures`.

**Key difference from v1**: In v1 the agent used the LLM to decide whether to call the tool. Here the node calls `run_playwright_test` directly — the LLM isn't needed for "run this file", it was only used in v1 to demonstrate tool-calling. Simpler, faster, no wasted tokens.

**Writes to state**:
- `test_output` — raw pytest stdout/stderr
- `has_failures` — True if pytest exit code is non-zero

```python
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
```

No LLM call in this node. The LLM is only needed when we want reasoning, not when we want a deterministic shell command.

### Node 2: `review_node` (agents/agent_review.py)

**What it does**: Sends the raw test output to the LLM with a focused system prompt and gets a diagnosis back.

**Only runs when**: `has_failures` is True (the conditional edge skips it otherwise).

**Writes to state**:
- `review` — the LLM's plain-English failure analysis

```python
SYSTEM_PROMPT = """You are a test automation expert. You will receive pytest output containing one or more test failures.
For each failed test:
1. Name the test
2. State what assertion or error caused the failure (one sentence)
3. Give the most likely root cause (one sentence)
4. Suggest one concrete fix

Be direct. No preamble. No markdown headers. Output one block per failure."""

def review_node(state: GraphState) -> dict:
    llm = ChatOllama(model="llama3.1:8b", temperature=0)
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=state["test_output"]),
    ]
    response = llm.invoke(messages)
    return {"review": response.content}
```

No tool loop needed here — the LLM receives all the context it needs in one shot. A ReAct loop would be waste.

### Node 3: `report_node` (in graph.py — plain function, no agent)

**What it does**: Assembles the final output from state and prints it.

**No LLM**. This is just string formatting.

```python
def report_node(state: GraphState) -> dict:
    lines = ["=" * 60, "AOS Report", "=" * 60, "", state["test_output"]]
    if state["review"]:
        lines += ["", "--- Review Agent Analysis ---", "", state["review"]]
    report = "\n".join(lines)
    print(report)
    return {"report": report}
```

---

## Conditional Router

```python
def _route(state: GraphState) -> str:
    return "review_node" if state["has_failures"] else "report_node"
```

One function, one decision. LangGraph calls this after `playwright_node` completes and uses the return value to pick the next node.

---

## Graph Wiring (orchestrator/graph.py)

```python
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
```

---

## main.py

```python
import sys
from orchestrator.graph import app

if __name__ == "__main__":
    app.invoke({
        "task": "Run the Playwright login tests and review any failures.",
        "headed": "--headed" in sys.argv,
        "test_output": "",
        "has_failures": False,
        "review": "",
        "report": "",
    })
```

Run headless (default) or with a visible browser:
```bash
python main.py
python main.py --headed
```

---

## Files Delivered in Phase 2

Core orchestration (as planned):
```
aos/
├── agents/
│   ├── __init__.py
│   └── agent_review.py            ← review_node function + SYSTEM_PROMPT
├── runners/
│   ├── __init__.py
│   └── testrunner_playwright.py   ← playwright_node (no LLM, runs pytest)
├── orchestrator/
│   ├── __init__.py
│   ├── state.py                   ← GraphState TypedDict
│   └── graph.py                   ← StateGraph, router, compiled app
└── main.py                        ← Entry point
```

Additional work completed after core Phase 2:
```
├── agents/
│   ├── agent_playwright_v1.py     ← Phase 1 reference agent (moved from root)
│   └── agent_smoke_test.py        ← LLM smoke test (moved from root)
├── playwright_tests/              ← renamed from sample_tests/
│   ├── features/
│   │   └── login.feature          ← Gherkin BDD scenarios
│   ├── pages/
│   ├── conftest.py
│   ├── playwright_test_login.py   ← original pytest-style tests
│   └── playwright_test_login_bdd.py ← BDD step defs + scenarios()
├── docs/
│   ├── BDD_GUIDE.md
│   ├── PHASE_2_ELI5.md
│   └── PHASE_2_WHAT_WE_BUILT.md
└── README.md
```

---

## Phase 2 Success Criteria

- [x] `python main.py` runs without error
- [x] When tests have failures: output shows pytest results AND a review section
- [x] When all tests pass (manually flip the test to pass): output shows results with no review section
- [x] Each node can be imported and called independently (testable in isolation)

---

## Learning Checkpoints

| Concept | Where you see it |
|---------|-----------------|
| TypedDict as shared state | `orchestrator/state.py` |
| Node = pure function that reads/writes state | `runners/testrunner_playwright.py`, `agents/agent_review.py` |
| Conditional routing | `_route` + `add_conditional_edges` in `orchestrator/graph.py` |
| LLM as reasoning tool, not as task executor | `review_node` uses LLM; `playwright_node` doesn't |
| Graph compilation | `graph.compile()` in `orchestrator/graph.py` |
| ReAct loop vs. single-shot LLM call | Compare `agents/agent_playwright_v1.py` to `agents/agent_review.py` |
| BDD / Gherkin test structure | `playwright_tests/features/login.feature` + `playwright_test_login_bdd.py` |
| Folder organisation by tech type | `agents/`, `runners/`, `playwright_tests/`, `orchestrator/` |

---

## Risks & Notes

| Risk | Mitigation |
|------|-----------|
| LLM analysis quality may be poor | System prompt is tuned for brevity; Phase 3 refines it |
| Ollama not running when main.py starts | Add `ollama serve` check in main.py startup |
| test_output too long for context window | `--tb=short` keeps it compact; flag if truncated |
