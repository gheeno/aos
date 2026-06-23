"""
Phase 3 — Node 2: Review Agent.

One-shot LLM call with a tuned prompt that handles both standard pytest
output and BDD scenario output. Only runs when has_failures is True.
"""
from langchain_ollama import ChatOllama
from langchain_core.messages import SystemMessage, HumanMessage

from orchestrator.state import GraphState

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


def review_node(state: GraphState) -> dict:
    llm = ChatOllama(model="llama3.1:8b", temperature=0)
    response = llm.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=state["test_output"]),
    ])
    return {"review": response.content}
