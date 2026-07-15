"""
BrowserController — manages a persistent Playwright Chromium instance.

Provides async methods for navigation, screenshots, JavaScript execution,
and lifecycle management.  All Playwright operations are wrapped in
try/except blocks with structured logging.
"""

from __future__ import annotations

import base64
import logging
from typing import Any

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    async_playwright,
)

from app.modules.browser.schemas import BrowserStatus

logger = logging.getLogger("pompil.browser.controller")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DEFAULT_VIEWPORT = {"width": 1280, "height": 800}
_DEFAULT_NAVIGATION_TIMEOUT_MS = 30_000
_DEFAULT_SELECTOR_TIMEOUT_MS = 10_000


class BrowserController:
    """Manages a single persistent Chromium browser session.

    Usage::

        ctrl = BrowserController()
        await ctrl.launch()
        await ctrl.navigate("https://example.com")
        shot = await ctrl.screenshot()
        await ctrl.close()
    """

    def __init__(self) -> None:
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        logger.info("BrowserController initialised (not yet launched).")

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def launch(self) -> None:
        """Launch a Chromium browser in headed mode with a default viewport."""
        if self._browser is not None and self._browser.is_connected():
            logger.warning("Browser already launched — skipping duplicate launch.")
            return
        try:
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=False,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-first-run",
                    "--no-default-browser-check",
                ],
            )
            self._context = await self._browser.new_context(
                viewport=_DEFAULT_VIEWPORT,
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/126.0.0.0 Safari/537.36"
                ),
            )
            self._page = await self._context.new_page()
            self._page.set_default_timeout(_DEFAULT_SELECTOR_TIMEOUT_MS)
            self._page.set_default_navigation_timeout(_DEFAULT_NAVIGATION_TIMEOUT_MS)
            logger.info("Browser launched successfully — viewport %s.", _DEFAULT_VIEWPORT)
        except Exception:
            logger.exception("Failed to launch browser.")
            await self.close()
            raise

    async def close(self) -> None:
        """Gracefully tear down browser, context, and Playwright."""
        for label, obj in [
            ("page", self._page),
            ("context", self._context),
            ("browser", self._browser),
        ]:
            if obj is not None:
                try:
                    await obj.close()
                    logger.debug("Closed %s.", label)
                except Exception:
                    logger.warning("Error closing %s (already closed?).", label, exc_info=True)

        if self._playwright is not None:
            try:
                await self._playwright.stop()
                logger.debug("Playwright stopped.")
            except Exception:
                logger.warning("Error stopping Playwright.", exc_info=True)

        self._page = self._context = self._browser = self._playwright = None
        logger.info("Browser fully closed.")

    def is_alive(self) -> bool:
        """Return ``True`` if the browser process is still connected."""
        try:
            return (
                self._browser is not None
                and self._browser.is_connected()
                and self._page is not None
                and not self._page.is_closed()
            )
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Page access (internal helper)
    # ------------------------------------------------------------------

    def _require_page(self) -> Page:
        """Return the active page or raise if the browser isn't running."""
        if self._page is None or not self.is_alive():
            raise RuntimeError("Browser is not running — call launch() first.")
        return self._page

    @property
    def page(self) -> Page:
        """Public accessor for the current Playwright page object."""
        return self._require_page()

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    async def navigate(self, url: str, *, wait_until: str = "networkidle") -> str:
        """Navigate to *url* and wait for the network to settle.

        Returns the final URL after any redirects.
        """
        page = self._require_page()
        logger.info("Navigating to %s (wait_until=%s) …", url, wait_until)
        try:
            response = await page.goto(url, wait_until=wait_until)  # type: ignore[arg-type]
            final_url = page.url
            status = response.status if response else "n/a"
            logger.info("Navigation complete — status=%s, url=%s", status, final_url)
            return final_url
        except Exception:
            logger.exception("Navigation to %s failed.", url)
            raise

    # ------------------------------------------------------------------
    # Screenshots
    # ------------------------------------------------------------------

    async def screenshot(self, *, full_page: bool = False) -> str:
        """Capture a PNG screenshot and return it as a base64-encoded string."""
        page = self._require_page()
        try:
            raw = await page.screenshot(full_page=full_page, type="png")
            encoded = base64.b64encode(raw).decode("ascii")
            logger.debug("Screenshot captured (%d bytes raw).", len(raw))
            return encoded
        except Exception:
            logger.exception("Screenshot failed.")
            raise

    async def screenshot_element(self, selector: str) -> str:
        """Screenshot a single element identified by *selector*."""
        page = self._require_page()
        try:
            element = await page.wait_for_selector(selector, timeout=_DEFAULT_SELECTOR_TIMEOUT_MS)
            if element is None:
                raise ValueError(f"Element not found: {selector}")
            raw = await element.screenshot(type="png")
            encoded = base64.b64encode(raw).decode("ascii")
            logger.debug("Element screenshot captured for '%s'.", selector)
            return encoded
        except Exception:
            logger.exception("Element screenshot failed for '%s'.", selector)
            raise

    # ------------------------------------------------------------------
    # Page introspection
    # ------------------------------------------------------------------

    async def get_page_html(self) -> str:
        """Return the full outer HTML of the document."""
        page = self._require_page()
        try:
            return await page.content()
        except Exception:
            logger.exception("Failed to get page HTML.")
            raise

    async def get_visible_text(self) -> str:
        """Return the inner text of ``<body>``."""
        page = self._require_page()
        try:
            return await page.inner_text("body")
        except Exception:
            logger.exception("Failed to get visible text.")
            raise

    async def get_current_url(self) -> str:
        """Return the current page URL."""
        return self._require_page().url

    async def get_title(self) -> str:
        """Return the current page title."""
        page = self._require_page()
        try:
            return await page.title()
        except Exception:
            logger.exception("Failed to get page title.")
            raise

    # ------------------------------------------------------------------
    # JavaScript execution
    # ------------------------------------------------------------------

    async def execute_js(self, script: str) -> Any:
        """Evaluate arbitrary JavaScript in the page context."""
        page = self._require_page()
        try:
            result = await page.evaluate(script)
            logger.debug("JS executed (result type=%s).", type(result).__name__)
            return result
        except Exception:
            logger.exception("JS execution failed.")
            raise

    # ------------------------------------------------------------------
    # Waiting
    # ------------------------------------------------------------------

    async def wait_for_selector(
        self,
        selector: str,
        *,
        timeout: int = _DEFAULT_SELECTOR_TIMEOUT_MS,
        state: str = "visible",
    ) -> None:
        """Block until *selector* reaches the given *state*."""
        page = self._require_page()
        try:
            await page.wait_for_selector(selector, timeout=timeout, state=state)  # type: ignore[arg-type]
            logger.debug("Selector '%s' reached state '%s'.", selector, state)
        except Exception:
            logger.warning("Timeout waiting for selector '%s' (state=%s).", selector, state)
            raise

    # ------------------------------------------------------------------
    # Aggregate status
    # ------------------------------------------------------------------

    async def get_status(self, *, include_screenshot: bool = True) -> BrowserStatus:
        """Build a :class:`BrowserStatus` snapshot of the current browser."""
        alive = self.is_alive()
        if not alive:
            return BrowserStatus(is_alive=False)

        page = self._require_page()
        try:
            url = page.url
            title = await page.title()
            loading = await page.evaluate("() => document.readyState !== 'complete'")
            shot = ""
            if include_screenshot:
                shot = await self.screenshot()
            return BrowserStatus(
                url=url,
                title=title,
                is_loading=loading,
                is_alive=True,
                screenshot_base64=shot,
            )
        except Exception:
            logger.exception("Failed to build BrowserStatus.")
            return BrowserStatus(is_alive=alive)


# Singleton accessor
_browser_controller: BrowserController | None = None


def get_browser_controller() -> BrowserController:
    """Return the global BrowserController singleton."""
    global _browser_controller
    if _browser_controller is None:
        _browser_controller = BrowserController()
    return _browser_controller

