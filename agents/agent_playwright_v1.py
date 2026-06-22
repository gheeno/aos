"""
Phase 1 — Step 6: Single agent + one tool.

No orchestration yet. The purpose of this file is to make the ReAct loop
visible and explicit, so you can see exactly what an "agent" is doing
at each step — before Phase 2 hands that loop to LangGraph.

Run with:
    python agents/agent_playwright_v1.py

What this demonstrates:
    - @tool: turns a plain Python function into something the LLM can call
    - llm.bind_tools(): tells the LLM which tools are available (sends their schemas)
    - The ReAct loop: think -> tool call -> observe result -> think -> final answer
    - AIMessage.tool_calls: how the LLM signals it wants to call a tool
    - ToolMessage: how we feed tool results back to the LLM
"""
import sys
import subprocess

from langchain_ollama import ChatOllama
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage, ToolMessage, AIMessage


# -- Tool definition -----------------------------------------------------------
# @tool does two things:
#   1. Wraps the function so the agent can call it via tool_name.invoke(tool_call)
#   2. Reads the docstring + type hints to build a schema sent to the LLM
#      so it knows what arguments to provide when it decides to call this tool.

@tool
def run_playwright_test(test_file: str) -> str:
    """
    Runs a pytest-playwright test file and returns the complete output.
    Use this to execute browser-based tests and see which passed or failed.

    Args:
        test_file: Relative path to the test file. Example: 'playwright_tests/playwright_test_login.py'
    """
    result = subprocess.run(
        [sys.executable, "-m", "pytest", test_file, "-v", "--tb=short", "--no-header"],
        capture_output=True,
        text=True,
    )
    output = (result.stdout + result.stderr).strip()
    return output or "No output was captured from pytest."


# -- Tool registry -------------------------------------------------------------
# One dict so the loop can dispatch without a chain of if/elif.
TOOLS = {
    "run_playwright_test": run_playwright_test,
}


# -- Agent loop ----------------------------------------------------------------

def run_agent(task: str, max_steps: int = 10) -> str:
    """
    Runs the ReAct agent loop manually.

    This is intentionally verbose so each step of the loop is visible.
    Phase 2 will replace this with LangGraph's create_react_agent, which
    does the same thing but adds state management and multi-agent routing.
    """
    llm = ChatOllama(model="llama3.1:8b", temperature=0)

    # bind_tools sends each tool's schema (name, description, parameters)
    # with every prompt. The LLM reads these schemas to know what it can call
    # and what arguments each tool expects.
    llm_with_tools = llm.bind_tools(list(TOOLS.values()))

    # The message list is the agent's full memory. Every iteration appends to it.
    # LLMs are stateless — we reconstruct context by sending the entire history
    # with every request.
    messages: list = [HumanMessage(content=task)]

    print("=" * 60)
    print("Playwright Agent v1 — Explicit ReAct Loop")
    print("=" * 60)
    print(f"Task: {task}\n")

    # Each iteration: ask the LLM → if it wants a tool, run it and feed the result back → repeat until
    # the LLM stops calling tools (final answer) or we hit max_steps.
    for step in range(1, max_steps + 1):
        print(f"[Step {step}] Sending {len(messages)} message(s) to llama3.1:8b ...")

        response: AIMessage = llm_with_tools.invoke(messages)
        messages.append(response)

        # If the LLM produced no tool_calls, it has reached its final answer.
        if not response.tool_calls:
            print(f"[Step {step}] No tool calls — agent is done.\n")
            break

        # The LLM wants to call one or more tools.
        for tool_call in response.tool_calls:
            name = tool_call["name"]
            args = tool_call["args"]
            print(f"[Step {step}] Agent calls -> {name}({args})")

            tool_fn = TOOLS.get(name)
            if tool_fn is None:
                tool_output = f"Error: unknown tool '{name}'"
            else:
                try:
                    # Pass args dict directly — invoke(full_tool_call) returns a
                    # ToolMessage in LangChain 0.3+; invoke(args) returns str.
                    tool_output = tool_fn.invoke(tool_call["args"])
                except Exception as exc:
                    tool_output = f"Tool raised an exception: {exc}"

            print(f"[Step {step}] Tool returned {len(tool_output)} chars.\n")

            # ToolMessage feeds the result back to the LLM.
            # tool_call_id links this result to the specific tool_call above —
            # important when the LLM requests multiple tools in one response.
            messages.append(
                ToolMessage(content=tool_output, tool_call_id=tool_call["id"])
            )

    else:
        print(f"[Warning] Reached max_steps ({max_steps}) without a final answer.")

    return messages[-1].content


# -- Entry point ---------------------------------------------------------------

def main() -> None:
    task = (
        "Run the Playwright login tests in 'playwright_tests/playwright_test_login.py'. "
        "Tell me: which tests passed, which failed, and for each failure "
        "give one plain-English sentence explaining what went wrong."
    )

    final_answer = run_agent(task)

    print("=" * 60)
    print("Agent Final Answer:")
    print("=" * 60)
    print(final_answer)


if __name__ == "__main__":
    main()
