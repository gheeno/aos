# Phase 1 Explained — In Plain English

For someone who knows test automation but is new to AI agents.

---

## The Big Picture First

Think about what you do when a build fails:

1. You **read** the test output
2. You **decide** what to look at
3. You **run** something (maybe re-run the test, open the app, check a log)
4. You **read** the result
5. You **summarize** what you found to your team

**An AI agent does exactly this — in a loop.**

The only difference: the "you" in that list is replaced by an LLM (a language model). Everything else — the tests, the browser, the tools — is the same stuff you already know.

---

## Your Three Questions

---

### 1. Where is the "Agent" in the code?

Short answer: **there is no single `Agent` object.** The agent is the *combination* of three things working together:

```
LLM (the brain)  +  Tools (the hands)  +  The Loop (the heartbeat)
```

Let's find each one in `playwright_agent_v1.py`.

---

**The Brain — lines 67–72**

```python
llm = ChatOllama(model="llama3.1:8b", temperature=0)
llm_with_tools = llm.bind_tools(list(TOOLS.values()))
```

`ChatOllama` is a connection to your local Ollama server.  
`bind_tools` is how you hand the LLM a menu: "here are the things you're allowed to call."

Without `bind_tools`, the LLM can only type words back.  
With `bind_tools`, it can also say "I want to run this tool" in its response.

---

**The Hands — lines 32–47**

```python
@tool
def run_playwright_test(test_file: str) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", test_file, "-v", "--tb=short", "--no-header"],
        ...
    )
    return output
```

This is just a regular Python function that runs `pytest` in a subprocess and returns the output as a string.

The `@tool` decorator does two things:
- Wraps the function so the LLM can request it by name
- Reads the docstring and type hints to generate a description the LLM understands

Think of `@tool` as writing a test fixture that the LLM can request instead of your test file.

---

**The Heartbeat — lines 84–124**

```python
for step in range(1, max_steps + 1):
    response = llm_with_tools.invoke(messages)   # ask the LLM
    if not response.tool_calls:
        break                                     # LLM is done — final answer
    # otherwise: run the tool, feed result back, loop again
```

This `for` loop IS the agent behavior. Each iteration is one "turn" of thinking:
- Ask the LLM what to do next
- If it wants a tool: run the tool, hand the result back
- If it doesn't want a tool: it has finished — exit the loop

**The agent is done when the LLM stops asking for tools.**

---

### 2. How does the Agent send to the LLM?

The key line is **line 87**:

```python
response: AIMessage = llm_with_tools.invoke(messages)
```

Under the hood, this is an HTTP POST request to:
```
http://localhost:11434/api/chat
```

That's your local Ollama server. LangChain handles the HTTP call for you — you just call `.invoke()`.

What gets sent in that request is the entire `messages` list. This is important to understand:

**LLMs have no memory between calls. They are completely stateless.**

Every time you call `.invoke(messages)`, you send the entire conversation history from the beginning. The LLM reads all of it and replies as if it's been paying attention the whole time — but only because you're re-sending everything.

This is why `messages` is a list that grows with every step:

```
Step 1 send:  [HumanMessage("Run the tests")]
Step 1 recv:  AIMessage with tool_call → run_playwright_test
              → messages now has 2 items

Step 2 send:  [HumanMessage, AIMessage, ToolMessage(pytest output)]
Step 2 recv:  AIMessage with final answer
              → messages now has 4 items
```

By Step 2, you are sending the full conversation — the original task, the LLM's tool request, and the result of running the tool — all in one bundle.

---

**What the LLM actually "sees"**

The LLM doesn't see Python objects. LangChain serializes the messages into a JSON format that Ollama understands. Roughly:

```json
[
  {"role": "user", "content": "Run the Playwright login tests..."},
  {"role": "assistant", "content": "", "tool_calls": [{"name": "run_playwright_test", "args": {"test_file": "sample_tests/test_login.py"}}]},
  {"role": "tool", "content": "PASSED test_valid_login\nFAILED test_invalid_login..."}
]
```

The LLM reads this and knows: "I asked for a tool run, I got the results, now I should summarize them."

---

### 3. What was Playwright's involvement in all this?

**Playwright did not talk to the LLM at all.**

Playwright's only job was to run the browser tests — same as it always has. The involvement looks like this:

```
Agent Loop
   │
   ├── LLM says: "call run_playwright_test('sample_tests/test_login.py')"
   │
   ├── Python runs:  pytest sample_tests/test_login.py -v --tb=short
   │                    └── pytest-playwright fires up Chromium
   │                    └── Chromium loads saucedemo.com
   │                    └── Test logs in, asserts, passes or fails
   │                    └── Output captured as a string
   │
   └── That string is sent back to the LLM as a ToolMessage
```

Playwright never knew an AI was involved. It just ran tests. The agent's only contribution was:
1. Deciding to call the tool (the LLM's job)
2. Feeding the pytest output back to the LLM (the loop's job)
3. Summarizing what happened (the LLM's job again)

---

## The Full Flow — Step by Step

Here is what happens when you run `python playwright_agent_v1.py`:

```
main()
  └── run_agent("Run the Playwright login tests...")
        │
        ├── [Step 1] messages = [HumanMessage(task)]
        │           Send to Ollama via HTTP
        │           LLM responds: "I'll call run_playwright_test"
        │           response.tool_calls is NOT empty → keep going
        │
        ├── [Step 1] Run the tool:
        │           subprocess.run("pytest sample_tests/test_login.py ...")
        │           Chromium launches, tests run, output captured
        │           Append ToolMessage(pytest output) to messages
        │
        ├── [Step 2] messages = [HumanMessage, AIMessage, ToolMessage]
        │           Send all 3 to Ollama via HTTP
        │           LLM reads everything and writes a summary
        │           response.tool_calls IS empty → done
        │
        └── Return messages[-1].content  ← the LLM's final summary
```

---

## Analogy — The Agent as a Junior Tester

Imagine you have a junior tester and a test results dashboard:

| Concept | Real world |
|---------|-----------|
| `messages` | The chat thread you share with the junior tester |
| `HumanMessage` | You saying "run the login tests" |
| LLM | The junior tester |
| `run_playwright_test` tool | The button the junior tester can click to run a suite |
| `ToolMessage` | The test report the dashboard generates |
| `AIMessage` (final) | The junior tester's written summary of results |
| The `for` loop | The conversation: ask → wait → reply → ask again if needed |

The junior tester is not touching the browser directly — they're clicking a button and reading the output. That's exactly what the LLM does.

---

## What Phase 2 Changes

In Phase 1 the "junior tester" loop is written by hand (`for step in range(...)` in `run_agent`).

In Phase 2, **LangGraph takes over that loop** and adds:
- A second agent (the Review Agent — a "senior tester" who only reads failure reports)
- A router that decides whether the Review Agent needs to be involved at all
- A shared state dict that both agents read and write instead of passing messages manually

The concepts you just learned don't change. Only the scaffolding around them does.
