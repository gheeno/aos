# Phase 2 — Explained Like You're 5

---

## What Did Phase 2 Add?

Phase 1 was one person doing everything: running the tests AND explaining what went wrong.

Phase 2 splits that into a **team of two workers with a manager in the middle** who decides who does what.

---

## The Team

```
You (main.py)
  └── The Manager (graph.py)
        ├── Worker 1: The Test Runner (playwright_node)
        ├── Worker 2: The Analyst    (review_node)      ← only called if tests fail
        └── Worker 3: The Reporter   (report_node)
```

---

## The Clipboard (GraphState)

Before anyone starts work, you put a clipboard in the middle of the table.

```python
# orchestrator/state.py

class GraphState(TypedDict):
    task: str           # the job description
    headed: bool        # "do you want to see the browser?"
    test_output: str    # what the Test Runner writes down after tests run
    has_failures: bool  # did anything fail? (yes/no checkbox)
    review: str         # what the Analyst writes down after reading the output
    report: str         # the final printout everyone reads
```

Every worker reads from this clipboard and writes their results back to it.  
Nobody passes notes directly to each other — everything goes through the clipboard.

This is called **shared state**. It's the memory of the entire run.

---

## Worker 1 — The Test Runner (`runners/testrunner_playwright.py`)

```python
def playwright_node(state: GraphState) -> dict:
    ...runs pytest...
    return {
        "test_output": "...everything pytest printed...",
        "has_failures": True,   # or False
    }
```

**Job**: Open a browser, run the login tests, write down what happened.

**Does it use AI?** No. This is just `subprocess.run` — the same as typing `pytest` in your terminal. No AI needed to push a button.

**What it writes on the clipboard**:
- `test_output` — the full pytest printout
- `has_failures` — a yes/no: did anything fail?

Think of this worker as the person who physically runs the test suite and circles any red marks on the results sheet.

---

## The Manager's Decision (`_route` in `graph.py`)

After Worker 1 is done, the Manager looks at the clipboard and asks one question:

```python
def _route(state: GraphState) -> str:
    return "review_node" if state["has_failures"] else "report_node"
```

> "Did anything fail?"
> - **Yes** → call the Analyst (Worker 2)
> - **No** → skip straight to the Reporter (Worker 3)

This is called a **conditional edge**. The path through the team changes depending on what happened. If everything passed, Worker 2 never gets out of their chair.

---

## Worker 2 — The Analyst (`agents/agent_review.py`)

```python
def review_node(state: GraphState) -> dict:
    llm = ChatOllama(model="llama3.1:8b", temperature=0)
    response = llm.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=state["test_output"]),
    ])
    return {"review": response.content}
```

**Job**: Read the test output and explain what went wrong in plain English.

**Does it use AI?** Yes. This is the one place in Phase 2 where the LLM is called. The Analyst reads the raw pytest output (from the clipboard) and writes a diagnosis.

**The System Prompt** is the job description handed to the LLM:

```
"You are a test automation expert.
For each failed test:
1. Name the test
2. What error caused it
3. Most likely root cause
4. One concrete fix"
```

This shapes how the LLM responds. Without it, the LLM might ramble. With it, you get a consistent, structured answer every time.

**What it writes on the clipboard**:
- `review` — the plain-English diagnosis of the failures

Think of this worker as the senior QA engineer who reads the red-marked results sheet and writes a post-mortem.

---

## Worker 3 — The Reporter (`report_node` in `graph.py`)

```python
def report_node(state: GraphState) -> dict:
    lines = ["AOS Report", state["test_output"]]
    if state.get("review"):
        lines += ["--- Review Agent Analysis ---", state["review"]]
    print("\n".join(lines))
    return {"report": ...}
```

**Job**: Put it all together and print the final output.

**Does it use AI?** No. This is just string formatting.

It reads from the clipboard:
- Always: the raw test output
- Only if tests failed: the Analyst's review

Then prints everything in one clean block.

---

## The Manager's Blueprint (`graph.py`)

The Manager doesn't improvise. They follow a blueprint drawn up in advance:

```python
graph = StateGraph(GraphState)          # start a new blueprint

graph.add_node("playwright_node", ...)  # register Worker 1
graph.add_node("review_node", ...)      # register Worker 2
graph.add_node("report_node", ...)      # register Worker 3

graph.set_entry_point("playwright_node")  # always start with Worker 1

graph.add_conditional_edges(            # after Worker 1: check the clipboard,
    "playwright_node",                  # then route to Worker 2 or Worker 3
    _route,
    {...}
)

graph.add_edge("review_node", "report_node")  # Worker 2 always feeds Worker 3
graph.add_edge("report_node", END)            # Worker 3 is always last

app = graph.compile()   # validate the blueprint and get it ready to run
```

`graph.compile()` is like printing the org chart and pinning it to the wall. After this, `app` is the runnable version of everything above.

---

## How `main.py` Starts Everything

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

This is you walking up to the Manager and handing them a clipboard with:
- The job description filled in
- A checkbox ticked for "headed mode or not"
- Everything else blank — the workers will fill it in

`app.invoke()` hands the clipboard to Worker 1 and waits. LangGraph handles the rest — routing between workers, updating the clipboard, knowing when to stop.

---

## The Overall Flow — Mermaid Diagram

```mermaid
flowchart TD
    A([main.py\napp.invoke]) --> B

    B["playwright_node\n―――――――――――――\nRuns pytest via subprocess\nNo LLM\n―――――――――――――\nWrites: test_output\nWrites: has_failures"]

    B --> C{_route\nhas_failures?}

    C -- Yes --> D["review_node\n―――――――――――――\nSends test_output to LLM\nOne-shot call, no tool loop\n―――――――――――――\nWrites: review"]

    C -- No --> E

    D --> E["report_node\n―――――――――――――\nFormats test_output + review\nNo LLM\nPrints final output\n―――――――――――――\nWrites: report"]

    E --> F([END])

    style A fill:#4a9eff,color:#fff
    style B fill:#2d6a4f,color:#fff
    style C fill:#e9c46a,color:#000
    style D fill:#e76f51,color:#fff
    style E fill:#2d6a4f,color:#fff
    style F fill:#4a9eff,color:#fff
```

---

## Where the LLM Is (and Isn't)

| Node | Uses LLM? | Why |
|------|-----------|-----|
| `playwright_node` | No | Running a shell command needs no reasoning |
| `review_node` | Yes | Reading failures and diagnosing them needs reasoning |
| `report_node` | No | Formatting a string needs no reasoning |

The rule: **only call the LLM when the task actually needs thinking.** Everything else is regular Python.

---

## One Sentence Summary

Phase 2 replaced the single-agent manual loop with a graph of three workers — a test runner, an analyst, and a reporter — where the analyst is only woken up when there's something to analyze.
