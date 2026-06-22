from pages.login_page import LoginPage

VALID_USER = "standard_user"
VALID_PASS = "secret_sauce"

INVALID_USER = "not_a_real_user"
INVALID_PASS = "not_a_real_password"


def test_valid_login_succeeds(login_page: LoginPage) -> None:
    login_page.login(VALID_USER, VALID_PASS)
    assert login_page.is_logged_in(), "Expected inventory page after valid login"


def test_invalid_login_shows_error(login_page: LoginPage) -> None:
    login_page.login(INVALID_USER, INVALID_PASS)

    # Screenshot captured BEFORE the assertion so it's saved even on failure.
    # The Review Agent uses this path as context for what the UI showed.
    screenshot_path = login_page.take_screenshot("invalid_login_failure")

    error_message = login_page.get_error_message()

    # INTENTIONAL BUG: asserts the short substring as an exact match.
    # saucedemo.com returns the full "Epic sadface: ..." string, so == will fail.
    # The fix is: assert "Username and password do not match" in error_message
    assert error_message == "Username and password do not match", (
        f"Screenshot: {screenshot_path}\n"
        f"Actual error message: {error_message}"
    )
