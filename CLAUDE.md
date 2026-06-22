# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Agent Orchestration System (AOS) — a learning project that builds two AI agents orchestrated via LangGraph:
- **Playwright Agent**: Runs Playwright/pytest tests and captures results
- **Review Agent**: Analyzes test failures and suggests root causes/fixes

Built for a test developer learning AI agents anchored to their automation expertise.

## Stack

- **Python 3.11+** with virtualenv at `.venv/`
- **Ollama** — local LLM runtime (must be running: `ollama serve`)
- **LangChain + LangGraph** — agent framework and orchestration
- **Playwright + pytest-playwright** — test execution
- **Model**: `llama3.1:8b` (local, free)

## Commands

```bash
# One-time setup
brew install uv ollama
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"      # or: uv pip install langchain langchain-ollama langgraph playwright pytest pytest-playwright
playwright install chromium
ollama pull llama3.1:8b

# Start Ollama — must be running before any agent code
ollama serve

# Run sample tests standalone (no agents)
pytest sample_tests/test_login.py -v --tb=short

# Phase 1: validate LLM connection (no tools)
python smoke_test_agent.py

# Phase 1: single agent + playwright tool (explicit ReAct loop)
python playwright_agent_v1.py

# Phase 2+ (not yet built): full orchestrated system
python main.py
```

## Architecture

```
main.py → orchestrator/graph.py (LangGraph StateGraph)
            ├── agents/playwright_agent.py  (Node 1)
            ├── agents/review_agent.py      (Node 2, conditional)
            └── report node (plain function)
```

State flows through the graph as a typed dict. Nodes read and write to shared State. The conditional edge after the Playwright Agent routes to Review Agent only when failures exist.

## Key Docs

- `docs/INSTRUCTION_MANUAL.md` — explains every library and concept used
- `docs/PHASE_*_PLAN.md` — development phase plans (review before implementing each phase)

## Development Phases

1. **Phase 1**: Environment setup, single agent smoke test, Playwright tool integration
2. **Phase 2**: Review Agent + LangGraph orchestration wiring
3. **Phase 3**: Prompt tuning, reporting, edge cases
