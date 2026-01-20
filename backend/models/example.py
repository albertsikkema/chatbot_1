from datetime import UTC, datetime

from beanie import Document, Indexed
from pydantic import Field


class ExampleDocument(Document):
    """Example Beanie document model demonstrating common patterns."""

    name: Indexed(str)
    description: str | None = None
    value: float = Field(default=0.0, ge=0)
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime | None = None

    class Settings:
        name = "examples"
        use_state_management = True
