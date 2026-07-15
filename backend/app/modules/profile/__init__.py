"""
Profile Module — POMpil Personal Agent.

Manages the single-user profile with all personal, professional,
educational, and preference data.
"""

from app.modules.profile.manager import ProfileManager
from app.modules.profile.models import UserProfile
from app.modules.profile.schemas import (
    ProfileCreate,
    ProfileField,
    ProfileResponse,
    ProfileUpdate,
)

__all__ = [
    "ProfileManager",
    "UserProfile",
    "ProfileCreate",
    "ProfileUpdate",
    "ProfileResponse",
    "ProfileField",
]
