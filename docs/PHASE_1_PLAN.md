# Phase 1 Plan — Environment Setup & Architecture Validation

**Status**: DRAFT — Awaiting Review  
**Goal of this phase**: Get your machine ready and prove the foundation works end-to-end with a "hello world" version of the system before any real test automation logic.

---

## What We're Building in Phase 1

By the end of Phase 1 you will have:

1. Ollama installed and running a local LLM (llama3.1:8b)
2. Python environment with all dependencies installed
3. A single agent (no orchestration yet) that can receive a question and respond using the local LLM
4. Playwright installed with one sample test that you can run manually
5. A verified "smoke test" of the whole stack before we connect it all

**What we are NOT building in Phase 1**: Multi-agent orchestration. That's Phase 2. We crawl before we walk.

---

## Why This Order?

You've built test frameworks. You know the rule: validate your framework before you write real tests on top of it. Phase 1 is framework validation. If Ollama can't talk to LangChain, or LangChain can't format tool responses correctly, we want to catch that now — not after we've written 500 lines of orchestration code.

---

## Prerequisites Checklist

Before starting, confirm:

- [ ] Python 3.11+ installed (`python3 --version`)
- [ ] Homebrew installed (Mac — needed for Ollama and uv)
- [ ] ~5GB free disk space (for the LLM model)
- [ ] ~6GB RAM free at runtime (the 8B model needs it)

---

## Phase 1 Steps

### Step 1: Install Ollama

Ollama is the local LLM runtime. Install it once; it runs as a background service.

```bash
brew install ollama
ollama serve   # starts the service (runs on http://localhost:11434)
```

Then pull the model (do this in a separate terminal while `ollama serve` is running):

```bash
ollama pull llama3.1:8b
```

**Verification**: 
```bash
ollama run llama3.1:8b "Say hello in one sentence"
# Expected: a one-sentence greeting in the terminal
```

---

### Step 2: Install uv and Set Up Python Environment

We use `uv` instead of `pip` — it's dramatically faster (seconds vs minutes) and is a direct drop-in replacement.

```bash
# Install uv (one time only)
brew install uv

# Create the project and virtual environment
cd /Users/gheeno/Projects/agent/aos
uv venv                          # creates .venv/
source .venv/bin/activate

# Install all dependencies
uv pip install langchain langchain-ollama langgraph playwright pytest pytest-playwright

# Install Chromium browser for Playwright (one time only)
playwright install chromium
```

**What each package does** (see INSTRUCTION_MANUAL.md §3.1–3.6 for full detail):

| Package | Role |
|---------|------|
| `langchain` | Core agent framework — the building blocks |
| `langchain-ollama` | Adapter: connects LangChain → your local Ollama server |
| `langgraph` | Multi-agent orchestration — wires agents together as a graph |
| `playwright` | Browser automation library (the Selenium equivalent) |
| `pytest-playwright` | Pytest plugin: adds `page` and `browser` fixtures |

After installing, create a `pyproject.toml` to lock your dependency versions. We'll generate this together so you always know exactly what version of each library you're running.

---

### Step 3: Write Sample Playwright Tests (Page Object Model)

Target: `https://www.saucedemo.com` — a demo e-commerce site built specifically for test automation practice. Same concept as Parabank or TestBench from the Selenium world.

We'll write tests using **POM with a common `BasePage` class** — see INSTRUCTION_MANUAL.md §3.7 for the full pattern breakdown.

**Files we create:**

```
sample_tests/
├── pages/
│   ├── base_page.py        ← ALL shared browser interactions live here (click, fill, navigate, screenshot)
│   ├── login_page.py       ← Locators + actions specific to the login page
│   └── inventory_page.py   ← Locators + actions specific to the inventory page
├── conftest.py             ← Provides `login_page` and `inventory_page` fixtures to all tests
└── test_login.py           ← 2 test cases: 1 valid login (pass), 1 invalid login (intentional fail)
```

**The intentional failure is deliberate.** The failing test gives the Review Agent real, meaningful output to analyze. A system where every test passes on first run teaches you nothing about what the Review Agent does.

**What `BasePage.take_screenshot()` is for**: When a test fails, we capture a screenshot before the browser closes. The Playwright Agent will include the screenshot path in its failure report, giving the Review Agent the full picture of what the UI looked like at failure time.

---

### Step 4: Verify Playwright Works Standalone

Before connecting anything to agents, run the tests manually:

```bash
pytest sample_tests/test_login.py -v --tb=short
```

Expected output:
```
PASSED  test_login.py::test_valid_login
FAILED  test_login.py::test_invalid_login
    AssertionError: ...
```

If both pass or both fail unexpectedly, the test itself needs fixing before we wire up agents. The `--tb=short` flag is important — this is the exact format the Playwright Agent will send to the Review Agent, so we want to read it ourselves first.

---

### Step 5: Build a Minimal "Smoke Test" Agent

This is a bare-bones agent — no tools, no orchestration. Just: "can LangChain talk to Ollama?" 

We'll write a file `smoke_test_agent.py` that:
1. Connects to your local Ollama
2. Sends the message "You are a test automation expert. What are 3 common causes of flaky Selenium tests?"
3. Prints the response

This validates the LLM connection before we build anything complex on top of it.

---

### Step 6: Add One Tool to the Agent

Once the smoke test works, we add one tool: `run_playwright_test()`. 

This is the core skill of the Playwright Agent. The agent will:
1. Receive: "Run the login test"
2. Decide to call: `run_playwright_test("sample_tests/test_login.py")`
3. Read the output
4. Respond with: "The test ran. 1 passed, 1 failed. The failure was: [details]"

No analysis yet. No second agent. Just one agent + one tool.

---

## Phase 1 Success Criteria

Phase 1 is complete when all of these are true:

- [ ] `ollama run llama3.1:8b "hello"` returns a response
- [ ] `pytest sample_tests/test_login.py -v` shows 1 pass + 1 fail
- [ ] `python smoke_test_agent.py` connects to Ollama and returns a coherent answer
- [ ] `python playwright_agent_v1.py` runs the Playwright test and summarizes the results using the LLM

---

## What Phase 2 Will Cover (Preview)

Once Phase 1 is signed off, Phase 2 introduces:
- The Review Agent (Agent 2) in isolation
- LangGraph State — the shared memory between agents
- Wiring both agents together with a conditional router
- The full orchestration loop running end-to-end

---

## Risks & Notes

| Risk | Mitigation |
|------|-----------|
| `llama3.1:8b` is slow on M2 for long prompts | We'll keep prompts short and focused in Phase 1 |
| Playwright tests targeting a live site may be flaky | We'll add `--headed=false` and explicit waits |
| Model gives poor test analysis | We'll tune the system prompt in Phase 2 when analysis matters |
| Ollama service not running when agent starts | We'll add a startup check in `main.py` |

---

## Files to Be Created in Phase 1

```
aos/
├── sample_tests/
│   ├── pages/
│   │   ├── base_page.py           ← Common Page Actions (click, fill, navigate, screenshot)
│   │   ├── login_page.py          ← LoginPage extends BasePage
│   │   └── inventory_page.py      ← InventoryPage extends BasePage
│   ├── conftest.py                ← pytest fixtures for page objects
│   └── test_login.py             ← 2 test cases against saucedemo.com
├── smoke_test_agent.py            ← Validates Ollama + LangChain connection (no tools)
├── playwright_agent_v1.py         ← Agent 1 + run_playwright_test tool (no orchestration yet)
├── reports/
│   └── screenshots/               ← Auto-created on test failure
├── pyproject.toml                 ← uv project + pinned dependencies
└── .venv/                         ← Python virtual environment (git-ignored)
```

---

## Confirmed Decisions

| Decision | Choice | Reason |
|----------|--------|--------|
| Package manager | `uv` | Faster than pip, drop-in compatible |
| Test target | saucedemo.com | Purpose-built for automation practice |
| Test structure | POM + BasePage | Matches existing skills, cleaner agent output |
| LLM | `llama3.1:8b` via Ollama | Free, fits M2 32GB, fast enough for reasoning |
