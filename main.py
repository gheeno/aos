"""
AOS — entry point.

Run with:
    python main.py                        # headless, all tests
    python main.py --headed               # headed, all tests
    python main.py playwright_tests/playwright_test_login_bdd.py  # specific file
    python main.py --headed playwright_tests/playwright_test_login_bdd.py
"""
import sys
import httpx

from orchestrator.graph import app


def _check_ollama() -> None:
    try:
        httpx.get("http://localhost:11434/api/tags", timeout=3)
    except httpx.ConnectError:
        raise SystemExit(
            "\nOllama is not running. Start it with:\n    ollama serve\n"
        )


def _parse_args() -> tuple[bool, str]:
    args = sys.argv[1:]
    headed = "--headed" in args
    paths = [a for a in args if not a.startswith("--")]
    test_path = paths[0] if paths else "playwright_tests/"
    return headed, test_path


if __name__ == "__main__":
    _check_ollama()

    headed, test_path = _parse_args()

    print(f"Running: {test_path}  |  mode: {'headed' if headed else 'headless'}\n")

    app.invoke({
        "task": "Run the Playwright tests and review any failures.",
        "headed": headed,
        "test_path": test_path,
        "test_output": "",
        "has_failures": False,
        "ollama_available": True,
        "review": "",
        "report": "",
    })
