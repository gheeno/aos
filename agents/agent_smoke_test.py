"""
Phase 1 — Step 5: LangChain + Ollama connection smoke test.

No tools. No orchestration. One goal: prove the LLM integration works
before building anything on top of it.

Run with:
    python smoke_test_agent.py

What this demonstrates:
    - ChatOllama: the LangChain wrapper around Ollama's /api/chat endpoint
    - HumanMessage: the standard message type for user input
    - llm.invoke(): sends the message list to the model and waits for a response
    - response.content: the model's reply as a plain string
"""
from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage


def main() -> None:
    print("=" * 60)
    print("Smoke Test — LangChain → Ollama")
    print("=" * 60)
    print()
    print("Connecting to Ollama at http://localhost:11434 ...")
    print("(Make sure `ollama serve` is running in another terminal)")
    print()

    # temperature=0 → deterministic output, same answer every run.
    # Useful while building so behavior is predictable.
    llm = ChatOllama(model="llama3.1:8b", temperature=0)

    prompt = HumanMessage(content=(
        "You are a test automation expert. "
        "List 3 common causes of flaky Playwright tests. "
        "One sentence per cause. Number them 1-3."
    ))

    print(f"Prompt: {prompt.content}")
    print()
    print("Waiting for response from llama3.1:8b ...")
    print("-" * 60)

    response = llm.invoke([prompt])

    print(response.content)
    print()
    print("Smoke test PASSED — Ollama is reachable and responding.")


if __name__ == "__main__":
    main()
