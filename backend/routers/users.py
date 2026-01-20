from datetime import UTC, datetime

from beanie import PydanticObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from loguru import logger
from pydantic import BaseModel, EmailStr
from pymongo.errors import DuplicateKeyError

from auth import get_current_user, require_admin
from core.rate_limiting import limiter
from models.user import User
from services import admin_notify

router = APIRouter(prefix="/users", tags=["users"])


# --- Schemas ---


class UserResponse(BaseModel):
    """Public user response - for regular users viewing their own profile."""

    id: str
    email: str
    username: str | None
    created_at: str
    last_login: str | None

    @classmethod
    def from_user(cls, user: User) -> "UserResponse":
        return cls(
            id=str(user.id),
            email=user.email,
            username=user.username,
            created_at=user.created_at.isoformat(),
            last_login=user.last_login.isoformat() if user.last_login else None,
        )


class AdminUserResponse(UserResponse):
    """Admin user response - extends UserResponse with admin fields."""

    is_admin: bool
    is_active: bool

    @classmethod
    def from_user(cls, user: User) -> "AdminUserResponse":
        return cls(
            id=str(user.id),
            email=user.email,
            username=user.username,
            is_admin=user.is_admin,
            is_active=user.is_active,
            created_at=user.created_at.isoformat(),
            last_login=user.last_login.isoformat() if user.last_login else None,
        )


class UserUpdateSelf(BaseModel):
    """Fields a user can update about themselves."""

    username: str | None = None


class UserUpdateAdmin(UserUpdateSelf):
    """Fields an admin can update on any user - extends UserUpdateSelf with admin fields."""

    is_admin: bool | None = None
    is_active: bool | None = None


class UserCreate(BaseModel):
    """Create a new user (admin only)."""

    email: EmailStr
    username: str | None = None
    is_admin: bool = False


class UserListResponse(BaseModel):
    users: list[AdminUserResponse]
    total: int


# --- Self-Service Endpoints ---


@router.get("/me", response_model=UserResponse | AdminUserResponse)
async def get_current_user_profile(user: User = Depends(get_current_user)):
    """Get the current user's profile.

    Admins see all fields including is_admin and is_active.
    Regular users see limited fields.
    """
    if user.is_admin:
        return AdminUserResponse.from_user(user)
    return UserResponse.from_user(user)


@router.patch("/me", response_model=UserResponse | AdminUserResponse)
async def update_current_user_profile(
    updates: UserUpdateSelf,
    user: User = Depends(get_current_user),
):
    """Update the current user's profile (username only).

    Admins see all fields including is_admin and is_active.
    Regular users see limited fields.
    """
    update_data = updates.model_dump(exclude_unset=True)

    if not update_data:
        if user.is_admin:
            return AdminUserResponse.from_user(user)
        return UserResponse.from_user(user)

    # Check username uniqueness if changing
    if "username" in update_data and update_data["username"] != user.username:
        existing = await User.find_one(User.username == update_data["username"])
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username already in use",
            )

    # Apply updates
    for key, value in update_data.items():
        setattr(user, key, value)

    user.updated_at = datetime.now(UTC)

    # Save with race condition handling
    try:
        await user.save()
    except DuplicateKeyError:
        # Race condition: another request saved the same username
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already in use",
        ) from None

    if user.is_admin:
        return AdminUserResponse.from_user(user)
    return UserResponse.from_user(user)


# --- Admin Endpoints ---


@router.get("", response_model=UserListResponse)
async def list_users(
    skip: int = 0,
    limit: int = 50,
    admin: User = Depends(require_admin),
):
    """List all users (admin only)."""
    users = await User.find_all().skip(skip).limit(limit).to_list()
    total = await User.count()
    return UserListResponse(
        users=[AdminUserResponse.from_user(u) for u in users],
        total=total,
    )


@router.post("", response_model=AdminUserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")  # Limit user creation even for admins
async def create_user(
    request: Request,  # Required for rate limiting
    response: Response,  # Required for rate limit headers
    data: UserCreate,
    admin: User = Depends(require_admin),
):
    """Create a new user (admin only).

    Rate limited to 10 requests per minute to prevent abuse
    even if admin credentials are compromised.
    """
    # Check email uniqueness
    existing = await User.find_one(User.email == data.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already in use",
        )

    # Check username uniqueness if provided
    if data.username:
        existing = await User.find_one(User.username == data.username)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username already in use",
            )

    user = User(
        email=data.email,
        username=data.username,
        is_admin=data.is_admin,
    )

    # Insert with race condition handling
    try:
        await user.insert()
    except DuplicateKeyError:
        # Race condition: another request created user with same email/username
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or username already in use",
        ) from None

    # Notify admins about new user creation
    await admin_notify.telegram(f"👤 User created by admin: {user.email}")

    return AdminUserResponse.from_user(user)


@router.get("/{user_id}", response_model=AdminUserResponse)
async def get_user(
    user_id: str,
    admin: User = Depends(require_admin),
):
    """Get a user by ID (admin only)."""
    try:
        user = await User.get(PydanticObjectId(user_id))
    except (InvalidId, ValueError):
        # Invalid ObjectId format
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        ) from None
    except Exception as e:
        # Unexpected error - log and return 500
        logger.error(
            f"Unexpected error fetching user {user_id}: {type(e).__name__}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return AdminUserResponse.from_user(user)


@router.patch("/{user_id}", response_model=AdminUserResponse)
async def update_user(
    user_id: str,
    updates: UserUpdateAdmin,
    admin: User = Depends(require_admin),
):
    """Update a user (admin only)."""
    try:
        user = await User.get(PydanticObjectId(user_id))
    except (InvalidId, ValueError):
        # Invalid ObjectId format
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        ) from None
    except Exception as e:
        # Unexpected error - log and return 500
        logger.error(
            f"Unexpected error fetching user {user_id}: {type(e).__name__}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    update_data = updates.model_dump(exclude_unset=True)

    if not update_data:
        return AdminUserResponse.from_user(user)

    # Check username uniqueness if changing
    if "username" in update_data and update_data["username"] != user.username:
        existing = await User.find_one(User.username == update_data["username"])
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username already in use",
            )

    # Prevent admin from removing their own admin status
    if str(user.id) == str(admin.id) and update_data.get("is_admin") is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove your own admin status",
        )

    # Apply updates
    for key, value in update_data.items():
        setattr(user, key, value)

    user.updated_at = datetime.now(UTC)

    # Save with race condition handling
    try:
        await user.save()
    except DuplicateKeyError:
        # Race condition: another request saved the same username
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already in use",
        ) from None

    # Notify if user was promoted to admin
    if "is_admin" in update_data and update_data["is_admin"] is True:
        await admin_notify.telegram(f"🛡️ User promoted to admin: {user.email}")

    # Notify if account status changed
    if "is_active" in update_data:
        if update_data["is_active"] is False:
            await admin_notify.telegram(f"🔒 User deactivated: {user.email}")
        else:
            await admin_notify.telegram(f"🔓 User reactivated: {user.email}")

    return AdminUserResponse.from_user(user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: str,
    admin: User = Depends(require_admin),
):
    """Delete a user (admin only)."""
    try:
        user = await User.get(PydanticObjectId(user_id))
    except (InvalidId, ValueError):
        # Invalid ObjectId format
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        ) from None
    except Exception as e:
        # Unexpected error - log and return 500
        logger.error(
            f"Unexpected error fetching user {user_id}: {type(e).__name__}",
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Prevent admin from deleting themselves
    if str(user.id) == str(admin.id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own account",
        )

    await user.delete()

    # Notify about user deletion
    await admin_notify.telegram(f"🗑️ User deleted: {user.email}")

    return None
