from datetime import UTC, datetime

from beanie import Document, Indexed
from pydantic import EmailStr, Field


class User(Document):
    """User account model."""

    email: Indexed(EmailStr, unique=True)
    username: Indexed(str, unique=True) | None = None
    is_admin: bool = False
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime | None = None
    last_login: datetime | None = None

    class Settings:
        name = "users"
        use_state_management = True


class Session(Document):
    """User session for cookie-based authentication."""

    token: Indexed(str, unique=True)
    user_id: Indexed(str)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: Indexed(datetime)  # Indexed for expiry queries

    class Settings:
        name = "sessions"
        indexes = [
            # Compound index for efficient token + expiry lookup
            # Optimizes: Session.find_one(token=X, expires_at > now)
            [("token", 1), ("expires_at", 1)],
        ]


class MagicLinkToken(Document):
    """Single-use magic link token record."""

    token_hash: Indexed(str, unique=True)  # SHA-256 hash of token
    email: Indexed(str)
    expires_at: datetime
    used_at: datetime | None = None

    class Settings:
        name = "magic_link_tokens"
