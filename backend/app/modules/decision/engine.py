"""
DecisionEngine — core reasoning engine for POMpil.
==================================================

Decides how to resolve form fields using user profile data, vector memories,
knowledge base records, and local LLM generation.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.llm_client import get_llm_client
from app.modules.browser.schemas import FormField, ElementType
from app.modules.decision.schemas import AnswerResult, FieldResolution, ResolutionStrategy
from app.modules.memory.engine import MemoryEngine
from app.modules.profile.manager import ProfileManager
from app.modules.knowledge.base import KnowledgeBase
from app.modules.files.manager import FileManager

logger = logging.getLogger(__name__)


class DecisionEngine:
    """Intelligently resolves form fields by querying profile, memories, and LLM."""

    def __init__(self) -> None:
        self.profile_manager = ProfileManager()
        self.memory_engine = MemoryEngine()
        self.kb = KnowledgeBase()
        self.file_manager = FileManager()
        self.llm = get_llm_client()

    async def resolve(
        self,
        db: AsyncSession,
        field: FormField,
        context: Optional[Dict[str, Any]] = None
    ) -> AnswerResult:
        """Resolve an answer for a single form field using the strategy chain."""
        label_lower = field.label.lower().strip()
        name_lower = field.name.lower().strip()
        placeholder_lower = field.placeholder.lower().strip()

        # Combine text cues for matching
        cue_text = f"Label: {field.label} | Name: {field.name} | Placeholder: {field.placeholder}"
        logger.info("Resolving field: %r (%s)", field.label or field.name, field.element_type)

        # ── Strategy 1: Profile Direct Lookup ──
        profile_field, direct_val = await self._profile_lookup(db, label_lower, name_lower, placeholder_lower)
        if direct_val is not None:
            formatted_val = self._format_profile_value(profile_field, direct_val)
            if formatted_val:
                logger.info("Strategy direct profile lookup succeeded for: %s", profile_field)
                return AnswerResult(
                    answer=formatted_val,
                    confidence=1.0,
                    source="profile",
                    strategy=ResolutionStrategy.PROFILE_LOOKUP,
                    reasoning=f"Mapped direct match from profile field: {profile_field}",
                    needs_review=False
                )

        # ── Strategy 2: File Upload matching ──
        if field.element_type == ElementType.FILE:
            file_record = await self.file_manager.select_file_for_upload(db, field.label or field.name)
            if file_record:
                logger.info("Strategy file upload matched: %s", file_record.path)
                return AnswerResult(
                    answer=file_record.path,
                    confidence=0.95,
                    source="files",
                    strategy=ResolutionStrategy.PROFILE_LOOKUP,
                    reasoning=f"Selected registered file for upload: {file_record.filename}",
                    needs_review=False
                )

        # ── Strategy 3: Checkbox / Radio Choice Matching ──
        if field.element_type in (ElementType.CHECKBOX, ElementType.RADIO, ElementType.SELECT):
            choice_res = await self._resolve_choices(db, field)
            if choice_res:
                return choice_res

        # ── Strategy 4: Knowledge Base Lookup ──
        kb_results = await self.kb.search(db, query=cue_text, n_results=1)
        if kb_results and kb_results[0].confidence > 0.85:
            match = kb_results[0]
            logger.info("Strategy Knowledge Base match succeeded with confidence %f", match.confidence)
            return AnswerResult(
                answer=match.answer,
                confidence=match.confidence,
                source="knowledge_base",
                strategy=ResolutionStrategy.KNOWLEDGE_BASE,
                reasoning=f"Matched prior similar question: {match.question}",
                needs_review=False
            )

        # ── Strategy 5: Semantic Memory Search ──
        mem_results = await self.memory_engine.recall(db, query=cue_text, n_results=3)
        if mem_results and mem_results[0].confidence > 0.85:
            match = mem_results[0]
            logger.info("Strategy Semantic Memory match succeeded with confidence %f", match.confidence)
            return AnswerResult(
                answer=match.value,
                confidence=match.confidence,
                source="memory_semantic",
                strategy=ResolutionStrategy.SEMANTIC_MATCH,
                reasoning=f"Found semantically similar memory: {match.key}",
                needs_review=False
            )

        # ── Strategy 6: LLM Reasoning / Generation ──
        # Gather context from user profile and memories
        profile_data = await self.profile_manager.export_profile(db)
        memories_context = "\n".join(
            [f"- {m.key}: {m.value}" for m in mem_results[:3]]
        ) if mem_results else ""
        
        # Also append relevant profile attributes to context
        profile_summary = self._build_profile_summary(profile_data)
        full_context = f"UserProfile:\n{profile_summary}\n\nRelevant Memories:\n{memories_context}"

        prompt = (
            f"Generate a professional, accurate, and concise answer for the following form field:\n"
            f"Field Label: {field.label}\n"
            f"Field Type: {field.element_type}\n"
            f"Field Placeholder: {field.placeholder}\n"
            f"Field Options: {field.options}\n\n"
            f"Use the UserProfile and memories provided below to formulate the answer. Do not exaggerate or make up facts. "
            f"For yes/no fields, reply with Yes/No based on context. For short texts, reply with a single value."
        )

        try:
            generated_answer = await self.llm.generate_answer(
                question=prompt,
                memory_context=full_context
            )
            # Clean up the output (strip brackets or thinking tags if present)
            clean_answer = generated_answer.strip().replace("<answer>", "").replace("</answer>", "").strip()
            
            # Check if confidence threshold is met
            settings = get_settings()
            confidence = 0.70  # LLM default confidence

            logger.info("Strategy LLM Answer Generation succeeded: %r", clean_answer)
            return AnswerResult(
                answer=clean_answer,
                confidence=confidence,
                source="llm_generated",
                strategy=ResolutionStrategy.LLM_GENERATION,
                reasoning="Generated using local LLM based on user profile and memory context.",
                needs_review=confidence < settings.confidence_threshold
            )
        except Exception as exc:
            logger.error("LLM Generation failed during resolve: %s", exc)

        # ── Strategy 7: Fallback to Ask User ──
        logger.warning("All strategies failed. Falling back to User Input.")
        return AnswerResult(
            answer="",
            confidence=0.0,
            source="user_input",
            strategy=ResolutionStrategy.USER_INPUT,
            reasoning="No match found in profile, memories, or templates. User input required.",
            needs_review=True
        )

    async def resolve_multiple(
        self,
        db: AsyncSession,
        fields: List[FormField],
        context: Optional[Dict[str, Any]] = None
    ) -> List[FieldResolution]:
        """Resolve a batch of fields sequentially."""
        resolutions = []
        for field in fields:
            res = await self.resolve(db, field, context)
            resolutions.append(FieldResolution(field=field, result=res))
        return resolutions

    # ── Private matching helpers ──────────────────────────────────────────

    async def _profile_lookup(
        self, db: AsyncSession, label: str, name: str, placeholder: str
    ) -> Tuple[Optional[str], Any]:
        """Map text cues to UserProfile field names."""
        
        # 60+ label matching dictionary
        mappings = {
            "name": ["name", "full name", "fname", "lname", "first name", "last name", "candidate name", "your name"],
            "email": ["email", "email address", "email id", "mail"],
            "phone": ["phone", "mobile", "contact", "phone number", "mobile number", "telephone", "phone no", "mobile no"],
            "address": ["address", "street", "house", "location", "residential address", "postal address", "permanent address"],
            "city": ["city", "town"],
            "state": ["state", "province", "region"],
            "country": ["country", "nationality"],
            "zip_code": ["zip", "postal code", "zip code", "pin", "pincode", "pin code"],
            "linkedin": ["linkedin", "linkedin url", "linkedin profile", "linkedin link"],
            "github": ["github", "github url", "github profile", "github link"],
            "portfolio_url": ["portfolio", "portfolio url", "website", "personal website", "blog", "portfolio link"],
            "gender": ["gender", "sex"],
            "age": ["age"],
            "date_of_birth": ["dob", "date of birth", "birthdate", "birth date", "born on"],
            "college_name": ["college", "university", "school", "institute", "institution", "college name", "university name"],
            "degree": ["degree", "qualification", "course", "program", "undergrad", "postgrad"],
            "branch": ["branch", "major", "department", "field of study", "stream", "specialisation"],
            "cgpa": ["cgpa", "gpa", "percentage", "marks", "grade", "gpa/cgpa"],
            "graduation_year": ["graduation year", "grad year", "passing year", "year of passing", "year passed"],
            "enrollment_number": ["enrollment", "enrollment number", "roll number", "roll no", "registration number", "reg no"],
            "skills": ["skills", "technical skills", "key skills", "core skills"],
            "coding_languages": ["languages", "coding languages", "programming languages"]
        }

        # Check exact matches first, then fuzzy substrings
        for field, keywords in mappings.items():
            for kw in keywords:
                if label == kw or name == kw or placeholder == kw:
                    val = await self.profile_manager.get_field(db, field)
                    if val is not None:
                        return field, val

        # Substring searches
        for field, keywords in mappings.items():
            for kw in keywords:
                if kw in label or kw in name or kw in placeholder:
                    val = await self.profile_manager.get_field(db, field)
                    if val is not None:
                        return field, val

        return None, None

    def _format_profile_value(self, field: str, value: Any) -> str:
        """Format raw profile fields (e.g. lists of skills) to plain strings."""
        if value is None:
            return ""
        if isinstance(value, list):
            # If it's a list of strings (e.g. skills)
            if all(isinstance(x, str) for x in value):
                return ", ".join(value)
            # If it's a list of dicts (e.g. projects, internships)
            return json.dumps(value, indent=2)
        if isinstance(value, dict):
            return ", ".join(f"{k}: {v}" for k, v in value.items())
        return str(value)

    async def _resolve_choices(self, db: AsyncSession, field: FormField) -> Optional[AnswerResult]:
        """Resolves Multiple Choice (Radio / Dropdown / Checkbox) fields."""
        if not field.options:
            return None

        # Look in profile for preferred responses or exact fits
        profile_data = await self.profile_manager.export_profile(db)
        pref_resp = profile_data.get("preferred_responses") or {}

        # Look for field label match in preferred responses
        for key, val in pref_resp.items():
            if key.lower() in field.label.lower():
                # Find matching option
                for opt in field.options:
                    if val.lower() in opt.lower() or opt.lower() in val.lower():
                        return AnswerResult(
                            answer=opt,
                            confidence=0.95,
                            source="profile",
                            strategy=ResolutionStrategy.PROFILE_LOOKUP,
                            reasoning=f"Matched preferred response for {key}: {val}",
                            needs_review=False
                        )

        # Yes/No checkbox or radio question
        if all(opt.lower() in ("yes", "no", "true", "false") for opt in field.options):
            # Check semantic memory for answer
            mem_results = await self.memory_engine.recall(db, query=field.label, n_results=3)
            if mem_results:
                # Ask LLM to determine if memories imply Yes or No
                prompt = (
                    f"Given these memories:\n"
                    + "\n".join([f"- {m.value}" for m in mem_results])
                    + f"\n\nDoes this imply 'Yes' or 'No' to the question: '{field.label}'?\n"
                    f"Respond with EXACTLY 'Yes' or 'No'."
                )
                try:
                    ans = await self.llm.chat(
                        messages=[{"role": "user", "content": prompt}],
                        enable_thinking=False,
                        temperature=0.1
                    )
                    ans_clean = ans.strip().strip(".").strip().lower()
                    if ans_clean in ("yes", "no"):
                        # Find matching option
                        matched_opt = next((o for o in field.options if o.lower() == ans_clean), field.options[0])
                        return AnswerResult(
                            answer=matched_opt,
                            confidence=0.85,
                            source="llm_generated",
                            strategy=ResolutionStrategy.LLM_GENERATION,
                            reasoning=f"LLM inferred Yes/No choice based on memories.",
                            needs_review=False
                        )
                except Exception:
                    pass

        # Check options against semantic search
        for opt in field.options:
            # Query combined label + option
            query = f"{field.label} - {opt}"
            mem_res = await self.memory_engine.recall(db, query=query, n_results=1)
            if mem_res and mem_res[0].confidence > 0.88:
                return AnswerResult(
                    answer=opt,
                    confidence=mem_res[0].confidence,
                    source="memory_semantic",
                    strategy=ResolutionStrategy.SEMANTIC_MATCH,
                    reasoning=f"Matched option '{opt}' semantically to memory: {mem_res[0].key}",
                    needs_review=False
                )

        return None

    def _build_profile_summary(self, profile: Dict[str, Any]) -> str:
        """Create a compact text summary of profile fields for LLM context."""
        summary = []
        for k, v in profile.items():
            if v is not None and v != "" and v != [] and v != {}:
                summary.append(f"{k}: {v}")
        return "\n".join(summary)
