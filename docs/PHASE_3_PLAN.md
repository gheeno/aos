# Phase 3 Plan — Prompt Tuning, Reporting & Edge Cases

**Status**: DRAFT — Awaiting Review  
**Goal of this phase**: Make the system production-quality — better LLM output, saved reports, flexible test targeting, BDD-aware analysis, and graceful handling of failure scenarios.

---

## What Phase 2 Left Behind

Phase 2 proved the system works end-to-end. It left three rough edges on purpose:

1. **Hardcoded test path** — `runners/testrunner_playwright.py` always runs `playwright_tests/playwright_test_login.py`. It ignores the BDD test file and can't run any other test suite.
2. **Basic system prompt** — `agents/agent_review.py` gives the LLM minimal instructions. It doesn't know about BDD scenario names, doesn't distinguish assertion failures from setup errors, and its output format varies run-to-run.
3. **No saved output** — `report_node` only prints to the terminal. Nothing is saved to disk. Re-running overwrites the screenshots but leaves no audit trail.

Phase 3 fixes all three, plus adds startup safety and edge case handling.

---

## What We're Building in Phase 3

By the end of Phase 3 you will have:

1. **Flexible test runner** — `testrunner_playwright.py` accepts a test path from state instead of a hardcoded string
2. **Tuned system prompt** — `agent_review.py` SYSTEM_PROMPT updated to handle both standard pytest output and BDD scenario output
3. **Markdown report file** — `report_node` saves output to `reports/YYYY-MM-DD_HH-MM-SS.md` in addition to printing
4. **Ollama health check** — `main.py` checks Ollama is reachable before invoking the graph
5. **Edge case guards** — empty test output, all-pass runs, Ollama timeout

**What we are NOT building in Phase 3**: HTML dashboards, CI/CD integration, parallel test execution. Those are Phase 4+ if needed.

---

## Change 1: Flexible Test Runner

### Current problem

```python
# runners/testrunner_playwright.py — hardcoded, can't run BDD tests
cmd = [sys.executable, "-m", "pytest", "playwright_tests/playwright_test_login.py", ...]
```

### Fix: read `test_path` from state

Add `test_path` to `GraphState` so the caller can control what gets run.

**`orchestrator/state.py`** — add one field:
```python
class GraphState(TypedDict):
    task: str
    headed: bool
    test_path: str      # ← NEW: path(s) to pass to pytest
    test_output: str
    has_failures: bool
    review: str
    report: str
```

**`runners/testrunner_playwright.py`** — read from state:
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

**`main.py`** — caller now decides what to run:
```python
app.invoke({
    "task": "Run the login tests and review any failures.",
    "headed": "--headed" in sys.argv,
    "test_path": "playwright_tests/",   # run ALL tests: standard + BDD
    ...
})
```

Passing `"playwright_tests/"` runs the whole suite. Passing a specific file runs just that file. The runner doesn't need to know which.

---

## Change 2: Tuned System Prompt

### Current problem

The SYSTEM_PROMPT in `agents/agent_review.py` is generic:

```
For each failed test:
1. Name the test
2. State what assertion or error caused the failure
3. Give the most likely root cause
4. Suggest one concrete fix
```

This works but has two gaps:
- It doesn't tell the LLM how to interpret BDD scenario names (e.g. `test_invalid_credentials_show_an_error_message` vs `test_invalid_login_shows_error`)
- It doesn't distinguish between assertion failures (wrong expected value) and setup/fixture failures (test couldn't even start)

### Fix: expanded SYSTEM_PROMPT

```python
SYSTEM_PROMPT = """You are a senior test automation engineer reviewing pytest output.

The output may contain standard pytest tests OR BDD (Gherkin) scenarios.
BDD test names follow the pattern: test_<scenario_name_in_snake_case>.

For each FAILED test, output exactly this structure — no extra text, no markdown:

TEST: <full test name>
TYPE: [assertion failure | setup failure | timeout | other]
STEP FAILED: <the specific assertion or step that broke — one sentence>
ROOT CAUSE: <most likely reason — one sentence>
FIX: <one concrete code change to make it pass>

Separate each block with a blank line.
If a test name looks like a BDD scenario, reference the Gherkin step that failed, not the Python function name."""
```

Why each addition:
- **TYPE** — helps the caller (and future agents) triage quickly
- **STEP FAILED** — renamed from "assertion" to cover BDD step failures too
- **BDD instruction** — the LLM will reference `When I log in with...` instead of `check_error_message()`

---

## Change 3: Saved Markdown Report

### Current problem

`report_node` prints to terminal only. Nothing is persisted.

### Fix: save to `reports/` with a timestamp filename

```python
import datetime

def report_node(state: GraphState) -> dict:
    lines = ["# AOS Report", "", f"**Run**: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
             "", "## Test Output", "", f"```\n{state['test_output']}\n```"]
    if state.get("review"):
        lines += ["", "## Review Agent Analysis", "", state["review"]]

    report = "\n".join(lines)
    print(report)

    os.makedirs("reports", exist_ok=True)
    filename = f"reports/{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}.md"
    with open(filename, "w") as f:
        f.write(report)

    return {"report": report}
```

Each run produces a timestamped file like `reports/2026-06-21_14-30-05.md`.
The Review Agent's diagnosis is embedded in the file alongside the raw output — one file tells the whole story of that run.

---

## Change 4: Ollama Health Check

### Current problem

If `ollama serve` is not running when `main.py` starts, the error surfaces inside `review_node` mid-graph — after the tests have already run. The failure message is a raw connection error, not a helpful message.

### Fix: check before invoking the graph

```python
# main.py
import httpx

def _check_ollama() -> None:
    try:
        httpx.get("http://localhost:11434/api/tags", timeout=3)
    except httpx.ConnectError:
        raise SystemExit(
            "Ollama is not running. Start it with: ollama serve"
        )

if __name__ == "__main__":
    _check_ollama()
    app.invoke({...})
```

Fails fast with a clear message instead of a stack trace inside a LangChain call.

---

## Change 5: Edge Case Guards

Three scenarios the current system doesn't handle cleanly:

| Scenario | Current behaviour | Phase 3 behaviour |
|----------|------------------|-------------------|
| `test_path` points to a non-existent file | pytest error in `test_output`, `has_failures=True`, LLM tries to review a file-not-found error | Guard in `playwright_node`: check path exists, write a clear error to `test_output`, set `has_failures=False` so review is skipped |
| All tests pass | `review` is empty, report prints only test output — correct, but `report_node` doesn't say why there's no analysis | Add a `"All tests passed — no review needed."` line to the report when `review` is empty |
| `test_output` is empty string | `report_node` prints a mostly blank report | Guard: if `test_output` is empty, write `"No test output captured."` to the report |

---

## Files Changed in Phase 3

```
orchestrator/
  state.py                 ← add test_path field

runners/
  testrunner_playwright.py ← read test_path from state instead of hardcoding

agents/
  agent_review.py          ← expanded SYSTEM_PROMPT

orchestrator/
  graph.py                 ← update report_node (timestamp + file save)

main.py                    ← add Ollama health check, set test_path in initial state
```

No new files. No new folders. All changes are modifications to existing files.

---

## Phase 3 Success Criteria

- [ ] `python main.py` runs both standard and BDD tests (test_path = `"playwright_tests/"`)
- [ ] `python main.py playwright_tests/playwright_test_login_bdd.py` runs only BDD tests
- [ ] A timestamped `.md` file appears in `reports/` after every run
- [ ] Starting without `ollama serve` shows a clean error message, not a stack trace
- [ ] All-pass run produces a report that explicitly says no review was needed
- [ ] Review Agent output references BDD scenario step names when analyzing BDD failures

---

## Learning Checkpoints

| Concept | Where you see it |
|---------|-----------------|
| State as a contract between nodes | `test_path` in `GraphState` — caller sets it, runner reads it |
| Prompt engineering shapes LLM output | SYSTEM_PROMPT diff between Phase 2 and Phase 3 |
| Fail fast vs. fail deep | Ollama health check in `main.py` before `app.invoke()` |
| Idempotent output nodes | `report_node` saves a file; running twice produces two files, not an overwrite |
| Defensive coding at system boundaries | Edge case guards in `playwright_node` and `report_node` |

---

## Risks & Notes

| Risk | Mitigation |
|------|-----------|
| Running `playwright_tests/` collects 4 tests (2 standard + 2 BDD) with duplicate failures | Acceptable — both test styles are intentional; the Review Agent sees more signal |
| Tuned SYSTEM_PROMPT may produce worse output on some runs | `temperature=0` keeps output deterministic; compare Phase 2 vs Phase 3 output side-by-side before committing |
| `httpx` not in the venv | Add to `pyproject.toml` dependencies; it ships with LangChain already so likely already present |
| Timestamped reports accumulate over time | Out of scope for Phase 3; add a `--clean-reports` flag in Phase 4 if needed |
