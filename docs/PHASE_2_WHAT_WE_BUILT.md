# Phase 2 — What We Built

**Status**: Complete  
**Run it**: `python main.py` or `python main.py --headed`

---

## New Files Created

```
aos/
├── runners/
│   ├── __init__.py
│   └── testrunner_playwright.py ← Node 1: runs tests, no LLM
├── agents/
│   ├── __init__.py
│   └── agent_review.py          ← Node 2: diagnoses failures with LLM
├── orchestrator/
│   ├── __init__.py
│   ├── state.py               ← Shared memory (GraphState)
│   └── graph.py               ← LangGraph wiring + conditional router
└── main.py                    ← Entry point
```

---

## File-by-File Breakdown

---

### `orchestrator/state.py` — Shared Memory

```python
class GraphState(TypedDict):
    task: str
    headed: bool
    test_output: str
    has_failures: bool
    review: str
    report: str
```

**Purpose**: The single source of truth that every node reads from and writes to.

This replaces Phase 1's growing `messages` list. Instead of the entire conversation history being re-sent each step, each node gets the whole state dict and returns only the keys it changed. LangGraph merges those changes back into the shared state automatically.

| Field | Set by | Read by |
|-------|--------|---------|
| `task` | `main.py` | (informational) |
| `headed` | `main.py` | `playwright_node` |
| `test_output` | `playwright_node` | `report_node`, `review_node` |
| `has_failures` | `playwright_node` | `_route` (the router) |
| `review` | `review_node` | `report_node` |
| `report` | `report_node` | caller in `main.py` |

---

### `runners/testrunner_playwright.py` — Node 1: `playwright_node`

```python
def playwright_node(state: GraphState) -> dict:
    cmd = [sys.executable, "-m", "pytest", state["test_path"],
           "-v", "--tb=short", "--no-header"]
    if state.get("headed"):
        cmd.append("--headed")
    result = subprocess.run(cmd, capture_output=True, text=True)
    return {
        "test_output": (result.stdout + result.stderr).strip(),
        "has_failures": result.returncode != 0,
    }
```

**Purpose**: Run the Playwright tests and capture the raw output.

**Key design decision — no LLM here**: In Phase 1, the LLM "decided" to call `run_playwright_test`. That was a learning exercise to show tool-calling. Now that the teaching is done, there is no reason to spend an LLM call on a deterministic shell command. `subprocess.run` is faster, cheaper, and more reliable.

**How it signals failure**: pytest exits with return code `0` when all tests pass and `1` when any fail. `result.returncode != 0` is the entire failure-detection logic.

**Headed mode**: When `state["headed"]` is `True`, `--headed` is appended to the pytest command, which pytest-playwright passes through to Chromium to open a visible browser window.

---

### `agents/agent_review.py` — Node 2: `review_node`

```python
SYSTEM_PROMPT = """You are a test automation expert..."""

def review_node(state: GraphState) -> dict:
    llm = ChatOllama(model="llama3.1:8b", temperature=0)
    response = llm.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=state["test_output"]),
    ])
    return {"review": response.content}
```

**Purpose**: Read the raw pytest output and produce a plain-English diagnosis for each failure.

**Key design decision — one-shot LLM call**: Unlike Phase 1's ReAct loop (think → tool → think → tool → ...), this node makes a single LLM call. The LLM already has everything it needs in `state["test_output"]`. No tools are needed — it's just reasoning about text. A loop would be wasted round-trips.

**`SYSTEM_PROMPT`**: The instructions that shape what the LLM outputs. It tells the model to be a test automation expert, structure the output consistently (name → assertion error → root cause → fix), and skip preamble. This is where the "personality" of the Review Agent lives. Phase 3 tuned this further — see `agents/agent_review.py` for the current prompt.

**Only runs when needed**: This node is only called when `has_failures` is `True`. If all tests pass, the graph router skips it entirely — no LLM token spend for a clean run.

---

### `orchestrator/graph.py` — The Wiring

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

**Purpose**: Declares how the nodes connect and what order they run in.

**`StateGraph(GraphState)`**: Creates a new graph that uses `GraphState` as its shared memory type.

**`add_node`**: Registers a function as a named node in the graph.

**`set_entry_point`**: Tells LangGraph where to start — always `playwright_node`.

**`add_conditional_edges`**: The router. After `playwright_node` finishes, LangGraph calls `_route(state)` and takes the path it returns.

**`_route`**:
```python
def _route(state: GraphState) -> str:
    return "review_node" if state["has_failures"] else "report_node"
```
One function, one decision. If there are failures, go to `review_node`. If not, skip straight to `report_node`.

**`graph.compile()`**: Validates the graph (checks for missing edges, orphaned nodes) and returns `app` — the runnable object. Nothing executes at compile time; it just prepares the runner.

---

### `report_node` (inside `graph.py`) — Plain Function, No Agent

```python
def report_node(state: GraphState) -> dict:
    lines = ["=" * 60, "AOS Report", "=" * 60, "", state["test_output"]]
    if state.get("review"):
        lines += ["", "--- Review Agent Analysis ---", "", state["review"]]
    report = "\n".join(lines)
    print(report)
    return {"report": report}
```

**Purpose**: Assemble and print the final output. Always the last node.

No LLM. No tools. Just string formatting. It reads whatever is in state and combines it into a human-readable report. If `review` is empty (all tests passed, `review_node` was skipped), the analysis section is omitted.

---

### `main.py` — Entry Point

```python
app.invoke({
    "task": "Run the Playwright login tests and review any failures.",
    "headed": "--headed" in sys.argv,
    "test_output": "",
    "has_failures": False,
    "review": "",
    "report": "",
})
```

**Purpose**: Set the initial state and start the graph.

`app.invoke()` kicks off the graph from the entry point (`playwright_node`) and blocks until the graph reaches `END`. The dict passed in is the starting state — every key must be present because `GraphState` is a `TypedDict`.

`"--headed" in sys.argv` — no argparse needed for a single flag. Checks whether `--headed` was passed on the command line and sets the `headed` field accordingly.

---

## What Changed Compared to Phase 1

| Phase 1 | Phase 2 |
|---------|---------|
| One agent, one file | Two agents, wired by a graph |
| Manual `for` loop drives the agent | LangGraph drives the graph automatically |
| LLM used to "decide" to run tests | `playwright_node` runs tests directly, no LLM |
| All context passed as a growing message list | Shared `GraphState` dict, each node writes only what it changes |
| Single output: LLM summary | Two-part output: raw test results + LLM analysis |
| No routing | Conditional router skips Review Agent if tests pass |
