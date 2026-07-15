"""
FormDetector — comprehensive form-field extraction engine.

Handles standard HTML ``<form>`` elements, orphan fields (SPA patterns),
and provider-specific layouts for **Google Forms**, **Typeform**, and
**Microsoft Forms**.

Detection pipeline
------------------
1. Identify the form provider from URL and DOM signatures.
2. Run the provider-specific extractor (falls back to generic).
3. Scan for orphan fields outside any ``<form>`` tag.
4. De-duplicate by selector.
5. Return a structured :class:`FormDetectionResult`.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from playwright.async_api import ElementHandle, Page

from app.modules.browser.schemas import (
    ElementType,
    FormDetectionResult,
    FormField,
    FormMetadata,
)

logger = logging.getLogger("pompil.browser.form_detector")

# ---------------------------------------------------------------------------
# Selector constants used across providers
# ---------------------------------------------------------------------------

_INPUT_SELECTOR = "input, select, textarea, [contenteditable='true'], [role='textbox'], [role='listbox'], [role='combobox'], [role='checkbox'], [role='radio']"

# Google Forms selectors
_GF_QUESTION_ROOT = "div[role='listitem'], div.freebirdFormviewerComponentsQuestionBaseRoot, div.Qr7Oae"
_GF_TITLE = ".freebirdFormviewerComponentsQuestionBaseTitle, .M7eMe, span[class*='exportItemTitle']"
_GF_TEXT_INPUT = "input.whsOnd, input.zHQkBf, input[type='text'], input[type='email'], input[type='url'], input[type='tel'], input[type='number']"
_GF_TEXTAREA = "textarea.KHxj8b, textarea"
_GF_RADIO_GROUP = "div[role='radiogroup'], div[role='group']"
_GF_RADIO_OPTION = "div[role='radio'], label[role='radio'], span[role='radio']"
_GF_CHECKBOX_GROUP = "div[role='group']"
_GF_CHECKBOX_OPTION = "div[role='checkbox'], label[role='checkbox']"
_GF_SELECT = "div[role='listbox']"
_GF_OPTION = "div[role='option']"
_GF_DATE_INPUT = "input[type='date'], input[aria-label*='Day'], input[aria-label*='Month'], input[aria-label*='Year']"

# Microsoft Forms selectors
_MS_QUESTION = "div.office-form-question, div[data-automation-id='questionItem']"
_MS_TITLE = ".office-form-question-title, span[class*='question-title']"

# Typeform selectors
_TF_QUESTION = "[data-qa], [data-qa-question]"


class FormDetector:
    """Stateless service that extracts :class:`FormField` objects from a
    Playwright :class:`Page`.

    Usage::

        detector = FormDetector()
        result = await detector.detect(page)
        for field in result.fields:
            print(field.label, field.element_type)
    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def detect(self, page: Page) -> FormDetectionResult:
        """Run the full detection pipeline on *page*."""
        url = page.url
        title = await page.title()
        provider = await self._identify_provider(page, url)
        logger.info("Detecting forms on %s (provider=%s).", url, provider)

        fields: list[FormField] = []
        metadata = FormMetadata(form_provider=provider)
        errors: list[str] = []

        try:
            if provider == "google_forms":
                fields, metadata = await self._detect_google_forms(page)
            elif provider == "typeform":
                fields, metadata = await self._detect_typeform(page)
            elif provider == "microsoft_forms":
                fields, metadata = await self._detect_microsoft_forms(page)
            else:
                fields, metadata = await self._detect_standard(page)
        except Exception as exc:
            msg = f"Provider detection ({provider}) failed: {exc}"
            logger.exception(msg)
            errors.append(msg)

        # Always try orphan / SPA fields
        try:
            orphans = await self._detect_orphan_fields(page, existing_selectors={f.selector for f in fields})
            fields.extend(orphans)
        except Exception as exc:
            msg = f"Orphan field detection failed: {exc}"
            logger.warning(msg)
            errors.append(msg)

        # De-duplicate
        fields = self._deduplicate(fields)

        result = FormDetectionResult(
            fields=fields,
            metadata=metadata,
            page_url=url,
            page_title=title,
            total_fields=len(fields),
            detection_errors=errors,
        )
        logger.info("Detection complete — %d field(s) found.", len(fields))
        return result

    # ------------------------------------------------------------------
    # Provider identification
    # ------------------------------------------------------------------

    async def _identify_provider(self, page: Page, url: str) -> str:
        """Heuristically determine the form provider."""
        url_lower = url.lower()

        if "docs.google.com/forms" in url_lower or "forms.gle" in url_lower:
            return "google_forms"
        if "typeform.com" in url_lower:
            return "typeform"
        if "forms.office.com" in url_lower or "forms.microsoft.com" in url_lower:
            return "microsoft_forms"

        # DOM-based fallback detection
        try:
            has_gf = await page.query_selector(".freebirdFormviewerViewFormContent, div.o3Dpx")
            if has_gf:
                return "google_forms"

            has_tf = await page.query_selector("[data-qa], [class*='TypeformBlock']")
            if has_tf:
                return "typeform"

            has_ms = await page.query_selector(".office-form-question, [data-automation-id='formRenderer']")
            if has_ms:
                return "microsoft_forms"
        except Exception:
            logger.debug("DOM-based provider detection failed; defaulting to standard.")

        return "standard"

    # ------------------------------------------------------------------
    # Standard HTML form detection
    # ------------------------------------------------------------------

    async def _detect_standard(self, page: Page) -> tuple[list[FormField], FormMetadata]:
        """Extract fields from every ``<form>`` element on the page."""
        fields: list[FormField] = []
        form_elements = await page.query_selector_all("form")
        metadata = FormMetadata(form_provider="standard")

        if form_elements:
            first = form_elements[0]
            metadata.action_url = await first.get_attribute("action") or ""
            metadata.method = (await first.get_attribute("method") or "GET").upper()
            metadata.form_id = await first.get_attribute("id") or ""
            metadata.form_name = await first.get_attribute("name") or ""
            # Attempt to find a heading
            metadata.title = await self._find_form_title(page)

        for form_el in form_elements:
            input_elements = await form_el.query_selector_all(_INPUT_SELECTOR)
            for el in input_elements:
                try:
                    field = await self._element_to_field(el, page)
                    if field is not None:
                        fields.append(field)
                except Exception:
                    logger.debug("Skipping element in standard form.", exc_info=True)

        return fields, metadata

    # ------------------------------------------------------------------
    # Orphan / SPA field detection
    # ------------------------------------------------------------------

    async def _detect_orphan_fields(
        self,
        page: Page,
        existing_selectors: set[str],
    ) -> list[FormField]:
        """Find interactive elements that live outside ``<form>`` tags."""
        fields: list[FormField] = []

        # JS: collect orphan inputs not inside a <form>
        orphan_handles: list[ElementHandle] = await page.query_selector_all(
            "body :is(input, select, textarea, "
            "[contenteditable='true'], "
            "[role='textbox'], [role='listbox'], [role='combobox'], "
            "[role='checkbox'], [role='radio'])"
        )

        for el in orphan_handles:
            try:
                # Skip if it's inside a <form>
                inside_form = await el.evaluate("el => !!el.closest('form')")
                if inside_form:
                    continue

                field = await self._element_to_field(el, page)
                if field is not None and field.selector not in existing_selectors:
                    fields.append(field)
            except Exception:
                logger.debug("Skipping orphan element.", exc_info=True)

        return fields

    # ------------------------------------------------------------------
    # Google Forms
    # ------------------------------------------------------------------

    async def _detect_google_forms(self, page: Page) -> tuple[list[FormField], FormMetadata]:
        """Extract fields from a Google Forms page."""
        fields: list[FormField] = []
        metadata = FormMetadata(form_provider="google_forms")
        metadata.title = await self._find_form_title_gf(page)

        question_blocks = await page.query_selector_all(_GF_QUESTION_ROOT)
        logger.debug("Google Forms: found %d question block(s).", len(question_blocks))

        for idx, block in enumerate(question_blocks):
            try:
                label = await self._extract_label_gf(block)
                required = await self._is_required_gf(block)

                # Try text input
                text_el = await block.query_selector(_GF_TEXT_INPUT)
                if text_el:
                    field = await self._gf_text_field(text_el, label, required, idx)
                    fields.append(field)
                    continue

                # Try textarea
                textarea_el = await block.query_selector(_GF_TEXTAREA)
                if textarea_el:
                    field = await self._gf_textarea_field(textarea_el, label, required, idx)
                    fields.append(field)
                    continue

                # Try radio group
                radio_group = await block.query_selector(_GF_RADIO_GROUP)
                if radio_group:
                    field = await self._gf_radio_field(block, radio_group, label, required, idx)
                    fields.append(field)
                    continue

                # Try checkbox group
                checkbox_els = await block.query_selector_all(_GF_CHECKBOX_OPTION)
                if checkbox_els:
                    field = await self._gf_checkbox_field(block, checkbox_els, label, required, idx)
                    fields.append(field)
                    continue

                # Try dropdown / select
                dropdown = await block.query_selector(_GF_SELECT)
                if dropdown:
                    field = await self._gf_dropdown_field(block, dropdown, label, required, idx)
                    fields.append(field)
                    continue

                # Try date input
                date_el = await block.query_selector(_GF_DATE_INPUT)
                if date_el:
                    field = await self._gf_date_field(block, date_el, label, required, idx)
                    fields.append(field)
                    continue

                logger.debug("Google Forms: question %d had no recognised input.", idx)
            except Exception:
                logger.debug("Error extracting Google Forms question %d.", idx, exc_info=True)

        return fields, metadata

    async def _extract_label_gf(self, block: ElementHandle) -> str:
        """Extract the question label from a Google Forms question block."""
        for sel in [
            ".M7eMe",
            ".freebirdFormviewerComponentsQuestionBaseTitle",
            "span[class*='exportItemTitle']",
            "[data-params] span",
        ]:
            el = await block.query_selector(sel)
            if el:
                text = (await el.inner_text()).strip()
                if text:
                    return text
        # Fallback: first meaningful text
        text = (await block.inner_text()).strip()
        return text.split("\n")[0][:120] if text else ""

    async def _is_required_gf(self, block: ElementHandle) -> bool:
        """Check if a Google Forms question is required."""
        # Google marks required with an asterisk span or aria-required
        has_asterisk = await block.query_selector("span[aria-label='Required question'], span.vnumgf")
        if has_asterisk:
            return True
        req_attr = await block.evaluate(
            "el => el.querySelector('[aria-required]')?.getAttribute('aria-required')"
        )
        return req_attr == "true"

    async def _gf_text_field(
        self, el: ElementHandle, label: str, required: bool, idx: int
    ) -> FormField:
        input_type = (await el.get_attribute("type") or "text").lower()
        element_type = self._map_input_type(input_type)
        selector = await self._build_selector_for_handle(el)
        return FormField(
            element_type=element_type,
            label=label,
            name=await el.get_attribute("name") or "",
            id=await el.get_attribute("id") or "",
            placeholder=await el.get_attribute("placeholder") or "",
            required=required,
            current_value=await el.input_value() if element_type != ElementType.HIDDEN else "",
            selector=selector,
            autocomplete=await el.get_attribute("autocomplete") or "",
            context_clues=[f"google_forms_question_{idx}"],
        )

    async def _gf_textarea_field(
        self, el: ElementHandle, label: str, required: bool, idx: int
    ) -> FormField:
        selector = await self._build_selector_for_handle(el)
        return FormField(
            element_type=ElementType.TEXTAREA,
            label=label,
            name=await el.get_attribute("name") or "",
            id=await el.get_attribute("id") or "",
            placeholder=await el.get_attribute("placeholder") or "",
            required=required,
            current_value=await el.input_value(),
            selector=selector,
            context_clues=[f"google_forms_question_{idx}"],
        )

    async def _gf_radio_field(
        self,
        block: ElementHandle,
        group: ElementHandle,
        label: str,
        required: bool,
        idx: int,
    ) -> FormField:
        options = await self._extract_options_from_handles(
            await block.query_selector_all(_GF_RADIO_OPTION)
        )
        selector = await self._build_selector_for_handle(group)
        return FormField(
            element_type=ElementType.RADIO,
            label=label,
            options=options,
            required=required,
            selector=selector,
            context_clues=[f"google_forms_question_{idx}"],
        )

    async def _gf_checkbox_field(
        self,
        block: ElementHandle,
        cb_elements: list[ElementHandle],
        label: str,
        required: bool,
        idx: int,
    ) -> FormField:
        options = await self._extract_options_from_handles(cb_elements)
        selector = await self._build_selector_for_handle(block)
        return FormField(
            element_type=ElementType.CHECKBOX,
            label=label,
            options=options,
            required=required,
            selector=selector,
            context_clues=[f"google_forms_question_{idx}"],
        )

    async def _gf_dropdown_field(
        self,
        block: ElementHandle,
        dropdown: ElementHandle,
        label: str,
        required: bool,
        idx: int,
    ) -> FormField:
        options: list[str] = []
        opt_els = await dropdown.query_selector_all(_GF_OPTION)
        for opt in opt_els:
            text = (await opt.inner_text()).strip()
            if text and text.lower() not in ("choose", "select", ""):
                options.append(text)
        selector = await self._build_selector_for_handle(dropdown)
        return FormField(
            element_type=ElementType.SELECT,
            label=label,
            options=options,
            required=required,
            selector=selector,
            context_clues=[f"google_forms_question_{idx}"],
        )

    async def _gf_date_field(
        self,
        block: ElementHandle,
        el: ElementHandle,
        label: str,
        required: bool,
        idx: int,
    ) -> FormField:
        selector = await self._build_selector_for_handle(el)
        return FormField(
            element_type=ElementType.DATE,
            label=label,
            required=required,
            selector=selector,
            context_clues=[f"google_forms_question_{idx}"],
        )

    async def _find_form_title_gf(self, page: Page) -> str:
        """Extract the Google Forms title."""
        for sel in [
            "div.ahS2Le",
            ".freebirdFormviewerViewHeaderTitle",
            "div[role='heading']",
            "h1",
        ]:
            el = await page.query_selector(sel)
            if el:
                text = (await el.inner_text()).strip()
                if text:
                    return text
        return ""

    # ------------------------------------------------------------------
    # Typeform
    # ------------------------------------------------------------------

    async def _detect_typeform(self, page: Page) -> tuple[list[FormField], FormMetadata]:
        """Extract fields from a Typeform page (one question at a time)."""
        fields: list[FormField] = []
        metadata = FormMetadata(form_provider="typeform")
        metadata.title = await self._find_form_title(page)

        # Typeform shows one question at a time
        question_blocks = await page.query_selector_all(
            "[data-qa='question-container'], [data-qa], "
            "div[class*='QuestionWrapper'], div[class*='question']"
        )

        for idx, block in enumerate(question_blocks):
            try:
                # Visibility check — Typeform hides inactive questions
                is_visible = await block.is_visible()
                if not is_visible:
                    continue

                label = await self._extract_label_generic(block, page)

                # Text input
                text_el = await block.query_selector("input[type='text'], input[type='email'], input[type='tel'], input[type='url'], input[type='number'], input:not([type])")
                if text_el and await text_el.is_visible():
                    field = await self._element_to_field(text_el, page, override_label=label)
                    if field:
                        field.context_clues.append(f"typeform_question_{idx}")
                        fields.append(field)
                    continue

                # Textarea
                textarea_el = await block.query_selector("textarea")
                if textarea_el and await textarea_el.is_visible():
                    field = await self._element_to_field(textarea_el, page, override_label=label)
                    if field:
                        field.context_clues.append(f"typeform_question_{idx}")
                        fields.append(field)
                    continue

                # Choices (radio-like buttons)
                choices = await block.query_selector_all(
                    "[data-qa='choice'], [role='radio'], [role='option'], button[class*='choice']"
                )
                if choices:
                    options = await self._extract_options_from_handles(choices)
                    selector = await self._build_selector_for_handle(block)
                    fields.append(FormField(
                        element_type=ElementType.RADIO,
                        label=label,
                        options=options,
                        selector=selector,
                        context_clues=[f"typeform_question_{idx}"],
                    ))
                    continue

                # Select / dropdown
                select_el = await block.query_selector("select, [role='listbox']")
                if select_el and await select_el.is_visible():
                    field = await self._element_to_field(select_el, page, override_label=label)
                    if field:
                        field.context_clues.append(f"typeform_question_{idx}")
                        fields.append(field)
                    continue

                # File upload
                file_el = await block.query_selector("input[type='file']")
                if file_el:
                    field = await self._element_to_field(file_el, page, override_label=label)
                    if field:
                        field.context_clues.append(f"typeform_question_{idx}")
                        fields.append(field)
                    continue

            except Exception:
                logger.debug("Error extracting Typeform question %d.", idx, exc_info=True)

        return fields, metadata

    # ------------------------------------------------------------------
    # Microsoft Forms
    # ------------------------------------------------------------------

    async def _detect_microsoft_forms(self, page: Page) -> tuple[list[FormField], FormMetadata]:
        """Extract fields from a Microsoft Forms page."""
        fields: list[FormField] = []
        metadata = FormMetadata(form_provider="microsoft_forms")
        metadata.title = await self._find_form_title(page)

        question_blocks = await page.query_selector_all(_MS_QUESTION)
        logger.debug("Microsoft Forms: found %d question block(s).", len(question_blocks))

        for idx, block in enumerate(question_blocks):
            try:
                label = ""
                title_el = await block.query_selector(_MS_TITLE)
                if title_el:
                    label = (await title_el.inner_text()).strip()

                if not label:
                    label = await self._extract_label_generic(block, page)

                required = False
                req_el = await block.query_selector("[aria-required='true'], .required-indicator, span.is-required")
                if req_el:
                    required = True

                # Text input
                text_el = await block.query_selector("input[type='text'], input[type='email'], input:not([type])")
                if text_el:
                    field = await self._element_to_field(text_el, page, override_label=label)
                    if field:
                        field.required = required
                        field.context_clues.append(f"microsoft_forms_question_{idx}")
                        fields.append(field)
                    continue

                # Textarea
                textarea_el = await block.query_selector("textarea")
                if textarea_el:
                    field = await self._element_to_field(textarea_el, page, override_label=label)
                    if field:
                        field.required = required
                        field.context_clues.append(f"microsoft_forms_question_{idx}")
                        fields.append(field)
                    continue

                # Radio
                radios = await block.query_selector_all("input[type='radio'], [role='radio']")
                if radios:
                    options = await self._extract_options_from_handles(radios, use_label_sibling=True)
                    selector = await self._build_selector_for_handle(block)
                    fields.append(FormField(
                        element_type=ElementType.RADIO,
                        label=label,
                        options=options,
                        required=required,
                        selector=selector,
                        context_clues=[f"microsoft_forms_question_{idx}"],
                    ))
                    continue

                # Checkbox
                checkboxes = await block.query_selector_all("input[type='checkbox'], [role='checkbox']")
                if checkboxes:
                    options = await self._extract_options_from_handles(checkboxes, use_label_sibling=True)
                    selector = await self._build_selector_for_handle(block)
                    fields.append(FormField(
                        element_type=ElementType.CHECKBOX,
                        label=label,
                        options=options,
                        required=required,
                        selector=selector,
                        context_clues=[f"microsoft_forms_question_{idx}"],
                    ))
                    continue

                # Dropdown
                select_el = await block.query_selector("select, [role='listbox']")
                if select_el:
                    field = await self._element_to_field(select_el, page, override_label=label)
                    if field:
                        field.required = required
                        field.context_clues.append(f"microsoft_forms_question_{idx}")
                        fields.append(field)
                    continue

                # Date
                date_el = await block.query_selector("input[type='date']")
                if date_el:
                    field = await self._element_to_field(date_el, page, override_label=label)
                    if field:
                        field.required = required
                        field.context_clues.append(f"microsoft_forms_question_{idx}")
                        fields.append(field)
                    continue

            except Exception:
                logger.debug("Error extracting Microsoft Forms question %d.", idx, exc_info=True)

        return fields, metadata

    # ------------------------------------------------------------------
    # Element → FormField conversion (generic)
    # ------------------------------------------------------------------

    async def _element_to_field(
        self,
        el: ElementHandle,
        page: Page,
        *,
        override_label: str = "",
    ) -> FormField | None:
        """Convert a DOM element handle into a :class:`FormField`, or ``None``
        if it should be skipped (e.g. hidden with no name)."""
        tag = await el.evaluate("el => el.tagName.toLowerCase()")
        input_type = (await el.get_attribute("type") or "").lower()

        # Skip hidden inputs with no meaningful identity
        if input_type == "hidden":
            name = await el.get_attribute("name") or ""
            if not name:
                return None

        element_type = self._determine_type(tag, input_type, el)
        label = override_label or await self._extract_label(el, page)
        name = await el.get_attribute("name") or ""
        el_id = await el.get_attribute("id") or ""
        placeholder = await el.get_attribute("placeholder") or ""
        required = await self._is_required(el)
        current_value = await self._get_current_value(el, element_type)
        selector = await self._build_selector_for_handle(el)
        context_clues = await self._get_context_clues(el, page)
        field_group = await self._get_field_group(el)
        pattern = await el.get_attribute("pattern") or ""
        autocomplete = await el.get_attribute("autocomplete") or ""
        maxlen_raw = await el.get_attribute("maxlength")
        max_length = int(maxlen_raw) if maxlen_raw and maxlen_raw.isdigit() else None
        options: list[str] = []

        if element_type in (ElementType.SELECT, ElementType.RADIO, ElementType.CHECKBOX):
            options = await self._extract_options(el, page, element_type, tag)

        return FormField(
            element_type=element_type,
            label=label,
            name=name,
            id=el_id,
            placeholder=placeholder,
            options=options,
            required=required,
            current_value=current_value,
            selector=selector,
            context_clues=context_clues,
            field_group=field_group,
            validation_pattern=pattern,
            max_length=max_length,
            autocomplete=autocomplete,
        )

    # ------------------------------------------------------------------
    # Type determination
    # ------------------------------------------------------------------

    @staticmethod
    def _determine_type(tag: str, input_type: str, el: ElementHandle) -> ElementType:
        """Map a tag name + input type to a normalised :class:`ElementType`."""
        if tag == "textarea":
            return ElementType.TEXTAREA
        if tag == "select":
            return ElementType.SELECT

        # ARIA roles for SPA custom widgets
        if tag in ("div", "span"):
            return ElementType.CONTENTEDITABLE  # caller will refine

        type_map: dict[str, ElementType] = {
            "text": ElementType.TEXT,
            "email": ElementType.EMAIL,
            "tel": ElementType.TEL,
            "url": ElementType.URL,
            "number": ElementType.NUMBER,
            "date": ElementType.DATE,
            "datetime-local": ElementType.DATETIME_LOCAL,
            "time": ElementType.TIME,
            "month": ElementType.MONTH,
            "week": ElementType.WEEK,
            "file": ElementType.FILE,
            "hidden": ElementType.HIDDEN,
            "password": ElementType.PASSWORD,
            "color": ElementType.COLOR,
            "range": ElementType.RANGE,
            "search": ElementType.SEARCH,
            "radio": ElementType.RADIO,
            "checkbox": ElementType.CHECKBOX,
        }
        return type_map.get(input_type, ElementType.TEXT)

    # ------------------------------------------------------------------
    # Label extraction (multi-strategy)
    # ------------------------------------------------------------------

    async def _extract_label(self, el: ElementHandle, page: Page) -> str:
        """Try every strategy to find a human-readable label for *el*.

        Strategies (in priority order):
        1. ``<label for="id">``
        2. Wrapping ``<label>``
        3. ``aria-label``
        4. ``aria-labelledby``
        5. ``placeholder``
        6. ``title`` attribute
        7. Nearby text (previous sibling, parent text)
        """
        # 1. <label for="id">
        el_id = await el.get_attribute("id")
        if el_id:
            label_el = await page.query_selector(f'label[for="{el_id}"]')
            if label_el:
                text = (await label_el.inner_text()).strip()
                if text:
                    return text

        # 2. Wrapping <label>
        wrapping_label = await el.evaluate(
            "el => { const lbl = el.closest('label'); return lbl ? lbl.textContent.trim() : ''; }"
        )
        if wrapping_label:
            return self._clean_label(wrapping_label)

        # 3. aria-label
        aria_label = await el.get_attribute("aria-label")
        if aria_label:
            return aria_label.strip()

        # 4. aria-labelledby
        labelled_by = await el.get_attribute("aria-labelledby")
        if labelled_by:
            try:
                text = await page.evaluate(
                    """(ids) => {
                        return ids.split(/\\s+/)
                            .map(id => document.getElementById(id))
                            .filter(Boolean)
                            .map(el => el.textContent.trim())
                            .join(' ');
                    }""",
                    labelled_by,
                )
                if text:
                    return text.strip()
            except Exception:
                pass

        # 5. Placeholder
        placeholder = await el.get_attribute("placeholder")
        if placeholder:
            return placeholder.strip()

        # 6. title attribute
        title = await el.get_attribute("title")
        if title:
            return title.strip()

        # 7. Nearby text (previous sibling text, parent's direct text)
        nearby = await el.evaluate(
            """el => {
                // Previous element sibling
                let prev = el.previousElementSibling;
                if (prev) {
                    let t = prev.textContent.trim();
                    if (t && t.length < 200) return t;
                }
                // Parent's first text node
                let parent = el.parentElement;
                if (parent) {
                    for (const node of parent.childNodes) {
                        if (node.nodeType === 3) {
                            let t = node.textContent.trim();
                            if (t && t.length < 200) return t;
                        }
                    }
                }
                return '';
            }"""
        )
        if nearby:
            return self._clean_label(nearby)

        return ""

    async def _extract_label_generic(self, block: ElementHandle, page: Page) -> str:
        """Extract a label from a generic question block container."""
        # Try heading elements
        for tag in ("h1", "h2", "h3", "h4", "label", "legend", "span", "p"):
            el = await block.query_selector(tag)
            if el:
                text = (await el.inner_text()).strip()
                if text and len(text) < 300:
                    return text
        # Fallback to first line of block text
        text = (await block.inner_text()).strip()
        return text.split("\n")[0][:150] if text else ""

    @staticmethod
    def _clean_label(raw: str) -> str:
        """Strip excess whitespace and truncate very long labels."""
        cleaned = re.sub(r"\s+", " ", raw).strip()
        return cleaned[:200] if len(cleaned) > 200 else cleaned

    # ------------------------------------------------------------------
    # Required detection
    # ------------------------------------------------------------------

    async def _is_required(self, el: ElementHandle) -> bool:
        """Check multiple signals for whether a field is required."""
        try:
            return await el.evaluate(
                """el => {
                    if (el.required) return true;
                    if (el.getAttribute('aria-required') === 'true') return true;
                    if (el.getAttribute('data-required') === 'true') return true;
                    // Check for asterisk in associated label
                    const id = el.id;
                    if (id) {
                        const label = document.querySelector('label[for="' + id + '"]');
                        if (label && /\\*/.test(label.textContent)) return true;
                    }
                    return false;
                }"""
            )
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Current value
    # ------------------------------------------------------------------

    async def _get_current_value(self, el: ElementHandle, element_type: ElementType) -> str:
        """Read the current value from the element."""
        try:
            if element_type in (
                ElementType.CHECKBOX,
                ElementType.RADIO,
            ):
                checked = await el.is_checked()
                return "true" if checked else "false"
            if element_type == ElementType.SELECT:
                return await el.evaluate("el => el.value || ''")
            if element_type == ElementType.CONTENTEDITABLE:
                return await el.evaluate("el => el.textContent || ''")
            # text-like
            return await el.input_value()
        except Exception:
            return ""

    # ------------------------------------------------------------------
    # Options extraction
    # ------------------------------------------------------------------

    async def _extract_options(
        self,
        el: ElementHandle,
        page: Page,
        element_type: ElementType,
        tag: str,
    ) -> list[str]:
        """Extract available options for select/radio/checkbox elements."""
        if tag == "select":
            return await self._extract_select_options(el)

        if element_type == ElementType.RADIO:
            return await self._extract_grouped_options(el, page, "radio")

        if element_type == ElementType.CHECKBOX:
            return await self._extract_grouped_options(el, page, "checkbox")

        # Roles like listbox
        role = await el.get_attribute("role")
        if role == "listbox":
            opts = await el.query_selector_all("[role='option']")
            return await self._extract_options_from_handles(opts)

        return []

    async def _extract_select_options(self, el: ElementHandle) -> list[str]:
        """Get option texts from a ``<select>`` element."""
        try:
            return await el.evaluate(
                """el => Array.from(el.options)
                    .map(o => o.text.trim())
                    .filter(t => t !== '')"""
            )
        except Exception:
            return []

    async def _extract_grouped_options(
        self,
        el: ElementHandle,
        page: Page,
        input_type: str,
    ) -> list[str]:
        """Find all radio/checkbox siblings sharing the same ``name``."""
        name = await el.get_attribute("name")
        if not name:
            return []
        try:
            return await page.evaluate(
                """([name, type]) => {
                    const els = document.querySelectorAll('input[type="' + type + '"][name="' + name + '"]');
                    return Array.from(els).map(el => {
                        // Try associated label
                        if (el.id) {
                            const lbl = document.querySelector('label[for="' + el.id + '"]');
                            if (lbl) return lbl.textContent.trim();
                        }
                        const parent = el.closest('label');
                        if (parent) return parent.textContent.trim();
                        return el.value || '';
                    }).filter(Boolean);
                }""",
                [name, input_type],
            )
        except Exception:
            return []

    async def _extract_options_from_handles(
        self,
        handles: list[ElementHandle],
        *,
        use_label_sibling: bool = False,
    ) -> list[str]:
        """Get text from a list of element handles (radio/checkbox options)."""
        options: list[str] = []
        for h in handles:
            try:
                text = await h.evaluate(
                    """el => {
                        // aria-label
                        let t = el.getAttribute('aria-label');
                        if (t) return t.trim();
                        // data-value
                        t = el.getAttribute('data-value');
                        if (t) return t.trim();
                        // inner text
                        t = el.textContent;
                        if (t && t.trim()) return t.trim();
                        // value attribute
                        t = el.getAttribute('value');
                        if (t) return t.trim();
                        // next sibling text
                        let sib = el.nextSibling;
                        if (sib && sib.nodeType === 3) return sib.textContent.trim();
                        let sibEl = el.nextElementSibling;
                        if (sibEl) return sibEl.textContent.trim();
                        return '';
                    }"""
                )
                if text:
                    options.append(text[:200])
            except Exception:
                continue
        return options

    # ------------------------------------------------------------------
    # Context clues
    # ------------------------------------------------------------------

    async def _get_context_clues(self, el: ElementHandle, page: Page) -> list[str]:
        """Gather surrounding text to help the LLM disambiguate fields."""
        clues: list[str] = []
        try:
            raw = await el.evaluate(
                """el => {
                    const clues = [];
                    // aria-describedby
                    const descId = el.getAttribute('aria-describedby');
                    if (descId) {
                        const desc = document.getElementById(descId);
                        if (desc) clues.push(desc.textContent.trim());
                    }
                    // Fieldset legend
                    const fs = el.closest('fieldset');
                    if (fs) {
                        const leg = fs.querySelector('legend');
                        if (leg) clues.push('fieldset: ' + leg.textContent.trim());
                    }
                    // Section heading
                    const section = el.closest('section, [role="group"]');
                    if (section) {
                        const h = section.querySelector('h1,h2,h3,h4,h5,h6');
                        if (h) clues.push('section: ' + h.textContent.trim());
                    }
                    // data-* attributes
                    for (const attr of el.attributes) {
                        if (attr.name.startsWith('data-') && attr.value &&
                            attr.name !== 'data-reactid') {
                            clues.push(attr.name + '=' + attr.value);
                        }
                    }
                    return clues;
                }"""
            )
            clues.extend(raw)
        except Exception:
            pass
        return clues[:10]  # cap

    # ------------------------------------------------------------------
    # Field group (fieldset / section)
    # ------------------------------------------------------------------

    async def _get_field_group(self, el: ElementHandle) -> str:
        """Find the fieldset legend or section heading that groups this field."""
        try:
            return await el.evaluate(
                """el => {
                    const fs = el.closest('fieldset');
                    if (fs) {
                        const leg = fs.querySelector('legend');
                        if (leg) return leg.textContent.trim();
                    }
                    return '';
                }"""
            )
        except Exception:
            return ""

    # ------------------------------------------------------------------
    # Selector building
    # ------------------------------------------------------------------

    async def _build_selector_for_handle(self, el: ElementHandle) -> str:
        """Build the most robust CSS selector for a given element handle.

        Priority: id → name → aria-label → data-qa → unique class path → nth-child path.
        """
        try:
            return await el.evaluate(
                """el => {
                    // 1. id
                    if (el.id) return '#' + CSS.escape(el.id);

                    const tag = el.tagName.toLowerCase();

                    // 2. name
                    const name = el.getAttribute('name');
                    if (name) {
                        const sel = tag + '[name="' + name.replace(/"/g, '\\\\"') + '"]';
                        if (document.querySelectorAll(sel).length === 1) return sel;
                    }

                    // 3. aria-label
                    const ariaLabel = el.getAttribute('aria-label');
                    if (ariaLabel) {
                        const sel = tag + '[aria-label="' + ariaLabel.replace(/"/g, '\\\\"') + '"]';
                        if (document.querySelectorAll(sel).length === 1) return sel;
                    }

                    // 4. data-qa
                    const qa = el.getAttribute('data-qa');
                    if (qa) {
                        const sel = '[data-qa="' + qa.replace(/"/g, '\\\\"') + '"]';
                        if (document.querySelectorAll(sel).length === 1) return sel;
                    }

                    // 5. placeholder
                    const ph = el.getAttribute('placeholder');
                    if (ph) {
                        const sel = tag + '[placeholder="' + ph.replace(/"/g, '\\\\"') + '"]';
                        if (document.querySelectorAll(sel).length === 1) return sel;
                    }

                    // 6. Fallback: build a path with nth-child
                    const parts = [];
                    let cur = el;
                    while (cur && cur !== document.body && parts.length < 5) {
                        let seg = cur.tagName.toLowerCase();
                        if (cur.id) {
                            parts.unshift('#' + CSS.escape(cur.id));
                            break;
                        }
                        const parent = cur.parentElement;
                        if (parent) {
                            const siblings = Array.from(parent.children).filter(
                                c => c.tagName === cur.tagName);
                            if (siblings.length > 1) {
                                const idx = siblings.indexOf(cur) + 1;
                                seg += ':nth-of-type(' + idx + ')';
                            }
                        }
                        parts.unshift(seg);
                        cur = parent;
                    }
                    return parts.join(' > ');
                }"""
            )
        except Exception:
            logger.debug("Selector building failed — returning empty.", exc_info=True)
            return ""

    # ------------------------------------------------------------------
    # Form title (generic)
    # ------------------------------------------------------------------

    async def _find_form_title(self, page: Page) -> str:
        """Try to find a title / heading for the page form."""
        for sel in ("h1", "h2", "[role='heading']", "legend", "title"):
            el = await page.query_selector(sel)
            if el:
                text = (await el.inner_text()).strip()
                if text and len(text) < 300:
                    return text
        return await page.title()

    # ------------------------------------------------------------------
    # De-duplication
    # ------------------------------------------------------------------

    @staticmethod
    def _deduplicate(fields: list[FormField]) -> list[FormField]:
        """Remove duplicate fields based on selector identity."""
        seen: set[str] = set()
        unique: list[FormField] = []
        for f in fields:
            key = f.selector or f"{f.name}|{f.id}|{f.label}"
            if key and key in seen:
                continue
            seen.add(key)
            unique.append(f)
        return unique

    # ------------------------------------------------------------------
    # Input type helper
    # ------------------------------------------------------------------

    @staticmethod
    def _map_input_type(raw: str) -> ElementType:
        """Map a raw HTML input type string to an ElementType enum."""
        mapping: dict[str, ElementType] = {
            "text": ElementType.TEXT,
            "email": ElementType.EMAIL,
            "tel": ElementType.TEL,
            "url": ElementType.URL,
            "number": ElementType.NUMBER,
            "date": ElementType.DATE,
            "datetime-local": ElementType.DATETIME_LOCAL,
            "time": ElementType.TIME,
            "month": ElementType.MONTH,
            "week": ElementType.WEEK,
            "file": ElementType.FILE,
            "hidden": ElementType.HIDDEN,
            "password": ElementType.PASSWORD,
            "color": ElementType.COLOR,
            "range": ElementType.RANGE,
            "search": ElementType.SEARCH,
            "radio": ElementType.RADIO,
            "checkbox": ElementType.CHECKBOX,
        }
        return mapping.get(raw.lower(), ElementType.TEXT)
