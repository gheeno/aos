# BDD Guide — Behavior-Driven Development with Playwright

## What Is BDD and Why It Matters for AI Agents

BDD is a way of writing tests in plain English before writing any code.

Instead of:
```python
def test_invalid_login_shows_error(login_page):
    login_page.login("bad_user", "bad_pass")
    assert login_page.get_error_message() == "..."
```

You write a **Feature file** first:
```gherkin
Scenario: Invalid credentials show an error message
  Given I am on the SauceDemo login page
  When I log in with username "bad_user" and password "bad_pass"
  Then I should see the error "Username and password do not match"
```

Then a **step definition** connects each plain-English line to Python code.

**Why this matters for AI agents specifically**: The Gherkin format (Given/When/Then) gives the Review Agent structured, business-readable context — not just a Python traceback. When a scenario fails, the agent sees exactly *what the intended behavior was* and *which step broke it*. That's better signal than raw assertion errors.

---

## The Reference Library

The user linked to [playwright-bdd](https://vitalets.github.io/playwright-bdd/#/) as inspiration. That library is for **JavaScript/TypeScript** Playwright projects.

This project is Python-based, so the equivalent is **`pytest-bdd`** — same Gherkin syntax, same Given/When/Then concepts, implemented for pytest.

| Concept | playwright-bdd (JS) | pytest-bdd (Python — this project) |
|---------|--------------------|------------------------------------|
| Feature files | `.feature` (Gherkin) | `.feature` (Gherkin) — identical |
| Step definitions | TypeScript functions | Python functions with `@given`, `@when`, `@then` |
| Test runner | Playwright Test | pytest + pytest-playwright |
| Browser fixtures | Built-in | `page` fixture from pytest-playwright |

---

## Project Structure

```
playwright_tests/
├── features/
│   └── login.feature                  ← Gherkin scenarios (plain English)
├── pages/
│   ├── base_page.py
│   ├── login_page.py
│   └── inventory_page.py
├── conftest.py
├── playwright_test_login.py           ← original pytest-style tests (Phase 1 reference)
└── playwright_test_login_bdd.py       ← BDD tests: step definitions + scenarios()
```

---

## How It Works — The Three Layers

### Layer 1: Feature File (`features/login.feature`)

Written in **Gherkin** — a plain-English language that non-developers can read and write.

```gherkin
Feature: SauceDemo Login
  As a registered SauceDemo user
  I want to log in to the application
  So that I can access the product inventory

  Scenario: Valid credentials grant access to inventory
    Given I am on the SauceDemo login page
    When I log in with username "standard_user" and password "secret_sauce"
    Then I should see the inventory page

  Scenario: Invalid credentials show an error message
    Given I am on the SauceDemo login page
    When I log in with username "not_a_real_user" and password "not_a_real_password"
    Then I should see the error "Username and password do not match"
```

**Rules of Gherkin:**
| Keyword | Meaning |
|---------|---------|
| `Feature` | The capability being described (one per file) |
| `Scenario` | One specific test case |
| `Given` | The starting state / precondition |
| `When` | The action being taken |
| `Then` | The expected outcome |

---

### Layer 2: Step Definitions (`playwright_test_login_bdd.py`)

Each `Given / When / Then` line in the feature file maps to a Python function decorated with `@given`, `@when`, or `@then`.

```python
@given("I am on the SauceDemo login page", target_fixture="login_page")
def on_login_page(page: Page) -> LoginPage:
    return LoginPage(page)
```

**`target_fixture="login_page"`**: This tells pytest-bdd to store the return value as a fixture named `login_page`. Subsequent steps in the same scenario can receive it as a parameter automatically — the same way pytest fixtures work.

```python
@when(parsers.parse('I log in with username "{username}" and password "{password}"'))
def log_in(login_page: LoginPage, username: str, password: str) -> None:
    login_page.login(username, password)
```

**`parsers.parse(...)`**: Extracts the `{username}` and `{password}` values from the Gherkin step text and passes them as function arguments. The values come from the feature file — `"standard_user"` and `"secret_sauce"` — with no hardcoding in the step definition.

```python
@then(parsers.parse('I should see the error "{expected_message}"'))
def check_error_message(login_page: LoginPage, expected_message: str) -> None:
    actual_message = login_page.get_error_message()
    assert actual_message == expected_message  # intentional bug: == instead of `in`
```

---

### Layer 3: `scenarios()` Call

```python
scenarios(os.path.join(os.path.dirname(__file__), "features/login.feature"))
```

This line links the feature file to the test file. pytest-bdd reads the feature file and generates one pytest test function per `Scenario`. Those functions are what pytest collects and runs — you can see them by name:

```
playwright_test_login_bdd.py::test_valid_credentials_grant_access_to_inventory
playwright_test_login_bdd.py::test_invalid_credentials_show_an_error_message
```

The test names are auto-generated from the Scenario names. No manual naming needed.

---

## Running the BDD Tests

```bash
# Run BDD tests only
.venv/bin/pytest playwright_tests/playwright_test_login_bdd.py -v --tb=short

# Run all tests (BDD + original)
.venv/bin/pytest -v --tb=short

# Run with visible browser
.venv/bin/pytest playwright_tests/playwright_test_login_bdd.py -v --headed
```

Expected output:
```
PASSED  test_valid_credentials_grant_access_to_inventory[chromium]
FAILED  test_invalid_credentials_show_an_error_message[chromium]
```

---

## The Intentional Bug (Same as Non-BDD Tests)

The `Then I should see the error "Username and password do not match"` step uses `==` (exact match). SauceDemo returns:

```
Epic sadface: Username and password do not match any user in this service
```

The assertion fails because the expected string is a substring of the actual string, not an exact match.

**The fix** (don't apply until Phase 3 prompt tuning — the Review Agent needs real failures to analyze):
```python
assert expected_message in actual_message  # substring match
```

---

## BDD vs. Non-BDD Tests — When to Use Each

| Situation | Use |
|-----------|-----|
| Describing behavior to non-technical stakeholders | BDD (Gherkin feature file) |
| Testing edge cases, internal logic, unit-level assertions | Standard pytest |
| AI agent needs to analyze failures | BDD (more readable context in output) |
| Quick one-off test during development | Standard pytest |

Both approaches exist in this project and both run with the same `pytest` command. The choice is about communication, not capability.

---

## Adding a New BDD Test

1. Add a `Scenario` block to `playwright_tests/features/login.feature`
2. If any `Given / When / Then` lines are new, add matching `@given/@when/@then` functions to `playwright_test_login_bdd.py`
3. If the step text already exists (e.g., `Given I am on the SauceDemo login page`), it reuses the existing step definition automatically — no duplication

---

## Dependency Notes

`pytest-bdd` is declared in `pyproject.toml`:
```toml
"pytest-bdd>=7.0.1"
```

Version 8.1.0 is installed. Two deprecation warnings appear on each run — they are internal to pytest-bdd 8.1.0 and do not affect test results. They will be resolved in a future pytest-bdd release.

---

## Mermaid: BDD Execution Flow

```mermaid
flowchart TD
    A([pytest collects\nplaywright_test_login_bdd.py]) --> B

    B["scenarios() reads\nfeatures/login.feature\n→ generates 2 test functions"]

    B --> C["test_valid_credentials_grant_access_to_inventory"]
    B --> D["test_invalid_credentials_show_an_error_message"]

    C --> C1["@given → LoginPage(page)"]
    C1 --> C2["@when → login(standard_user, secret_sauce)"]
    C2 --> C3["@then → assert is_logged_in() ✓"]
    C3 --> PASS([PASSED])

    D --> D1["@given → LoginPage(page)"]
    D1 --> D2["@when → login(not_a_real_user, not_a_real_password)"]
    D2 --> D3["@then → assert actual == expected\n⚠ intentional bug: == not in"]
    D3 --> FAIL([FAILED → Review Agent analyzes])

    style PASS fill:#2d6a4f,color:#fff
    style FAIL fill:#e76f51,color:#fff
    style A fill:#4a9eff,color:#fff
```
