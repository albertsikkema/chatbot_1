import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from loguru import logger
from pymongo import ReturnDocument

from core.config import settings
from models.user import MagicLinkToken, Session, User

# Serializer for magic link tokens
_serializer = URLSafeTimedSerializer(settings.secret_key)


def create_magic_token(email: str) -> str:
    """Generate a magic link token for the given email."""
    return _serializer.dumps(email, salt="magic-link")


def verify_magic_token(token: str) -> str | None:
    """
    Verify a magic link token and return the email if valid.
    Returns None if token is invalid or expired.
    """
    try:
        return _serializer.loads(
            token,
            salt="magic-link",
            max_age=settings.magic_link_expiry_seconds,
        )
    except (BadSignature, SignatureExpired):
        return None


def hash_token(token: str) -> str:
    """Create SHA-256 hash of token for storage."""
    return hashlib.sha256(token.encode()).hexdigest()


async def record_magic_token(token: str, email: str) -> MagicLinkToken:
    """Record a magic token for single-use enforcement."""
    record = MagicLinkToken(
        token_hash=hash_token(token),
        email=email,
        expires_at=datetime.now(UTC)
        + timedelta(seconds=settings.magic_link_expiry_seconds),
    )
    await record.insert()
    return record


async def consume_magic_token(token: str) -> bool:
    """
    Mark a magic token as used atomically. Returns True if token was valid and unused.

    Uses MongoDB's find_one_and_update to prevent race conditions where
    multiple parallel requests could use the same token.
    """
    token_hash = hash_token(token)
    now = datetime.now(UTC)

    # Atomic find and update - only one request will succeed
    # Use get_pymongo_collection() to access the underlying motor collection
    collection = MagicLinkToken.get_pymongo_collection()
    result = await collection.find_one_and_update(
        {
            "token_hash": token_hash,
            "used_at": None,
            "expires_at": {"$gt": now},
        },
        {"$set": {"used_at": now}},
        return_document=ReturnDocument.AFTER,
    )

    return result is not None


async def create_session(user: User) -> str:
    """Create a new session for the user and return the session token."""
    # Use 64 bytes (512 bits) for long-lived tokens (up to 30 days)
    # Provides additional security margin against brute force attacks
    token = secrets.token_urlsafe(64)
    session = Session(
        token=token,
        user_id=str(user.id),
        expires_at=datetime.now(UTC) + timedelta(days=settings.session_expiry_days),
    )
    await session.insert()
    logger.info(f"Session created for user {user.id}")
    return token


async def get_user_from_session(token: str) -> User | None:
    """
    Get user from session token if valid and not expired.
    Implements sliding window refresh with absolute maximum lifetime.
    """
    now = datetime.now(UTC)
    session = await Session.find_one(
        Session.token == token,
        Session.expires_at > now,
    )
    if not session:
        return None

    # Ensure timezone-aware datetimes for comparison
    # MongoDB driver may return naive datetimes depending on configuration
    created_at = session.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)

    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)

    # Check absolute maximum lifetime (force re-login after 30 days)
    session_age = now - created_at
    if session_age > timedelta(days=settings.session_absolute_max_days):
        await session.delete()
        logger.info("Session exceeded absolute maximum lifetime")
        return None

    # Sliding window: extend session if less than threshold remaining
    time_remaining = expires_at - now
    if time_remaining < timedelta(days=settings.session_refresh_threshold_days):
        session.expires_at = now + timedelta(days=settings.session_expiry_days)
        await session.save()
        logger.debug("Session extended due to activity")

    # Get user and handle deleted users
    user = await User.get(session.user_id)
    if not user:
        # User was deleted - clean up orphaned session
        await session.delete()
        logger.warning(f"Deleted orphaned session for deleted user {session.user_id}")
        return None

    return user


async def delete_session(token: str) -> bool:
    """Delete a session. Returns True if session existed."""
    result = await Session.find_one(Session.token == token)
    if result:
        await result.delete()
        return True
    return False


async def cleanup_expired_sessions() -> int:
    """Delete all expired sessions. Returns count of deleted sessions."""
    result = await Session.find(Session.expires_at < datetime.now(UTC)).delete()
    count = result.deleted_count if result else 0
    if count > 0:
        logger.info(f"Cleaned up {count} expired sessions")
    return count


async def cleanup_expired_magic_tokens() -> int:
    """Delete all expired magic link tokens. Returns count deleted."""
    result = await MagicLinkToken.find(
        MagicLinkToken.expires_at < datetime.now(UTC)
    ).delete()
    count = result.deleted_count if result else 0
    if count > 0:
        logger.info(f"Cleaned up {count} expired magic link tokens")
    return count
