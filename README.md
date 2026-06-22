# Agent Orchestration System (AOS)

A two-agent AI system that runs Playwright tests and automatically reviews failures.
Built as a learning project using LangGraph + Ollama (local LLM, free to run).

---

## Requirements

| Tool | Version | Install |
|------|---------|---------|
| Python | **3.11.4** | `pyenv install 3.11.4` |
| uv | latest | `brew install uv` |
| Ollama | latest | `brew install ollama` |

> Python 3.11.4 is required. The venv is pinned to it via pyenv.
> Do not use the system Python — it will pick up the wrong package versions.

---

## One-Time Setup

### 1. Create the virtual environment

```bash
cd /path/to/aos
uv venv --python 3.11.4
source .venv/bin/activate
```

### 2. Install Python dependencies

```bash
uv pip install -e ".[dev]"
```

If `[dev]` extras are not defined, install directly from pyproject.toml:

```bash
uv pip install langchain langchain-ollama langgraph playwright \
               pytest pytest-playwright pytest-bdd
```

### 3. Install Playwright browsers

```bash
playwright install chromium
```

> Must be run with the venv active so Playwright installs the browser version
> that matches the venv's playwright package. Running it outside the venv
> will download the wrong Chromium version and cause `TargetClosedError`.

### 4. Pull the LLM model

```bash
ollama pull llama3.1:8b
```

This is a ~5GB download. Only needed once.

---

## Every Session — Start Here

```bash
# Terminal 1: keep this running the whole time
ollama serve

# Terminal 2: activate the venv before running anything
source .venv/bin/activate
```

> If you forget `source .venv/bin/activate` and run pytest directly,
> it will use the global pyenv Python (wrong package versions) and Chromium
> will crash with `TargetClosedError`. Always activate first.

---

## Running Things

### Full orchestrated system (Phase 2)

```bash
python main.py              # headless — no browser window
python main.py --headed     # shows the Chromium window as tests run
```

Runs the Playwright tests → if failures found, routes to the Review Agent for AI analysis → prints a unified report.

---

### Playwright tests only (no agents)

```bash
# Run all tests (BDD + standard)
pytest -v --tb=short

# Run standard tests only
pytest playwright_tests/playwright_test_login.py -v --tb=short

# Run BDD tests only
pytest playwright_tests/playwright_test_login_bdd.py -v --tb=short

# With visible browser
pytest playwright_tests/playwright_test_login_bdd.py -v --headed
```

Expected: **2 passed, 2 failed** (the failures are intentional — they give the Review Agent something real to analyze).

---

### Phase 1 reference agent (single agent, manual ReAct loop)

```bash
python agents/agent_playwright_v1.py
```

The Phase 1 agent — runs tests via an LLM-driven tool loop. Kept as a learning reference. Requires Ollama running.

---

### LLM smoke test (no browser, no tools)

```bash
python agents/agent_smoke_test.py
```

Validates that LangChain can talk to Ollama. Run this first if you suspect Ollama is not responding.

---

## Project Structure

```
aos/
├── agents/
│   ├── agent_review.py           # LLM agent: diagnoses test failures
│   ├── agent_smoke_test.py       # LLM smoke test (no tools)
│   └── agent_playwright_v1.py    # Phase 1 reference: single agent + tool loop
│
├── runners/
│   └── testrunner_playwright.py  # Runs pytest via subprocess (no LLM)
│
├── orchestrator/
│   ├── state.py                  # GraphState — shared memory between agents
│   └── graph.py                  # LangGraph wiring + conditional router
│
├── playwright_tests/
│   ├── features/
│   │   └── login.feature         # Gherkin BDD scenarios
│   ├── pages/
│   │   ├── base_page.py
│   │   ├── login_page.py
│   │   └── inventory_page.py
│   ├── conftest.py
│   ├── playwright_test_login.py      # Standard pytest tests
│   └── playwright_test_login_bdd.py  # BDD tests (pytest-bdd + Gherkin)
│
├── docs/                         # Guides and phase plans
├── reports/screenshots/          # Auto-saved on test failure
├── main.py                       # Entry point
└── pyproject.toml
```

---

## Troubleshooting

**`TargetClosedError` when running Playwright**
→ Venv not activated, or Chromium was installed outside the venv.
```bash
source .venv/bin/activate
playwright install chromium
```

**`Connection refused` or Ollama errors**
→ Ollama is not running.
```bash
ollama serve   # run in a separate terminal, keep it open
```

**Wrong pytest/playwright version in test session header**
→ Running pytest from the global Python instead of the venv.
```bash
which pytest          # should show .venv/bin/pytest
source .venv/bin/activate
```

**`ModuleNotFoundError` for pages, agents, etc.**
→ Running from the wrong directory. Always run from the project root (`aos/`).
```bash
cd /path/to/aos
python main.py
```
