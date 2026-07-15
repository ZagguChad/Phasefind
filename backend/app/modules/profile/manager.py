"""
ProfileManager — core logic for the Profile module.

Manages the single-user profile stored in SQLite.  JSON-typed columns
(skills, projects, etc.) are transparently serialised/deserialised.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.profile.models import UserProfile
from app.modules.profile.schemas import (
    ProfileCreate,
    ProfileResponse,
    ProfileUpdate,
)

logger = logging.getLogger(__name__)

# Columns that must NOT be set via generic update helpers.
_READONLY_FIELDS: frozenset[str] = frozenset({"id", "created_at", "updated_at"})


class ProfileManager:
    """Manages the single-user profile lifecycle.

    There is only one user in POMpil.  All write methods either create or
    update the sole ``UserProfile`` row.
    """

    # ── Helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _serialise_json_fields(data: dict[str, Any]) -> dict[str, Any]:
        """Convert Python lists/dicts to JSON strings for TEXT columns."""
        out: dict[str, Any] = {}
        for key, value in data.items():
            if key in UserProfile.JSON_FIELDS and value is not None:
                out[key] = json.dumps(value, default=str)
            else:
                out[key] = value
        return out

    @staticmethod
    def _deserialise_json_fields(profile: UserProfile) -> dict[str, Any]:
        """Build a plain dict from a ``UserProfile`` row, parsing JSON columns."""
        result: dict[str, Any] = {}
        for col in UserProfile.__table__.columns:
            raw = getattr(profile, col.name, None)
            if col.name in UserProfile.JSON_FIELDS and raw is not None:
                try:
                    result[col.name] = json.loads(raw)
                except (json.JSONDecodeError, TypeError):
                    logger.warning(
                        "Failed to parse JSON for column %s", col.name
                    )
                    result[col.name] = raw
            else:
                result[col.name] = raw
        return result

    async def _get_profile_row(
        self, db: AsyncSession
    ) -> UserProfile | None:
        """Return the single profile row, or ``None``."""
        stmt = select(UserProfile).limit(1)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    # ── Public API ───────────────────────────────────────────────────────

    async def create_profile(
        self,
        db: AsyncSession,
        data: ProfileCreate,
    ) -> ProfileResponse:
        """Create the user profile, or update it if one already exists.

        Args:
            db:   Active async database session.
            data: Profile data from the setup wizard.

        Returns:
            A fully populated ``ProfileResponse``.
        """
        existing = await self._get_profile_row(db)

        raw = data.model_dump(exclude_unset=True)
        stored = self._serialise_json_fields(raw)

        if existing is not None:
            for field, value in stored.items():
                if field not in _READONLY_FIELDS and hasattr(existing, field):
                    setattr(existing, field, value)
            await db.commit()
            await db.refresh(existing)
            logger.info("Updated existing profile %s", existing.id)
            return ProfileResponse(**self._deserialise_json_fields(existing))

        profile = UserProfile(**stored)
        db.add(profile)
        await db.commit()
        await db.refresh(profile)
        logger.info("Created new profile %s", profile.id)
        return ProfileResponse(**self._deserialise_json_fields(profile))

    async def get_profile(self, db: AsyncSession) -> ProfileResponse | None:
        """Return the full user profile, or ``None`` if not yet created."""
        profile = await self._get_profile_row(db)
        if profile is None:
            return None
        return ProfileResponse(**self._deserialise_json_fields(profile))

    async def update_field(
        self,
        db: AsyncSession,
        *,
        field_name: str,
        value: Any,
    ) -> ProfileResponse | None:
        """Update a single profile field.

        Args:
            db:         Active async database session.
            field_name: Column name to update.
            value:      New value.

        Returns:
            The updated ``ProfileResponse``, or ``None`` if no profile exists.

        Raises:
            ValueError: If ``field_name`` is read-only or does not exist.
        """
        if field_name in _READONLY_FIELDS:
            raise ValueError(f"Field '{field_name}' is read-only.")

        profile = await self._get_profile_row(db)
        if profile is None:
            return None

        if not hasattr(profile, field_name):
            raise ValueError(f"Unknown profile field: '{field_name}'.")

        # Serialise if it's a JSON field
        if field_name in UserProfile.JSON_FIELDS and value is not None:
            value = json.dumps(value, default=str)

        setattr(profile, field_name, value)
        await db.commit()
        await db.refresh(profile)
        logger.info("Updated profile field '%s'", field_name)
        return ProfileResponse(**self._deserialise_json_fields(profile))

    async def bulk_update(
        self,
        db: AsyncSession,
        data: ProfileUpdate,
    ) -> ProfileResponse | None:
        """Update multiple profile fields at once.

        Only fields explicitly set in ``data`` are applied.

        Returns:
            The updated ``ProfileResponse``, or ``None`` if no profile exists.
        """
        profile = await self._get_profile_row(db)
        if profile is None:
            return None

        raw = data.model_dump(exclude_unset=True)
        stored = self._serialise_json_fields(raw)

        for field, value in stored.items():
            if field not in _READONLY_FIELDS and hasattr(profile, field):
                setattr(profile, field, value)

        await db.commit()
        await db.refresh(profile)
        logger.info("Bulk-updated %d profile fields", len(stored))
        return ProfileResponse(**self._deserialise_json_fields(profile))

    async def export_profile(self, db: AsyncSession) -> dict[str, Any]:
        """Export the full profile as a plain dictionary.

        Returns:
            A JSON-serialisable dict of all profile fields, or an empty dict
            if no profile exists.
        """
        profile = await self._get_profile_row(db)
        if profile is None:
            return {}
        data = self._deserialise_json_fields(profile)
        # Drop internal fields from the export
        for key in ("id", "created_at", "updated_at"):
            data.pop(key, None)
        return data

    async def import_profile(
        self,
        db: AsyncSession,
        data: dict[str, Any],
    ) -> ProfileResponse:
        """Import a profile from a dict (e.g. from a JSON export).

        Existing profile is overwritten with supplied fields.

        Args:
            db:   Active async database session.
            data: Full or partial profile dict.

        Returns:
            The resulting ``ProfileResponse``.
        """
        # Filter out readonly fields
        filtered = {
            k: v for k, v in data.items() if k not in _READONLY_FIELDS
        }
        create_data = ProfileCreate(**filtered)
        return await self.create_profile(db, create_data)

    async def get_field(
        self,
        db: AsyncSession,
        field_name: str,
    ) -> Any:
        """Return the value of a single profile field.

        Returns:
            The field value (JSON-parsed if applicable), or ``None``.

        Raises:
            ValueError: If the field does not exist on the model.
        """
        profile = await self._get_profile_row(db)
        if profile is None:
            return None

        if not hasattr(profile, field_name):
            raise ValueError(f"Unknown profile field: '{field_name}'.")

        raw = getattr(profile, field_name)
        if field_name in UserProfile.JSON_FIELDS and raw is not None:
            try:
                return json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                return raw
        return raw

    async def search_profile(
        self,
        db: AsyncSession,
        query: str,
    ) -> dict[str, Any]:
        """Return profile fields whose values are relevant to *query*.

        Performs a simple case-insensitive substring match across all
        non-null profile columns.  For truly semantic search, the caller
        should embed the profile into ChromaDB (done by MemoryEngine when
        profile data is also stored as memories).

        Args:
            db:    Active async database session.
            query: Search string.

        Returns:
            A dict of ``{field_name: value}`` for matching fields.
        """
        profile = await self._get_profile_row(db)
        if profile is None:
            return {}

        data = self._deserialise_json_fields(profile)
        query_lower = query.lower()
        matches: dict[str, Any] = {}

        for key, value in data.items():
            if key in _READONLY_FIELDS or key == "id":
                continue
            if value is None:
                continue
            str_value = json.dumps(value) if isinstance(value, (list, dict)) else str(value)
            if query_lower in str_value.lower():
                matches[key] = value

        return matches
