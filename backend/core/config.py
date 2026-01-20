from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from loguru import logger
from pydantic import Field, computed_field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load .env file from project root
_env_path = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(_env_path)


class Settings(BaseSettings):
    """Application settings with environment variable support."""

    # MongoDB Configuration
    mongodb_url: str = "mongodb://localhost:27027/app_db"
    mongodb_max_pool_size: int = 50
    mongodb_min_pool_size: int = 10
    mongodb_max_idle_time_ms: int = 30000

    # Application Settings
    app_name: str = "Backend API"
    debug: bool = False

    # Rate Limiting Configuration
    rate_limit_default: str = "100/minute"
    rate_limit_headers_enabled: bool = True

    # Auth Configuration
    secret_key: str  # Required - no default for security
    frontend_url: str = "http://localhost:3000"
    magic_link_expiry_seconds: int = 900  # 15 minutes
    session_expiry_days: int = 7  # Idle timeout - extended on activity
    session_refresh_threshold_days: int = (
        3  # Extend session when less than this remaining
    )
    session_absolute_max_days: int = (
        30  # Force re-login after this, regardless of activity
    )
    admin_email: str | None = None  # First user with this email becomes admin
    allow_self_registration: bool = (
        True  # Allow users to create accounts via magic links
    )

    # Email Configuration
    resend_api_key: str | None = None
    email_from: str = "noreply@example.com"

    # Email Provider Selection
    email_provider: str = "auto"  # "auto", "resend", "smtp", "console"

    # SMTP Configuration (for iCloud or other SMTP servers)
    smtp_hostname: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = False  # Direct TLS (port 465)
    smtp_start_tls: bool = True  # STARTTLS (port 587)

    # Telegram Configuration
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None  # Default chat for send_message()
    telegram_provider: str = "auto"  # "auto", "bot", "console"

    # GlitchTip/Sentry Configuration
    sentry_dsn: str | None = None  # Set via SENTRY_DSN env var
    sentry_environment: str = "development"  # production, staging, development
    sentry_traces_sample_rate: float = 0.1  # 10% of transactions
    sentry_send_pii: bool = True  # Include user email in error context

    # OpenAI Configuration
    openai_api_key: str | None = None  # Required for chat
    openai_model: str = "gpt-4o"
    embedding_model: str = "text-embedding-3-small"

    # Meilisearch Configuration
    meilisearch_url: str = "http://localhost:7700"
    meilisearch_master_key: str | None = None  # Required in production

    # Chat Configuration
    chat_rate_limit: str = "30/minute"

    # RAG (Retrieval Augmented Generation) Configuration
    # Controls how many documents and how much content to retrieve for context
    rag_document_limit: int = Field(
        default=5, ge=1, le=20, description="Max documents to retrieve for RAG"
    )
    rag_max_chars: int = Field(
        default=10000,
        ge=1000,
        le=50000,
        description="Max total characters across all results",
    )
    rag_max_content_per_doc: int = Field(
        default=2500, ge=500, le=10000, description="Max characters per document"
    )

    # Conversation summarization settings (research-backed: Mem0, LlamaIndex)
    # Automatically compresses old messages in long conversations for efficiency
    #
    # How it works:
    # - When total messages > chat_summarization_trigger (20):
    #   → Summarize old messages (all except last 10)
    #   → Keep last chat_recent_messages_keep (10) verbatim
    #   → Save summary to DB (no re-summarization needed)
    #   → LLM receives: [summary] + [recent 10 messages]
    #
    # Example with 31 messages:
    #   → Summary covers messages 1-21
    #   → Messages 22-31 kept verbatim (last 10)
    #   → Result: 70% token reduction, same quality
    #
    # Research: 10-message recency window shows 26% accuracy improvement
    # Source: Mem0 (arxiv.org/abs/2504.19413)
    chat_summarization_trigger: int = 20  # Summarize when messages > this
    chat_recent_messages_keep: int = (
        10  # Always keep this many recent messages verbatim
    )

    model_config = SettingsConfigDict(
        case_sensitive=False,
    )

    @field_validator("rate_limit_default")
    @classmethod
    def validate_rate_limit_format(cls, v: str) -> str:
        """Validate rate limit string format: <number>/<unit>.

        Args:
            v: The rate limit string to validate

        Returns:
            The validated rate limit string

        Raises:
            ValueError: If format is invalid
        """
        import re

        pattern = r"^\d+/(second|minute|hour|day)$"
        if not re.match(pattern, v):
            msg = (
                f"Invalid rate limit format: '{v}'. "
                "Expected format: <number>/<unit> where unit is second|minute|hour|day"
            )
            raise ValueError(msg)
        return v

    @field_validator("frontend_url")
    @classmethod
    def validate_frontend_url(cls, v: str) -> str:
        """Validate frontend URL is properly formatted to prevent open redirects.

        Args:
            v: The frontend URL to validate

        Returns:
            The validated frontend URL with trailing slash removed

        Raises:
            ValueError: If URL format is invalid
        """
        from urllib.parse import urlparse

        parsed = urlparse(v)

        # Ensure scheme is http or https
        if parsed.scheme not in ("http", "https"):
            msg = "frontend_url must use http or https scheme"
            raise ValueError(msg)

        # Ensure netloc (domain) is present
        if not parsed.netloc:
            msg = "frontend_url must include a domain"
            raise ValueError(msg)

        # Remove trailing slash for consistency
        return v.rstrip("/")

    @model_validator(mode="after")
    def validate_smtp_configuration(self) -> "Settings":
        """Validate SMTP configuration completeness."""
        if self.email_provider.lower() == "smtp":
            if not self.smtp_password:
                logger.warning(
                    "SMTP_PASSWORD not set - SMTP authentication will likely fail. "
                    "Set SMTP_PASSWORD in your .env file."
                )
            if not self.smtp_hostname or not self.smtp_username:
                logger.error(
                    "SMTP provider selected but SMTP_HOSTNAME or SMTP_USERNAME missing. "
                    "Email sending will fail."
                )
        return self

    @model_validator(mode="after")
    def validate_telegram_configuration(self) -> "Settings":
        """Validate Telegram configuration completeness."""
        if self.telegram_provider.lower() == "bot":
            if not self.telegram_bot_token:
                logger.error(
                    "Telegram Bot provider selected but TELEGRAM_BOT_TOKEN missing. "
                    "Create a bot via @BotFather and set the token."
                )
            if not self.telegram_chat_id:
                logger.warning(
                    "TELEGRAM_CHAT_ID not set. You'll need to pass chat_id explicitly."
                )
        return self

    @computed_field
    @property
    def mongo_database(self) -> str:
        """Extract database name from MongoDB URL."""
        # Parse database name from URL path component
        # Format: mongodb://user:pass@host:port/database_name
        url_parts = self.mongodb_url.split("/")
        if len(url_parts) > 3:
            # Remove query parameters if present
            db_name = url_parts[-1].split("?")[0]
            return db_name if db_name else "app_db"
        return "app_db"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
