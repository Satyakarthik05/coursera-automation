from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, TypeVar

from playwright.sync_api import BrowserContext, Page, Playwright, sync_playwright

from app.config import BROWSER_PROFILE_DIR

T = TypeVar("T")


class BrowserManager:
    """Manages a persistent Playwright Chromium session on a dedicated worker thread."""

    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="playwright-worker")
        self._playwright: Playwright | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None

    def run(self, fn: Callable[[Page], T], url: str | None = None) -> T:
        """Execute a callable on the dedicated Playwright thread with an active Page."""
        future = self._executor.submit(self._run_internal, fn, url)
        return future.result()

    def _ensure_context(self) -> Page:
        if self._playwright is None:
            self._playwright = sync_playwright().start()

        if self._context is None or len(self._context.pages) == 0:
            self._context = self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(BROWSER_PROFILE_DIR),
                headless=False,
                viewport={"width": 1440, "height": 900},
                args=["--disable-blink-features=AutomationControlled"],
            )
            self._page = self._context.pages[0] if self._context.pages else self._context.new_page()
        elif self._page is None or self._page.is_closed():
            self._page = self._context.pages[0]

        try:
            self._page.bring_to_front()
        except Exception:
            pass

        return self._page

    def _run_internal(self, fn: Callable[[Page], T], url: str | None) -> T:
        page = self._ensure_context()
        if url and (page.url == "about:blank" or not page.url.startswith("http")):
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
        return fn(page)

    def is_open(self) -> bool:
        return self._context is not None and self._page is not None and not self._page.is_closed()

    def close(self) -> None:
        def _close() -> None:
            if self._context is not None:
                self._context.close()
                self._context = None
                self._page = None
            if self._playwright is not None:
                self._playwright.stop()
                self._playwright = None

        self._executor.submit(_close).result()


browser_manager = BrowserManager()
