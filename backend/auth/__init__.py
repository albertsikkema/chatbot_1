from auth.dependencies import get_current_user, get_current_user_optional, require_admin
from auth.service import (
    cleanup_expired_magic_tokens,
    cleanup_expired_sessions,
    consume_magic_token,
    create_magic_token,
    create_session,
    delete_session,
    get_user_from_session,
    record_magic_token,
    verify_magic_token,
)

__all__ = [
    "get_current_user",
    "get_current_user_optional",
    "require_admin",
    "create_magic_token",
    "verify_magic_token",
    "record_magic_token",
    "consume_magic_token",
    "create_session",
    "get_user_from_session",
    "delete_session",
    "cleanup_expired_sessions",
    "cleanup_expired_magic_tokens",
]
