"""
Browser module for POMpil — AI Personal Agent form-filling automation.

Provides browser control, form detection, and form filling capabilities
using async Playwright against real browser instances.
"""

from app.modules.browser.controller import BrowserController, get_browser_controller
from app.modules.browser.form_detector import FormDetector
from app.modules.browser.form_filler import FormFiller
from app.modules.browser.schemas import (
    BrowserStatus,
    FormDetectionResult,
    FormField,
    FormFillingAction,
    PageInfo,
)

__all__ = [
    "BrowserController",
    "get_browser_controller",
    "FormDetector",
    "FormFiller",
    "FormField",
    "FormDetectionResult",
    "FormFillingAction",
    "BrowserStatus",
    "PageInfo",
]
