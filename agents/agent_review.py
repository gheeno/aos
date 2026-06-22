"""
Phase 2 — Node 2: Review Agent.

Sends the raw pytest output to the LLM and gets a plain-English diagnosis back.
One-shot call — no tool loop needed, the LLM has all context in one message.
Only runs when has_failures is True (the graph router skips it otherwise).
"""
from langchain_ollama import ChatOllama
from langchain_core.messages import SystemMessage, HumanMessage

from orchestrator.state import GraphState

SYSTEM_PROMPT = """You are a test automation expert. You will receive pytest output containing one or more test failures.

For each failed test:
1. Name the test
2. State what assertion or error caused the failure (one sentence)
3. Give the most likely root cause (one sentence)
4. Suggest one concrete fix

Be direct. No preamble. No markdown headers. Output one block per failure."""


def review_node(state: GraphState) -> dict:
    llm = ChatOllama(model="llama3.1:8b", temperature=0)
    response = llm.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=state["test_output"]),
    ])
    return {"review": response.content}
