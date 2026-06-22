"""
BDD login tests using pytest-bdd + Gherkin.

Feature file: playwright_tests/features/login.feature
Each Scenario in the feature file becomes a pytest test function via scenarios().

Step flow:
  @given  → creates the LoginPage fixture (target_fixture="login_page")
  @when   → calls login() with credentials parsed from the Gherkin step text
  @then   → asserts the outcome

INTENTIONAL BUG in the error scenario: asserts exact match (==) instead of
substring match (in). The actual saucedemo error starts with "Epic sadface: …"
so the assertion will fail — giving the Review Agent something real to analyze.
"""
import os

from pytest_bdd import scenarios, given, when, then, parsers
from playwright.sync_api import Page

from pages.login_page import LoginPage

scenarios(os.path.join(os.path.dirname(__file__), "features/login.feature"))


@given("I am on the SauceDemo login page", target_fixture="login_page")
def on_login_page(page: Page) -> LoginPage:
    return LoginPage(page)


@when(parsers.parse('I log in with username "{username}" and password "{password}"'))
def log_in(login_page: LoginPage, username: str, password: str) -> None:
    login_page.login(username, password)


@then("I should see the inventory page")
def check_inventory(login_page: LoginPage) -> None:
    assert login_page.is_logged_in(), "Expected inventory page after valid login"


@then(parsers.parse('I should see the error "{expected_message}"'))
def check_error_message(login_page: LoginPage, expected_message: str) -> None:
    screenshot_path = login_page.take_screenshot("bdd_invalid_login_failure")
    actual_message = login_page.get_error_message()
    # INTENTIONAL BUG: == instead of `in`
    # actual: "Epic sadface: Username and password do not match any user in this service"
    assert actual_message == expected_message, (
        f"Screenshot: {screenshot_path}\n"
        f"Actual error: {actual_message}"
    )
