from datetime import UTC, datetime

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from loguru import logger
from pydantic import BaseModel, EmailStr

from auth import (
    consume_magic_token,
    create_magic_token,
    create_session,
    delete_session,
    get_current_user,
    record_magic_token,
    verify_magic_token,
)
from core.config import settings
from core.rate_limiting import limiter
from models.user import User
from services import admin_notify

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: EmailStr


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MessageResponse(BaseModel):
    message: str


@router.post("/login", response_model=MessageResponse)
@limiter.limit("3/minute")  # Strict limit to prevent email abuse
async def request_login(request: Request, response: Response, data: LoginRequest):
    """
    Request a magic link login.
    Sends an email with a login link to the provided address.

    Only sends magic links to active users, but always returns the same
    generic message to prevent account enumeration attacks.
    """
    # Check if user exists and is active
    user = await User.find_one(User.email == data.email)

    # Send magic link if:
    # 1. User exists AND is active, OR
    # 2. User doesn't exist AND self-registration is allowed
    should_send_link = False

    if user and user.is_active:
        # Existing active user
        should_send_link = True
    elif not user and settings.allow_self_registration:
        # New user and self-registration is enabled
        should_send_link = True
    elif user and not user.is_active:
        # Deactivated account - don't send link
        logger.bind(email=data.email, action="magic_link_rejected_deactivated").warning(
            "Magic link request for deactivated account"
        )
    else:
        # User doesn't exist and self-registration is disabled
        logger.bind(email=data.email, action="magic_link_rejected_nonexistent").info(
            "Magic link request for non-existent account (self-registration disabled)"
        )

    if should_send_link:
        token = create_magic_token(data.email)
        await record_magic_token(token, data.email)

        magic_link = f"{settings.frontend_url}/auth/verify?token={token}"

        # Import here to avoid circular imports
        from services.email import send_magic_link_email

        await send_magic_link_email(data.email, magic_link)

        if user:
            logger.bind(email=data.email, action="magic_link_sent").info(
                "Magic link sent to existing user"
            )
        else:
            logger.bind(email=data.email, action="magic_link_sent_new_user").info(
                "Magic link sent to new user (self-registration)"
            )

    # Generic response - don't reveal if email exists or account status
    return MessageResponse(
        message="If that email is registered, you will receive a login link"
    )


@router.get("/verify", response_model=LoginResponse)
@limiter.limit("5/minute")  # Strict limit to prevent brute force attempts
async def verify_login(request: Request, token: str, response: Response):
    """
    Verify a magic link token and create a session.
    Sets session cookie and returns session token for API usage.
    """
    # Verify token signature and expiry
    email = verify_magic_token(token)
    if not email:
        logger.warning("Invalid or expired magic link attempted")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired link",
        )

    # Check user existence and self-registration policy BEFORE consuming token
    # This allows users to retry the link if registration is later enabled
    user = await User.find_one(User.email == email)
    if not user and not settings.allow_self_registration:
        logger.warning("Self-registration disabled - rejecting new user")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account does not exist. Contact an administrator.",
        )

    # Consume token (single-use enforcement)
    # Only reached if user exists OR self-registration is allowed
    if not await consume_magic_token(token):
        logger.warning("Magic link reuse attempted")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired link",
        )

    # Create user if needed (we know self-registration is allowed at this point)
    if not user:
        # Create new user
        is_admin = (
            settings.admin_email and email.lower() == settings.admin_email.lower()
        )
        user = User(email=email, is_admin=is_admin)
        await user.insert()
        logger.info(f"New user created with admin={is_admin}")

        # Notify admins about new user registration
        await admin_notify.telegram(f"🆕 New user registered: {user.email}")
        await admin_notify.email(f"New user registered: {user.email}")

    # Check if user is active
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    # Update last login
    user.last_login = datetime.now(UTC)
    await user.save()

    # Create session and set cookie
    session_token = await create_session(user)
    response.set_cookie(
        key="session",
        value=session_token,
        httponly=True,  # Prevent XSS token theft
        secure=not settings.debug,  # HTTPS only in production
        samesite="strict",  # Prevent CSRF via top-level navigation
        max_age=settings.session_expiry_days * 24 * 60 * 60,
        domain=None,  # Explicit: only current domain
        path="/",  # Explicit: entire site
    )

    logger.info(f"User {user.id} logged in")

    # Return session token for API clients (can use as Bearer token)
    return LoginResponse(access_token=session_token)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    response: Response,
    session: str | None = Cookie(default=None),
    user: User = Depends(get_current_user),
):
    """Log out the current user by invalidating their session."""
    if session:
        await delete_session(session)

    response.delete_cookie("session")
    logger.info(f"User {user.id} logged out")

    return MessageResponse(message="Logged out successfully")
