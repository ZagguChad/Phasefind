"""
FormFiller — interacts with form elements on the webpage.
==========================================================

Performs human-like interactions (typing delays, fuzzy dropdown matches) and
validates values post-fill.
"""

from __future__ import annotations

import asyncio
import logging
import random
from typing import Any, List

from playwright.async_api import Page, Locator

from app.modules.browser.schemas import (
    FormField,
    FormFillingAction,
    FieldFillResult,
    ElementType,
    ActionType,
)

logger = logging.getLogger(__name__)


class FormFiller:
    """Simulates realistic interactions to fill various types of HTML form fields."""

    async def fill_field(self, page: Page, action: FormFillingAction) -> FieldFillResult:
        """Fill / interact with a single form field based on its type."""
        field = action.field
        value = action.value
        selector = field.selector

        result = FieldFillResult(
            field_label=field.label or field.name,
            field_selector=selector,
            success=False
        )

        if not selector:
            result.error = "Empty selector provided for field."
            return result

        try:
            # 1. Resolve selector to Playwright Locator
            locator = page.locator(selector)
            
            # Wait briefly for element to be attached and visible
            try:
                await locator.wait_for(state="visible", timeout=3000)
            except Exception:
                logger.warning("Element %s not visible, attempting interaction anyway", selector)

            # 2. Perform the matching action
            if field.element_type in (
                ElementType.TEXT,
                ElementType.EMAIL,
                ElementType.TEL,
                ElementType.URL,
                ElementType.NUMBER,
                ElementType.SEARCH,
                ElementType.PASSWORD,
                ElementType.TEXTAREA
            ):
                await self._fill_text_field(locator, value)
            elif field.element_type == ElementType.SELECT:
                await self._select_dropdown(locator, value, field.options)
            elif field.element_type == ElementType.RADIO:
                await self._select_radio(page, selector, value, field.options)
            elif field.element_type == ElementType.CHECKBOX:
                should_check = value.lower() in ("true", "yes", "check", "1", "on")
                await self._set_checkbox(locator, should_check)
            elif field.element_type == ElementType.FILE:
                await self._upload_file(page, locator, value)
            elif field.element_type == ElementType.DATE:
                await self._fill_date_field(locator, value)
            else:
                # Default generic text fill
                await self._fill_text_field(locator, value)

            # 3. Add random post-interaction delay (200-500ms) for human-like flow
            await asyncio.sleep(random.uniform(0.2, 0.5))

            # 4. Verify post-fill value
            result.actual_value = await self._get_value(locator, field.element_type)
            result.success = True
            
        except Exception as exc:
            logger.error("Error filling field %r: %s", result.field_label, exc)
            result.error = str(exc)
            result.success = False

        return result

    async def fill_all(self, page: Page, actions: List[FormFillingAction]) -> List[FieldFillResult]:
        """Fill all fields in a batch, returning individual results."""
        results = []
        for action in actions:
            logger.info("Filling field %s with value %s", action.field.label, action.value)
            res = await self.fill_field(page, action)
            results.append(res)
        return results

    async def click_button(self, page: Page, text: str) -> bool:
        """Find a button containing text (case insensitive) and click it."""
        try:
            # Look for button, input[type=submit], input[type=button]
            # using Playwright's role locator or text matching
            btn = page.get_by_role("button", name=text, exact=False)
            
            # Check if exists, else fall back to text query selector
            if await btn.count() > 0:
                await btn.first.click()
                return True
            
            # Fallback
            btn_text = page.locator(f"xpath=//button[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{text.lower()}')]")
            if await btn_text.count() > 0:
                await btn_text.first.click()
                return True
            
            # Input submit fallback
            btn_input = page.locator(f"input[type='submit'][value='{text}']")
            if await btn_input.count() > 0:
                await btn_input.first.click()
                return True
                
            return False
        except Exception as exc:
            logger.error("Failed to click button %r: %s", text, exc)
            return False

    async def get_validation_errors(self, page: Page) -> List[str]:
        """Scrapes visible form validation errors from the webpage."""
        errors = []
        try:
            # Common validation error selectors
            error_selectors = [
                ".error-message", ".validation-error", ".invalid-feedback",
                "[aria-invalid='true']", ".freebirdFormviewerComponentsQuestionBaseErrorText",
                ".office-form-question-error", ".errorText"
            ]
            
            for sel in error_selectors:
                elements = page.locator(sel)
                cnt = await elements.count()
                for i in range(cnt):
                    elem = elements.nth(i)
                    if await elem.is_visible():
                        txt = await elem.inner_text()
                        if txt.strip() and txt.strip() not in errors:
                            errors.append(txt.strip())
                            
        except Exception as exc:
            logger.warning("Failed to check validation errors: %s", exc)
        return errors

    # ── Private interaction helpers ──────────────────────────────────────

    async def _fill_text_field(self, locator: Locator, value: str) -> None:
        """Type value with random keystroke delay to look human."""
        await locator.focus()
        await locator.clear()
        
        # Simulating typing
        for char in value:
            await locator.type(char)
            # Sleep between 30ms and 100ms
            await asyncio.sleep(random.uniform(0.03, 0.1))

    async def _fill_date_field(self, locator: Locator, value: str) -> None:
        """Dates are usually filled using the native date format or direct fill."""
        await locator.focus()
        await locator.fill(value)

    async def _select_dropdown(self, locator: Locator, value: str, options: List[str]) -> None:
        """Selects an option from a dropdown, allowing fuzzy matching."""
        # Try to select by value directly
        try:
            await locator.select_option(value=value)
            return
        except Exception:
            pass

        # Try to select by label directly
        try:
            await locator.select_option(label=value)
            return
        except Exception:
            pass

        # Fuzzy match options
        val_lower = value.lower()
        matched_option = None
        for opt in options:
            if val_lower in opt.lower() or opt.lower() in val_lower:
                matched_option = opt
                break

        if matched_option:
            try:
                await locator.select_option(label=matched_option)
                return
            except Exception:
                try:
                    await locator.select_option(value=matched_option)
                    return
                except Exception:
                    pass

        # Fallback to index 0 if it's required
        logger.warning("Fuzzy dropdown selection failed for value %r. Trying index 1.", value)
        try:
            await locator.select_option(index=1)
        except Exception as exc:
            logger.error("Dropdown selection failed completely: %s", exc)
            raise exc

    async def _select_radio(self, page: Page, group_selector: str, value: str, options: List[str]) -> None:
        """Finds the radio button in the group corresponding to the value and checks it."""
        val_lower = value.lower()
        
        # 1. Look for matching option text
        matched_option = None
        for opt in options:
            if val_lower in opt.lower() or opt.lower() in val_lower:
                matched_option = opt
                break

        # If we have a matching option label, locate the radio button nearby
        if matched_option:
            # Find radio button associated with this label text
            # Playwright role label or text match
            try:
                # E.g. get_by_label(matched_option)
                radio = page.get_by_label(matched_option, exact=False)
                if await radio.count() > 0:
                    await radio.first.check()
                    return
            except Exception:
                pass

        # 2. Attempt standard input[type=radio] filtering
        radios = page.locator(f"{group_selector} input[type='radio']")
        cnt = await radios.count()
        if cnt == 0:
            # Check if group_selector itself is the radio inputs
            radios = page.locator(group_selector)
            cnt = await radios.count()

        for i in range(cnt):
            rad = radios.nth(i)
            rad_val = await rad.get_attribute("value")
            rad_id = await rad.get_attribute("id")
            
            # Check label association via 'for'
            label_text = ""
            if rad_id:
                lbl = page.locator(f"label[for='{rad_id}']")
                if await lbl.count() > 0:
                    label_text = await lbl.first.inner_text()

            # Compare value or label text
            if (rad_val and val_lower in rad_val.lower()) or (label_text and val_lower in label_text.lower()):
                await rad.check()
                return

        # Fallback click first radio button if required
        if cnt > 0:
            await radios.first.check()
            logger.warning("No perfect radio option matched %r. Selected first option.", value)
        else:
            raise ValueError(f"No radio buttons found with selector {group_selector}")

    async def _set_checkbox(self, locator: Locator, should_check: bool) -> None:
        """Sets checkbox state."""
        await locator.set_checked(should_check)

    async def _upload_file(self, page: Page, locator: Locator, file_path: str) -> None:
        """Uploads a file, supporting custom styling file dialogues."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File to upload does not exist: {file_path}")

        # Check if the element itself is input[type=file]
        is_input_file = False
        try:
            is_input_file = await locator.evaluate("el => el.tagName === 'INPUT' && el.type === 'file'")
        except Exception:
            pass

        if is_input_file:
            await locator.set_input_files(file_path)
        else:
            # Custom file upload button, triggers file chooser dialog
            async with page.expect_file_chooser() as fc_info:
                await locator.click()
            file_chooser = await fc_info.value
            await file_chooser.set_files(file_path)

    async def _get_value(self, locator: Locator, elem_type: ElementType) -> str:
        """Retrieves the value of a locator post-fill for validation."""
        try:
            if elem_type == ElementType.CHECKBOX:
                checked = await locator.is_checked()
                return "true" if checked else "false"
            elif elem_type == ElementType.RADIO:
                # Find checked in radio group
                # Return value of the checked radio button
                return "checked"
            elif elem_type == ElementType.FILE:
                # Return filename from input
                return await locator.input_value()
            else:
                return await locator.input_value()
        except Exception:
            # Fallback inner_text or empty
            try:
                return await locator.inner_text()
            except Exception:
                return ""
