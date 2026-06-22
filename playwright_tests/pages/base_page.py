import os
from playwright.sync_api import Page


class BasePage:
    """
    Common Page Actions class. All page objects inherit from this.
    Wraps raw Playwright calls into named, reusable methods so test
    code reads like English and locators are never duplicated.
    """

    def __init__(self, page: Page) -> None:
        self.page = page

    def navigate(self, url: str) -> None:
        self.page.goto(url)

    def click(self, locator: str) -> None:
        self.page.locator(locator).click()

    def fill(self, locator: str, value: str) -> None:
        self.page.locator(locator).fill(value)

    def get_text(self, locator: str) -> str:
        return self.page.locator(locator).inner_text()

    def is_visible(self, locator: str) -> bool:
        return self.page.locator(locator).is_visible()

    def wait_for_element(self, locator: str) -> None:
        self.page.locator(locator).wait_for()

    def take_screenshot(self, name: str) -> str:
        """
        Captures a screenshot and returns the saved path.
        Call this BEFORE the assertion so the screenshot is captured
        even when the test fails — that path becomes context for the Review Agent.
        """
        path = f"reports/screenshots/{name}.png"
        os.makedirs("reports/screenshots", exist_ok=True)
        self.page.screenshot(path=path)
        return path
