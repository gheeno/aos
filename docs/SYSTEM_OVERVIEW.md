# System Overview — Birds Eye View

A complete map of how every part of AOS connects: from the moment you type
`python main.py` to the moment a report file lands in `reports/`.

This doc is for learning, not reference. It explains the *why* behind each
connection, not just the *what*.

---

## The 30-Second Summary

```
You type: python main.py
    ↓
main.py checks Ollama is alive, then hands a "clipboard" to LangGraph
    ↓
LangGraph runs three workers in sequence:
    Worker 1 (no AI)  → runs your Playwright tests via pytest
    Worker 2 (AI)     → reads the failures, asks the LLM to diagnose them
    Worker 3 (no AI)  → formats + saves the final report
    ↓
You get: a printed report + a timestamped .md file in reports/
```

---

## Layer 1 — The Entry Point (`main.py`)

```python
def _check_ollama() -> None:
    httpx.get("http://localhost:11434/api/tags", timeout=3)

headed, test_path = _parse_args()

app.invoke({
    "task": "...",
    "headed": headed,
    "test_path": test_path,
    ...
})
```

Three things happen here before any tests run:

1. **Ollama health check** — `httpx.get(localhost:11434)` pings your local
   Ollama server. If it's not running, the program exits immediately with a
   readable message instead of crashing deep inside a LangChain call later.

2. **Arg parsing** — `--headed` becomes `True/False`. Any other arg becomes
   the `test_path`. No framework needed — just `sys.argv`.

3. **Graph invoke** — `app.invoke(initial_state)` hands the starting
   "clipboard" to LangGraph and blocks until the whole graph finishes.

---

## Layer 2 — The Shared Clipboard (`orchestrator/state.py`)

```python
class GraphState(TypedDict):
    task: str           # What we're doing (informational)
    headed: bool        # Show browser window?
    test_path: str      # Which tests to run
    test_output: str    # ← Worker 1 fills this in
    has_failures: bool  # ← Worker 1 fills this in
    review: str         # ← Worker 2 fills this in (if failures)
    report: str         # ← Worker 3 fills this in
```

This dict is the only way workers communicate. No worker calls another
directly. No return values passed between functions. Each worker reads
what it needs, writes what it produces, and LangGraph merges the changes.

Think of it as a shared Google Doc that everyone edits in turn.

---

## Layer 3 — The Graph (`orchestrator/graph.py`)

This is LangGraph — the "manager" that decides who runs and when.

```python
graph = StateGraph(GraphState)

graph.add_node("playwright_node", playwright_node)   # Worker 1
graph.add_node("review_node", review_node)           # Worker 2
graph.add_node("report_node", report_node)           # Worker 3

graph.set_entry_point("playwright_node")             # always start here

graph.add_conditional_edges(
    "playwright_node",   # after Worker 1 finishes…
    _route,              # …ask this function what to do next
    {"review_node": "review_node", "report_node": "report_node"},
)

graph.add_edge("review_node", "report_node")   # Worker 2 always feeds Worker 3
graph.add_edge("report_node", END)

app = graph.compile()   # validate + freeze the blueprint
```

The `_route` function is the only decision point:

```python
def _route(state: GraphState) -> str:
    return "review_node" if state["has_failures"] else "report_node"
```

If Worker 1 found failures → go to Worker 2 (AI analysis).
If everything passed → skip straight to Worker 3 (report only).

**`graph.compile()`** validates the blueprint (checks for missing edges,
orphaned nodes) and returns `app` — the object you call `.invoke()` on.
Nothing runs at compile time; it just prepares the runner.

---

## Layer 4 — Worker 1: The Test Runner (`runners/testrunner_playwright.py`)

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

**No AI here.** This is a shell command. `subprocess.run` is the same as
you typing `pytest playwright_tests/ -v --tb=short` in your terminal.
The only difference: the output is captured as a string instead of printed.

**How it detects failure**: pytest exits with code `0` (all pass) or `1`
(any fail). `result.returncode != 0` is the entire failure-detection logic —
one boolean.

**Where Playwright enters the picture**: `subprocess.run` launches pytest,
pytest discovers test files, pytest-playwright provides the `page` fixture,
and *that* is what opens Chromium and drives the browser. See Layer 5 for
the full fixture chain.

---

## Layer 5 — The Playwright Fixture Chain

This is how a browser ends up in your test. You never create it manually.

### Step 1: pytest-playwright installs the `page` fixture

When you install `pytest-playwright`, it registers a set of fixtures
automatically. You get `browser`, `context`, and `page` for free.

The chain looks like this:

```
browser_type  (chromium / firefox / webkit — set by --browser flag)
    ↓
browser       (a launched Browser instance)
    ↓
context       (a BrowserContext — isolated session, own cookies/storage)
    ↓
page          (a Page — the actual tab you interact with)
```

Each layer is a pytest fixture. pytest-playwright creates and tears them
all down automatically after each test.

### Step 2: `conftest.py` wraps `page` in a page object

```python
# playwright_tests/conftest.py
@pytest.fixture
def login_page(page: Page) -> LoginPage:
    return LoginPage(page)
```

`login_page` is your fixture. It receives the `page` fixture from
pytest-playwright and wraps it in your `LoginPage` class.

### Step 3: Page objects wrap `page` in human-readable actions

```python
# playwright_tests/pages/base_page.py
class BasePage:
    def __init__(self, page: Page) -> None:
        self.page = page

    def fill(self, locator: str, value: str) -> None:
        self.page.locator(locator).fill(value)

    def click(self, locator: str) -> None:
        self.page.locator(locator).click()
```

```python
# playwright_tests/pages/login_page.py
class LoginPage(BasePage):
    USERNAME_INPUT = "#user-name"
    PASSWORD_INPUT = "#password"
    LOGIN_BUTTON   = "#login-button"

    def login(self, username: str, password: str) -> None:
        self.navigate(self.URL)        # BasePage.navigate → page.goto(url)
        self.fill(self.USERNAME_INPUT, username)   # → page.locator(...).fill(...)
        self.fill(self.PASSWORD_INPUT, password)
        self.click(self.LOGIN_BUTTON)              # → page.locator(...).click()
```

Every method call on `LoginPage` eventually calls one method on the
raw `page` object. The page objects are just a readable wrapper — they
don't add logic, they add names.

### Step 4a: Standard tests receive the fixture

```python
# playwright_tests/playwright_test_login.py
def test_valid_login_succeeds(login_page: LoginPage) -> None:
    login_page.login("standard_user", "secret_sauce")
    assert login_page.is_logged_in()
```

pytest sees `login_page` in the function signature, finds the fixture
in `conftest.py`, builds the full chain (`page → LoginPage`), and injects it.

### Step 4b: BDD tests receive the fixture through `@given`

```python
# playwright_tests/playwright_test_login_bdd.py
@given("I am on the SauceDemo login page", target_fixture="login_page")
def on_login_page(page: Page) -> LoginPage:
    return LoginPage(page)

@when(parsers.parse('I log in with username "{username}" and password "{password}"'))
def log_in(login_page: LoginPage, username: str, password: str) -> None:
    login_page.login(username, password)
```

In BDD, `@given` with `target_fixture="login_page"` replaces the conftest
fixture for that scenario. It creates a `LoginPage` from the raw `page`
fixture (still from pytest-playwright) and names it `login_page` so
subsequent steps can receive it as a parameter.

The fixture chain is identical. Only the wiring syntax differs.

---

## Layer 6 — Worker 2: The Review Agent (`agents/agent_review.py`)

```python
SYSTEM_PROMPT = """You are a senior test automation engineer reviewing pytest output.
For each FAILED test, output exactly this structure:
TEST: <full test name>
TYPE: [assertion failure | setup failure | timeout | other]
STEP FAILED: <what broke>
ROOT CAUSE: <why>
FIX: <concrete fix>"""

def review_node(state: GraphState) -> dict:
    llm = ChatOllama(model="llama3.1:8b", temperature=0)
    response = llm.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=state["test_output"]),
    ])
    return {"review": response.content}
```

### How the LLM call works

`ChatOllama` is a LangChain wrapper. When you call `.invoke()`, it:

1. Serialises the message list into a JSON payload
2. Sends an HTTP POST to `http://localhost:11434/api/chat`
3. Ollama receives it, runs inference on `llama3.1:8b`
4. Returns the generated text as JSON
5. LangChain deserialises it into an `AIMessage` object
6. `.content` gives you the plain string

```
agent_review.py
    → ChatOllama.invoke([SystemMessage, HumanMessage])
        → HTTP POST localhost:11434/api/chat
            → Ollama server
                → llama3.1:8b model
            ← { "message": { "content": "TEST: ..." } }
        ← AIMessage(content="TEST: ...")
    ← {"review": "TEST: ..."}
```

**Why one-shot and not a loop**: The LLM has everything it needs in
`state["test_output"]` — the full pytest traceback, the assertion that
failed, the expected vs actual values. There's nothing more to fetch.
A multi-step ReAct loop (like Phase 1's agent) would waste time and tokens
asking for tools that aren't needed.

**`temperature=0`**: Makes the LLM deterministic — same input → same output
every run. Critical for a review tool where you want consistent, repeatable
diagnoses, not creative variation.

**`SystemMessage` vs `HumanMessage`**:
- `SystemMessage` → the job description: who the LLM is, what format to use
- `HumanMessage` → the actual data: the raw pytest output for this run

---

## Layer 7 — Worker 3: The Reporter (`orchestrator/graph.py`)

```python
def report_node(state: GraphState) -> dict:
    lines = ["# AOS Report", f"**Run**: {timestamp}", ...]
    if state.get("review"):
        lines += ["## Review Agent Analysis", state["review"]]
    elif state["test_output"].startswith("Error:"):
        lines += ["...", "Skipped — no tests ran (see error above)."]
    else:
        lines += ["...", "All tests passed — no review needed."]

    report = "\n".join(lines)
    print(report)

    with open(f"reports/{filename_ts}.md", "w") as f:
        f.write(report)

    return {"report": report}
```

**No AI.** String formatting and a file write. Three outcomes:
- Has `review` → show AI analysis
- Has an `Error:` prefix in test_output → path error, skip analysis
- Neither → all tests passed, no analysis needed

---

## Complete Flow — Mermaid Diagram

```mermaid
flowchart TD
    A([python main.py]) --> B{_check_ollama\nlocalhost:11434}
    B -- unreachable --> ERR([SystemExit:\nStart ollama serve])
    B -- ok --> C[parse args\n--headed / test_path]
    C --> D([app.invoke\ninitial GraphState])

    D --> E

    subgraph LangGraph ["LangGraph — orchestrator/graph.py"]
        E["playwright_node\n runners/testrunner_playwright.py\n ――――――――――――――――\n subprocess: pytest {test_path}\n Writes: test_output, has_failures"]
        E --> F{_route\nhas_failures?}
        F -- Yes --> G["review_node\n agents/agent_review.py\n ――――――――――――――――\n ChatOllama.invoke\n → HTTP POST :11434\n → llama3.1:8b\n Writes: review"]
        F -- No --> H
        G --> H["report_node\n orchestrator/graph.py\n ――――――――――――――――\n formats report\n prints to terminal\n saves reports/timestamp.md\n Writes: report"]
        H --> I([END])
    end

    subgraph PW ["Playwright Fixture Chain (inside pytest)"]
        P1[browser_type: chromium] --> P2[browser]
        P2 --> P3[context]
        P3 --> P4[page: Page]
        P4 --> P5["conftest: login_page\n= LoginPage page"]
        P5 --> P6["LoginPage / BasePage\nwraps raw page calls"]
    end

    E -. "launches pytest\nwhich activates" .-> PW

    style A fill:#4a9eff,color:#fff
    style D fill:#4a9eff,color:#fff
    style ERR fill:#e76f51,color:#fff
    style E fill:#2d6a4f,color:#fff
    style G fill:#e76f51,color:#fff
    style H fill:#2d6a4f,color:#fff
    style I fill:#4a9eff,color:#fff
    style F fill:#e9c46a,color:#000
```

---

## Who Uses AI and Who Doesn't

| Layer | File | Uses AI? | Why |
|-------|------|----------|-----|
| Entry point | `main.py` | No | Arg parsing + health check |
| Test runner | `runners/testrunner_playwright.py` | No | Shell command — no reasoning needed |
| Playwright fixtures | `pytest-playwright` + page objects | No | Browser automation is deterministic |
| Review agent | `agents/agent_review.py` | **Yes** | Reading failures and diagnosing them requires reasoning |
| Reporter | `orchestrator/graph.py` (`report_node`) | No | String formatting + file write |

**The rule**: only call the LLM when the task genuinely requires reasoning
over unstructured text. Everything else is regular Python.

---

## Where Each Technology Lives

| Technology | Role | Files |
|-----------|------|-------|
| **Python / subprocess** | Runs pytest as a child process | `runners/testrunner_playwright.py` |
| **Playwright** | Controls the browser | `playwright_tests/pages/*.py` |
| **pytest** | Test runner + fixture injection | `playwright_tests/playwright_test_login.py` |
| **pytest-playwright** | Provides `browser`, `context`, `page` fixtures | Installed package — no code needed |
| **pytest-bdd** | Gherkin scenario → pytest test | `playwright_tests/playwright_test_login_bdd.py` + `features/login.feature` |
| **LangChain** | Wraps the LLM call in Python | `agents/agent_review.py` (`ChatOllama`, `SystemMessage`, `HumanMessage`) |
| **Ollama** | Runs `llama3.1:8b` locally | External process — `ollama serve` |
| **LangGraph** | Wires nodes + manages shared state | `orchestrator/graph.py`, `orchestrator/state.py` |
