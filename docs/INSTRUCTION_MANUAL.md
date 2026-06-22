# Instruction Manual — Agent Orchestration System (AOS)

This document explains every library, concept, and architectural decision used in this project.
Written for a test developer who understands Python, test frameworks, and automation — but is new to AI agents.

---

## 1. The Mental Model: What Is an Agent?

If you've written a test framework, you've written something like this:

```
TestRunner → picks up test → executes test → checks result → reports
```

An **AI Agent** follows the same loop, but the "executor" is a language model:

```
Agent → receives a task → decides what tool to use → calls the tool → checks result → decides next step
```

The key difference: a regular test runner follows hardcoded logic. An agent **reasons** about what to do next. It can handle unexpected outputs, retry with a different approach, or decide a task is done — without you explicitly coding every branch.

### The Agent Loop (ReAct Pattern)

Most agents follow the **ReAct** pattern (Reason + Act):

```
1. THINK  →  "I need to run the login test"
2. ACT    →  calls Playwright tool to run the test
3. OBSERVE →  reads the output (passed / failed / error message)
4. THINK  →  "It failed with a timeout — I should retry with a longer wait"
5. ACT    →  calls Playwright tool again with different params
6. OBSERVE →  "Still failing — I'll report this as a genuine failure"
7. THINK  →  "Task complete, I have a result to return"
```

You'll recognize this — it's basically what you do manually when debugging a flaky test.

---

## 2. What Is Orchestration?

**Single agent**: One agent with tools. It does one job.

**Orchestration**: Multiple agents where the output of one becomes the input of another, and a coordinator (the orchestrator) manages the flow.

Think of it like a CI/CD pipeline:

```
[Pipeline Trigger] → [Build Stage] → [Test Stage] → [Report Stage]
```

Our system:

```
[Orchestrator] → [Playwright Agent runs tests] → [Review Agent analyzes failures] → [Report]
```

The orchestrator decides: "should I send these results to the review agent? Are we done? Do I need to re-run?"

---

## 3. Technology Stack — What Each Piece Does and Why

### 3.1 Ollama — The Free LLM Runtime

**What it is**: A tool that lets you run open-source language models locally on your machine. No API key. No cost. No data leaving your computer.

**Why we use it**: You said free. Ollama is completely free and runs well on M2 Mac with 32GB RAM.

---

#### Ollama Walkthrough — What's Actually Happening Under the Hood

**Step 1 — Ollama is a local HTTP server**

When you run `ollama serve`, Ollama starts a web server on your machine at `http://localhost:11434`. It's always listening, waiting for requests. Nothing happens until something sends it a prompt.

```
Your Terminal                     Your Mac (background)
──────────────                    ─────────────────────
ollama serve     →    starts →    HTTP server at :11434
                                  (like running a local Flask app)
```

**Step 2 — Models are downloaded weight files**

When you run `ollama pull llama3.1:8b`, Ollama downloads the model — a large file (about 4.7GB) containing billions of numerical weights. These weights are stored at `~/.ollama/models/` on your Mac.

The model file format is called **GGUF** — it's a compressed, quantized version of the original model designed to run efficiently on CPU+RAM (and your M2 GPU cores via Metal).

```
~/.ollama/models/
└── blobs/
    └── sha256-[hash]    ← the 4.7GB model file (llama3.1:8b)
```

**What "8b" means**: 8 billion parameters (numerical weights). More parameters = more reasoning ability but more RAM needed. For your 32GB M2:

| Model | Size | RAM Needed | Speed on M2 | Good For |
|-------|------|-----------|-------------|---------|
| `llama3.1:8b` | ~4.7GB | ~6GB | Fast | Our system (start here) |
| `qwen2.5:14b` | ~9GB | ~12GB | Moderate | Better reasoning |
| `llama3.1:70b` | ~40GB | ~48GB | Slow | Needs 4090 |

**Step 3 — Inference: how a response is generated**

When LangChain sends a prompt to Ollama, this is what happens inside:

```
LangChain sends HTTP POST to http://localhost:11434/api/chat
    │
    ▼
Ollama loads the model weights into RAM (first call is slow — ~3-5s)
    │
    ▼
Model processes your prompt token by token
(a "token" ≈ 0.75 words — "playwright" = 1 token, "test automation" = 2 tokens)
    │
    ▼
Model predicts the next token, then the next, then the next...
(this is called "autoregressive generation" — each word depends on all previous)
    │
    ▼
Ollama streams tokens back to LangChain as they're generated
    │
    ▼
LangChain assembles the full response and returns it to the agent
```

This is why the first response is slow (loading model into RAM) but subsequent responses in the same session are faster (model stays loaded).

**Step 4 — The API Ollama exposes**

LangChain talks to Ollama through a simple REST API. You don't call this directly, but it's useful to know it exists so you can debug when things go wrong:

```bash
# You can call Ollama directly with curl to verify it's working
curl http://localhost:11434/api/chat -d '{
  "model": "llama3.1:8b",
  "messages": [{"role": "user", "content": "What is 2+2?"}],
  "stream": false
}'
# Returns JSON with the model's response
```

**Step 5 — Key Ollama commands you'll use**

```bash
ollama serve                    # start the server (run in background terminal)
ollama pull llama3.1:8b         # download a model
ollama list                     # see what models you have downloaded
ollama run llama3.1:8b "hello"  # quick test — chat directly in terminal
ollama ps                       # see what's currently loaded in RAM
ollama rm llama3.1:8b           # remove a model to free disk space
```

**How LangChain connects to it**: The `langchain-ollama` package is just a thin wrapper that formats your prompt into the JSON that Ollama's API expects, calls `http://localhost:11434/api/chat`, and parses the response back into LangChain's message format. That's it. No magic.

```
LangChain Agent
    │ uses
    ▼
langchain-ollama (ChatOllama)
    │ HTTP POST
    ▼
http://localhost:11434/api/chat
    │ JSON response
    ▼
model output back to agent
```

**Future upgrade**: When you get the 4090, you swap `ollama pull llama3.1:8b` for `ollama pull llama3.1:70b` or `qwen2.5:72b`. No code changes — just a different model name in your config.

---

### 3.2 LangChain — The Agent Foundation Layer

**What it is**: A Python library that provides the building blocks for creating AI agents. Think of it as the equivalent of `pytest` — it's the framework you build on top of.

**Why we use it**: LangChain handles all the plumbing:
- Formatting messages to send to the LLM
- Parsing the LLM's response into structured actions
- Managing the agent's "memory" of what happened so far
- Connecting tools (like Playwright) to the agent

**Key modules we use:**

| Module | What it does | Analogy |
|--------|-------------|---------|
| `langchain_core.tools` | Decorator that turns a Python function into an agent-callable tool | Like `@pytest.fixture` but for agent tools |
| `langchain_ollama` | Connects LangChain to your local Ollama instance | Like a JDBC driver — connects the framework to the backend |
| `langchain_core.messages` | Standard message types (HumanMessage, AIMessage, ToolMessage) | Like HTTP request/response types |
| `langchain_core.prompts` | Templates for the instructions you give the agent | Like a test data template |

**What LangChain does NOT do**: It doesn't manage multiple agents talking to each other. That's LangGraph's job.

---

### 3.3 LangGraph — The Orchestration Layer

**What it is**: A library built on top of LangChain specifically for orchestrating multiple agents or multi-step workflows. It models the flow as a **graph** — nodes are agents/steps, edges are the connections between them.

**Why LangGraph over alternatives (CrewAI, AutoGen)**:
- **CrewAI** is simpler but hides how orchestration works — not great for learning
- **AutoGen** (Microsoft) is powerful but complex and harder to debug
- **LangGraph** makes the flow *explicit and visible* — you define exactly what connects to what, which maps directly to your test framework mindset

**The Graph Mental Model**:

```
You're used to this in test frameworks:

@BeforeSuite → @BeforeTest → @Test → @AfterTest → @AfterSuite

LangGraph is the same idea but for agents:

START → playwright_agent → review_agent → report_node → END
```

**Key concepts:**

| Concept | What it is | Analogy |
|---------|-----------|---------|
| `StateGraph` | The container that holds your entire agent workflow | Like a TestNG XML suite file — defines what runs and in what order |
| `State` | A shared dictionary passed between all nodes | Like a test context object shared between `@Before` and `@Test` methods |
| `Node` | A function (or agent) that reads state and writes back to it | Like a test method — receives context, does work, updates context |
| `Edge` | A connection between nodes — either fixed or conditional | Like a `dependsOnMethods` or an `if/else` routing decision |
| `Conditional Edge` | A router function that decides which node runs next based on state | Like a `@DataProvider` that picks the next test based on results |

**Diagram of our system:**

```
                    ┌─────────────────────────────────────────┐
                    │              ORCHESTRATOR                │
                    │           (LangGraph StateGraph)         │
                    └─────────────────────────────────────────┘
                                       │
                              [START]  │
                                       ▼
                    ┌─────────────────────────────────────────┐
                    │          PLAYWRIGHT AGENT                │
                    │  - Receives: test file path(s)          │
                    │  - Tools: run_playwright_test()         │
                    │  - Returns: test results (pass/fail)    │
                    └─────────────────────────────────────────┘
                                       │
                            [results written to State]
                                       │
                         ┌─────────────────────────┐
                         │   Any failures?          │
                         │   (Conditional Edge)     │
                         └─────────────────────────┘
                            │               │
                          YES               NO
                            │               │
                            ▼               ▼
          ┌─────────────────────┐    ┌──────────────┐
          │   REVIEW AGENT      │    │  DONE / PASS  │
          │ - Reads failures    │    │  (END node)   │
          │ - Analyzes causes   │    └──────────────┘
          │ - Suggests fixes    │
          │ - Returns report    │
          └─────────────────────┘
                    │
                    ▼
          ┌──────────────────┐
          │   REPORT NODE    │
          │ Writes output    │
          │ to file/console  │
          └──────────────────┘
                    │
                   [END]
```

---

### 3.4 Playwright — The Test Execution Tool

**What it is**: Microsoft's browser automation library. The equivalent of Selenium, but more modern. It's what the Playwright Agent will use to actually run tests.

**Why Playwright (not Selenium)**: You mentioned Selenium — Playwright does the same thing but:
- Auto-waits for elements (less flakiness)
- Better async support
- Faster
- Built-in test runner (`pytest-playwright`)

**How the agent uses it**: The Playwright Agent doesn't just "call Playwright" — it has Playwright wrapped as a **tool**. The agent decides *when* to call it, with *what arguments*, and *what to do with the result*.

```python
# This is what a "tool" looks like — a normal Python function with a decorator
@tool
def run_playwright_test(test_file: str) -> str:
    """Runs a playwright test and returns the output."""
    result = subprocess.run(["pytest", test_file, "--tb=short"], capture_output=True)
    return result.stdout + result.stderr
```

The agent can call this tool, read the output, and decide what to do next — all through LLM reasoning.

---

### 3.5 uv — The Package Manager

**What it is**: A modern Python package manager written in Rust. It's a drop-in replacement for `pip` + `venv` but 10-100x faster.

**Why we use it over pip**: Install times for this project's dependencies go from ~45 seconds (pip) to ~3 seconds (uv). That matters when you're iterating on your environment.

**Key commands vs pip equivalents:**

| pip + venv | uv equivalent | What it does |
|-----------|--------------|-------------|
| `python3 -m venv .venv` | `uv venv` | Create virtual environment |
| `source .venv/bin/activate` | same (uv still uses standard venvs) | Activate venv |
| `pip install langchain` | `uv pip install langchain` | Install a package |
| `pip install -r requirements.txt` | `uv pip install -r requirements.txt` | Install from file |
| `pip freeze > requirements.txt` | `uv pip freeze > requirements.txt` | Lock dependencies |

**Install uv** (one-time):
```bash
brew install uv
```

Everything else in your workflow is identical — your `.venv` is a standard Python virtual environment that any tool can use.

---

### 3.6 pytest + pytest-playwright — The Test Runner

**What it is**: You already know `pytest`. `pytest-playwright` is a plugin that adds Playwright fixtures to pytest, making browser-based tests easier to write.

**Role in this system**: Our sample tests will be written in `pytest-playwright`. The Playwright Agent runs these tests and captures their output.

---

### 3.7 Page Object Model — The Test Structure Pattern

You've likely used POM in your Selenium work. We're applying the same pattern here — the difference is the test runner and browser driver under the hood.

**Why POM for this project**: The Playwright Agent needs clean, readable failure messages to send to the Review Agent. A well-structured POM generates meaningful pytest output (the method name tells you exactly what operation failed), which gives the Review Agent higher quality input to analyze.

**Our POM structure:**

```
playwright_tests/
├── pages/
│   ├── base_page.py              ← Common Page Actions class
│   ├── login_page.py             ← LoginPage
│   └── inventory_page.py         ← InventoryPage
├── features/
│   └── login.feature             ← Gherkin BDD scenarios
├── conftest.py                   ← pytest fixtures (browser setup, page object instantiation)
├── playwright_test_login.py      ← Standard pytest test cases
└── playwright_test_login_bdd.py  ← BDD step definitions + scenarios()
```

**`BasePage` — the Common Page Actions class**

This is the foundation. All page objects inherit from it. It wraps raw Playwright calls into named, reusable actions. Same concept as a `BaseSeleniumHelper` or `WebDriverUtils` class you may have built:

```python
class BasePage:
    def __init__(self, page):
        self.page = page           # this is the Playwright page object

    def navigate(self, url):
        self.page.goto(url)

    def click(self, locator):
        self.page.locator(locator).click()

    def fill(self, locator, value):
        self.page.locator(locator).fill(value)

    def get_text(self, locator) -> str:
        return self.page.locator(locator).inner_text()

    def is_visible(self, locator) -> bool:
        return self.page.locator(locator).is_visible()

    def wait_for_element(self, locator):
        self.page.locator(locator).wait_for()

    def take_screenshot(self, name: str):
        self.page.screenshot(path=f"reports/screenshots/{name}.png")
```

`take_screenshot()` is especially useful here — when a test fails, the agent can attach the screenshot path to the failure report, giving the Review Agent visual context.

**`LoginPage` — extends BasePage:**

```python
class LoginPage(BasePage):
    URL = "https://www.saucedemo.com"

    USERNAME_INPUT = "#user-name"
    PASSWORD_INPUT = "#password"
    LOGIN_BUTTON   = "#login-button"
    ERROR_MESSAGE  = "[data-test='error']"

    def login(self, username: str, password: str):
        self.navigate(self.URL)
        self.fill(self.USERNAME_INPUT, username)
        self.fill(self.PASSWORD_INPUT, password)
        self.click(self.LOGIN_BUTTON)

    def get_error_message(self) -> str:
        return self.get_text(self.ERROR_MESSAGE)
```

**`conftest.py` — the pytest fixture wiring:**

```python
import pytest
from playwright.sync_api import Page
from pages.login_page import LoginPage

@pytest.fixture
def login_page(page: Page) -> LoginPage:
    return LoginPage(page)
```

**Test case using the POM:**

```python
def test_valid_login(login_page: LoginPage):
    login_page.login("standard_user", "secret_sauce")
    assert login_page.is_visible(".inventory_list")

def test_invalid_login(login_page: LoginPage):
    login_page.login("wrong_user", "wrong_password")
    assert "Epic sadface" in login_page.get_error_message()
```

The test reads like English. When it fails, pytest prints the exact method name and assertion — which is exactly the text the Playwright Agent will feed to the Review Agent.

---

## 4. How It All Connects — The Data Flow

```
YOU
 │
 │  "Run the checkout flow tests and analyze any failures"
 ▼
ORCHESTRATOR (LangGraph)
 │
 │  Starts the graph, initializes State with your instruction
 ▼
PLAYWRIGHT AGENT (LangChain Agent + Ollama)
 │  ← thinks via llama3.1:8b running in Ollama
 │  ← has tool: run_playwright_test()
 │  → runs pytest, captures stdout/stderr
 │  → writes results to State
 ▼
CONDITIONAL ROUTER
 │  Reads State: any failures?
 │  YES → sends to Review Agent
 │  NO  → sends to END
 ▼
REVIEW AGENT (LangChain Agent + Ollama)
 │  ← thinks via llama3.1:8b running in Ollama
 │  ← reads the failure output from State
 │  → analyzes: flaky test? selector broken? logic bug?
 │  → writes analysis + suggested fixes to State
 ▼
REPORT NODE (plain Python function)
 │  Reads final State
 │  Prints / writes the full report
 ▼
END
```

---

## 5. File Structure (Target End State)

```
aos/
├── docs/
│   ├── INSTRUCTION_MANUAL.md      ← this file
│   ├── PHASE_1_PLAN.md
│   ├── PHASE_2_PLAN.md
│   └── PHASE_3_PLAN.md
│
├── agents/
│   ├── agent_review.py            ← Review Agent: LLM diagnoses failures
│   ├── agent_playwright_v1.py     ← Phase 1 reference: single agent + tool loop
│   └── agent_smoke_test.py        ← LLM smoke test (no tools)
│
├── runners/
│   └── testrunner_playwright.py   ← Runs pytest via subprocess (no LLM)
│
├── orchestrator/
│   ├── state.py                   ← GraphState TypedDict
│   └── graph.py                   ← LangGraph wiring + conditional router
│
├── playwright_tests/              ← Playwright tests (Page Object Model + BDD)
│   ├── pages/
│   │   ├── base_page.py           ← Common Page Actions class (all shared actions live here)
│   │   ├── login_page.py          ← saucedemo.com login page object
│   │   └── inventory_page.py      ← saucedemo.com inventory page object
│   ├── features/
│   │   └── login.feature          ← Gherkin BDD scenarios
│   ├── conftest.py                ← pytest fixtures: browser setup, page object injection
│   ├── playwright_test_login.py   ← Standard pytest test cases
│   └── playwright_test_login_bdd.py ← BDD step definitions + scenarios()
│
├── reports/
│   └── screenshots/               ← Captured on test failure for agent context
│
├── smoke_test_agent.py            ← Phase 1: bare LangChain + Ollama connection test
├── main.py                        ← Entry point — you run this
├── pyproject.toml                 ← uv project config + dependencies
└── CLAUDE.md
```

---

## 6. Key Terms Glossary

| Term | Plain English |
|------|--------------|
| Agent | A loop that uses an LLM to decide which tool to call next |
| Tool | A Python function the agent is allowed to call |
| State | Shared memory between nodes in the LangGraph graph |
| Node | A step in the graph (can be an agent or plain function) |
| Edge | A connection between nodes |
| Conditional Edge | A router — picks next node based on current state |
| Orchestrator | The LangGraph graph itself — manages agent sequence |
| LLM | Large Language Model — the AI reasoning engine (llama3.1:8b via Ollama) |
| Ollama | Local runtime for LLMs — free, runs on your Mac |
| ReAct | Reason + Act — the pattern agents use to think before calling tools |
