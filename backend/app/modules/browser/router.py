"""
Browser API Router
===================

Exposes endpoints for controlling the persistent Playwright browser instance,
scanning forms, and filling elements.
"""

from __future__ import annotations

import logging
from typing import List

from fastapi import APIRouter, HTTPException, status

from app.modules.browser.controller import get_browser_controller
from app.modules.browser.form_detector import FormDetector
from app.modules.browser.form_filler import FormFiller
from app.modules.browser.schemas import (
    BrowserStatus,
    ClickRequest,
    FillAllRequest,
    FillAllResponse,
    FormDetectionResult,
    FormFillingAction,
    FieldFillResult,
    NavigateRequest,
    PageInfo,
)

logger = logging.getLogger(__name__)

router = APIRouter()
detector = FormDetector()
filler = FormFiller()


@router.post("/launch", status_code=status.HTTP_200_OK)
async def launch_browser():
    """Launch the shared headed browser instance."""
    controller = get_browser_controller()
    try:
        await controller.launch()
        return {"status": "success", "message": "Browser launched successfully"}
    except Exception as exc:
        logger.error("Failed to launch browser: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to launch browser: {exc}"
        )


@router.post("/navigate", response_model=PageInfo)
async def navigate_browser(data: NavigateRequest):
    """Navigate browser to the specified URL."""
    controller = get_browser_controller()
    if not controller.is_alive():
        await controller.launch()
        
    try:
        final_url = await controller.navigate(data.url)
        title = await controller.get_title()
        
        # Detect fields automatically to provide form count
        detection = detector.detect(controller.page)
        form_count = len(detection.fields)  # Or grouping if grouped, but fields count is fine
        
        # Capture screenshot for page info
        screenshot = await controller.screenshot()
        
        return PageInfo(
            url=final_url,
            title=title,
            forms_detected=form_count,
            screenshot=screenshot
        )
    except Exception as exc:
        logger.error("Navigation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Navigation failed: {exc}"
        )


@router.get("/status", response_model=BrowserStatus)
async def get_status():
    """Get the current state of the browser, including a screenshot."""
    controller = get_browser_controller()
    try:
        return await controller.get_status(include_screenshot=True)
    except Exception as exc:
        logger.error("Failed to retrieve browser status: %s", exc)
        return BrowserStatus(is_alive=False)


@router.post("/screenshot")
async def take_screenshot(full_page: bool = False):
    """Take a screenshot of the active page."""
    controller = get_browser_controller()
    if not controller.is_alive():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Browser is not running."
        )
    try:
        encoded = await controller.screenshot(full_page=full_page)
        return {"screenshot": encoded}
    except Exception as exc:
        logger.error("Failed to take screenshot: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Screenshot failed: {exc}"
        )


@router.post("/detect-form", response_model=FormDetectionResult)
async def detect_form_fields():
    """Scan the current webpage and detect all interactive form fields."""
    controller = get_browser_controller()
    if not controller.is_alive():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Browser is not running."
        )
    try:
        result = detector.detect(controller.page)
        return result
    except Exception as exc:
        logger.error("Form field detection failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Detection failed: {exc}"
        )


@router.post("/fill", response_model=FieldFillResult)
async def fill_field(action: FormFillingAction):
    """Fill or interact with a single form field."""
    controller = get_browser_controller()
    if not controller.is_alive():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Browser is not running."
        )
    try:
        return await filler.fill_field(controller.page, action)
    except Exception as exc:
        logger.error("Failed to fill field: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Fill action failed: {exc}"
        )


@router.post("/fill-all", response_model=FillAllResponse)
async def fill_all_fields(data: FillAllRequest):
    """Fill all fields in a batch."""
    controller = get_browser_controller()
    if not controller.is_alive():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Browser is not running."
        )
    try:
        results = await filler.fill_all(controller.page, data.actions)
        all_succeeded = all(r.success for r in results)
        return FillAllResponse(results=results, all_succeeded=all_succeeded)
    except Exception as exc:
        logger.error("Failed to fill fields: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Batch fill failed: {exc}"
        )


@router.post("/click")
async def click_button_by_text(data: ClickRequest):
    """Click a button identified by its text labels."""
    controller = get_browser_controller()
    if not controller.is_alive():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Browser is not running."
        )
    try:
        success = await filler.click_button(controller.page, data.text)
        return {"status": "success" if success else "failed", "clicked": success}
    except Exception as exc:
        logger.error("Failed to click button: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Click button failed: {exc}"
        )


@router.post("/close", status_code=status.HTTP_200_OK)
async def close_browser():
    """Close the Playwright browser instance."""
    controller = get_browser_controller()
    try:
        await controller.close()
        return {"status": "success", "message": "Browser closed successfully"}
    except Exception as exc:
        logger.error("Failed to close browser: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to close browser: {exc}"
        )
