from typing import TypedDict


class GraphState(TypedDict):
    task: str               # Initial human request
    headed: bool            # True = show browser window; False = headless
    test_output: str        # Raw pytest output from playwright_node
    has_failures: bool      # True if pytest exited non-zero
    ollama_available: bool  # False if ollama serve is not reachable
    review: str             # Review Agent's analysis (empty if no failures)
    report: str             # Final formatted output
