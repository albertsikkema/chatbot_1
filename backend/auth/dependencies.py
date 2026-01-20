from fastapi import Cookie, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from auth.service import get_user_from_session
from core.error_tracking import clear_user_context, set_user_context
from models.user import User

# OAuth2 scheme for Bearer token authentication (shows lock in OpenAPI docs)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


async def get_current_user(
    session: str | None = Cookie(default=None),
    bearer_token: str | None = Depends(oauth2_scheme),
) -> User:
    """
    Get the current authenticated user.
    Checks session cookie first, then Bearer token in Authorization header.
    Both methods validate against the database.
    """
    token = None

    # Try session cookie first
    if session:
        token = session
    # Try Bearer token from Authorization header
    elif bearer_token:
        token = bearer_token

    if token:
        user = await get_user_from_session(token)
        if user and user.is_active:
            # Set user context for error tracking
            set_user_context(str(user.id), user.email)
            return user

    clear_user_context()
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user_optional(
    session: str | None = Cookie(default=None),
    bearer_token: str | None = Depends(oauth2_scheme),
) -> User | None:
    """Get current user if authenticated, otherwise None."""
    try:
        return await get_current_user(session, bearer_token)
    except HTTPException:
        return None


async def require_admin(
    user: User = Depends(get_current_user),
) -> User:
    """Require the current user to be an admin."""
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user
