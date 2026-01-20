"""Unit tests for auth dependency functions."""

import pytest

from auth.dependencies import get_current_user_optional
from auth.service import create_session
from models.user import User


@pytest.mark.asyncio
async def test_get_current_user_optional_with_valid_session(mock_db):
    """get_current_user_optional should return user when authenticated."""
    # Create a user and session
    user = User(email="test@example.com")
    await user.insert()
    token = await create_session(user)

    # Call the function with valid session
    result = await get_current_user_optional(session=token, bearer_token=None)

    assert result is not None
    assert result.email == user.email


@pytest.mark.asyncio
async def test_get_current_user_optional_with_invalid_session(mock_db):
    """get_current_user_optional should return None when not authenticated."""
    # Call the function with invalid session
    result = await get_current_user_optional(session="invalid-token", bearer_token=None)

    assert result is None


@pytest.mark.asyncio
async def test_get_current_user_optional_with_no_credentials(mock_db):
    """get_current_user_optional should return None when no credentials provided."""
    # Call the function with no credentials
    result = await get_current_user_optional(session=None, bearer_token=None)

    assert result is None


@pytest.mark.asyncio
async def test_get_current_user_optional_with_bearer_token(mock_db):
    """get_current_user_optional should return user when using bearer token."""
    # Create a user and session
    user = User(email="bearer@example.com")
    await user.insert()
    token = await create_session(user)

    # Call the function with bearer token
    result = await get_current_user_optional(session=None, bearer_token=token)

    assert result is not None
    assert result.email == user.email
