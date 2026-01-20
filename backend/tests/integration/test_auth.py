"""Integration tests for auth endpoints and session management."""

from datetime import UTC, datetime

import pytest

from auth import create_magic_token, create_session, record_magic_token
from models.user import Session, User


@pytest.fixture
async def test_user(mock_db):
    """Create a test user."""
    user = User(email="test@example.com")
    await user.insert()
    yield user
    # Cleanup handled by mock_db fixture


@pytest.fixture
async def admin_user(mock_db):
    """Create an admin test user."""
    user = User(email="admin@example.com", is_admin=True)
    await user.insert()
    yield user
    # Cleanup handled by mock_db fixture


@pytest.fixture
async def test_session(test_user):
    """Create a session for the test user."""
    token = await create_session(test_user)
    yield token
    # Cleanup handled by mock_db fixture


@pytest.fixture
async def admin_session(admin_user):
    """Create a session for the admin user."""
    token = await create_session(admin_user)
    yield token
    # Cleanup handled by mock_db fixture


class TestSessionManagement:
    """Tests for session creation and retrieval."""

    @pytest.mark.asyncio
    async def test_create_session(self, test_user, mock_db):
        """Session creation should return a token."""
        token = await create_session(test_user)
        assert token is not None
        assert len(token) > 0

    @pytest.mark.asyncio
    async def test_session_stored_in_db(self, test_user, mock_db):
        """Created session should be stored in database."""
        token = await create_session(test_user)
        session = await Session.find_one(Session.token == token)
        assert session is not None
        assert session.user_id == str(test_user.id)

    @pytest.mark.asyncio
    async def test_delete_nonexistent_session(self, mock_db):
        """Deleting a nonexistent session should return False."""
        from auth import delete_session

        result = await delete_session("nonexistent-token")
        assert result is False

    @pytest.mark.asyncio
    async def test_cleanup_expired_sessions(self, test_user, mock_db):
        """Cleanup should delete expired sessions."""
        from datetime import UTC, datetime, timedelta

        from auth import cleanup_expired_sessions

        # Create an expired session
        expired_session = Session(
            token="expired-token",
            user_id=str(test_user.id),
            expires_at=datetime.now(UTC) - timedelta(days=1),
        )
        await expired_session.insert()

        # Run cleanup
        count = await cleanup_expired_sessions()
        assert count >= 1

        # Verify session was deleted
        session = await Session.find_one(Session.token == "expired-token")
        assert session is None

    @pytest.mark.asyncio
    async def test_cleanup_expired_magic_tokens(self, mock_db):
        """Cleanup should delete expired magic link tokens."""
        from datetime import UTC, datetime, timedelta

        from auth import cleanup_expired_magic_tokens
        from models.user import MagicLinkToken

        # Create an expired magic token
        expired_token = MagicLinkToken(
            token_hash="expired-hash",
            email="test@example.com",
            expires_at=datetime.now(UTC) - timedelta(days=1),
        )
        await expired_token.insert()

        # Run cleanup
        count = await cleanup_expired_magic_tokens()
        assert count >= 1

        # Verify token was deleted
        token = await MagicLinkToken.find_one(
            MagicLinkToken.token_hash == "expired-hash"
        )
        assert token is None


class TestAuthEndpoints:
    """Tests for authentication API endpoints."""

    # NOTE: /auth/login endpoint is not tested here because SlowAPI's
    # @limiter.limit() decorator is applied at import time and cannot be mocked.
    # Rate limiting is tested in tests/integration/test_rate_limiting.py.

    def test_verify_invalid_token(self, client):
        """Invalid token should return 400."""
        response = client.get("/auth/verify?token=invalid")
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_verify_valid_token(self, client, mock_db):
        """Valid token should create session and return access token."""
        # Create a valid magic token
        email = "newuser@example.com"
        token = create_magic_token(email)
        await record_magic_token(token, email)

        response = client.get(f"/auth/verify?token={token}")
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_verify_token_single_use(self, client, mock_db):
        """Magic token should only be usable once."""
        email = "singleuse@example.com"
        token = create_magic_token(email)
        await record_magic_token(token, email)

        # First use should succeed
        response1 = client.get(f"/auth/verify?token={token}")
        assert response1.status_code == 200

        # Second use should fail
        response2 = client.get(f"/auth/verify?token={token}")
        assert response2.status_code == 400

    @pytest.mark.asyncio
    async def test_verify_self_registration_disabled(
        self, client, mock_db, monkeypatch
    ):
        """When self-registration is disabled, new users cannot register via magic link."""
        from core.config import settings

        # Disable self-registration
        monkeypatch.setattr(settings, "allow_self_registration", False)

        # Try to verify token for non-existent user - should be rejected
        email = "newuser@example.com"
        token = create_magic_token(email)
        await record_magic_token(token, email)

        response = client.get(f"/auth/verify?token={token}")
        assert response.status_code == 403
        assert "does not exist" in response.json()["detail"].lower()

        # Verify user was NOT created in the database
        user = await User.find_one(User.email == email)
        assert user is None

    def test_logout_unauthenticated(self, client):
        """Logout without authentication should return 401."""
        response = client.post("/auth/logout")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_logout_authenticated(self, client, test_session, mock_db):
        """Logout with valid session should succeed."""
        response = client.post(
            "/auth/logout",
            headers={"Authorization": f"Bearer {test_session}"},
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_login_deactivated_account_no_magic_link(self, client, mock_db):
        """Deactivated accounts should not receive magic links."""
        from models.user import MagicLinkToken

        # Create a deactivated user
        deactivated_user = User(email="deactivated@example.com", is_active=False)
        await deactivated_user.insert()

        # Request magic link - should succeed with generic message
        response = client.post(
            "/auth/login",
            json={"email": "deactivated@example.com"},
        )
        assert response.status_code == 200
        assert "If that email is registered" in response.json()["message"]

        # Verify NO magic token was created for this email
        token_count = await MagicLinkToken.find(
            MagicLinkToken.email == "deactivated@example.com"
        ).count()
        assert token_count == 0

    @pytest.mark.asyncio
    async def test_login_new_user_with_self_registration(self, client, mock_db):
        """New users should receive magic links when self-registration is enabled."""
        from models.user import MagicLinkToken

        # Request magic link for non-existent email (self-registration is enabled in test settings)
        response = client.post(
            "/auth/login",
            json={"email": "newuser@example.com"},
        )
        assert response.status_code == 200
        assert "If that email is registered" in response.json()["message"]

        # Verify magic token WAS created for this email
        token_count = await MagicLinkToken.find(
            MagicLinkToken.email == "newuser@example.com"
        ).count()
        assert token_count == 1


class TestAuthenticationMethods:
    """Tests for different authentication methods."""

    @pytest.mark.asyncio
    async def test_authentication_via_cookie(
        self, client, test_session, test_user, mock_db
    ):
        """Authentication should work with session cookie."""
        # Set session cookie
        client.cookies.set("session", test_session)

        response = client.get("/users/me")
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user.email

    @pytest.mark.asyncio
    async def test_authentication_via_bearer_token(
        self, client, test_session, test_user, mock_db
    ):
        """Authentication should work with Bearer token in Authorization header."""
        response = client.get(
            "/users/me",
            headers={"Authorization": f"Bearer {test_session}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user.email

    @pytest.mark.asyncio
    async def test_cookie_takes_priority_over_bearer(
        self, client, test_session, admin_session, test_user, mock_db
    ):
        """Session cookie should take priority over Bearer token."""
        # Set session cookie for test_user
        client.cookies.set("session", test_session)

        # Send Bearer token for admin_user in header
        response = client.get(
            "/users/me",
            headers={"Authorization": f"Bearer {admin_session}"},
        )

        # Should authenticate as test_user (from cookie), not admin
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user.email
        # Regular users don't get is_admin field in response
        assert "is_admin" not in data


class TestUserEndpoints:
    """Tests for user management API endpoints."""

    def test_get_me_unauthenticated(self, client):
        """Get current user without authentication should return 401."""
        response = client.get("/users/me")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_get_me_authenticated(self, client, test_session, test_user, mock_db):
        """Get current user with valid session should return user profile."""
        response = client.get(
            "/users/me",
            headers={"Authorization": f"Bearer {test_session}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user.email
        assert data["id"] == str(test_user.id)
        assert data["username"] == test_user.username
        # Regular users don't see is_admin or is_active in their profile
        assert "is_admin" not in data
        assert "is_active" not in data

    @pytest.mark.asyncio
    async def test_get_me_as_admin(self, client, admin_session, admin_user, mock_db):
        """Admin user should see all fields in their profile."""
        response = client.get(
            "/users/me",
            headers={"Authorization": f"Bearer {admin_session}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == admin_user.email
        assert data["id"] == str(admin_user.id)
        # Admins should see their admin status
        assert "is_admin" in data
        assert "is_active" in data
        assert data["is_admin"] is True
        assert data["is_active"] is True

    @pytest.mark.asyncio
    async def test_list_users_requires_admin(self, client, test_session, mock_db):
        """List users should require admin role."""
        response = client.get(
            "/users",
            headers={"Authorization": f"Bearer {test_session}"},
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_update_other_user_requires_admin(
        self, client, test_session, admin_user, mock_db
    ):
        """Non-admin users cannot update other users."""
        response = client.patch(
            f"/users/{admin_user.id}",
            headers={"Authorization": f"Bearer {test_session}"},
            json={"username": "hacked"},
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_get_other_user_requires_admin(
        self, client, test_session, admin_user, mock_db
    ):
        """Non-admin users cannot view other users."""
        response = client.get(
            f"/users/{admin_user.id}",
            headers={"Authorization": f"Bearer {test_session}"},
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_delete_user_requires_admin(
        self, client, test_session, admin_user, mock_db
    ):
        """Non-admin users cannot delete other users."""
        response = client.delete(
            f"/users/{admin_user.id}",
            headers={"Authorization": f"Bearer {test_session}"},
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_list_users_admin(self, client, admin_session, mock_db):
        """List users as admin should succeed."""
        response = client.get(
            "/users",
            headers={"Authorization": f"Bearer {admin_session}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "users" in data
        assert "total" in data

    @pytest.mark.asyncio
    async def test_update_me(self, client, test_session, test_user, mock_db):
        """Update current user profile should succeed."""
        response = client.patch(
            "/users/me",
            headers={"Authorization": f"Bearer {test_session}"},
            json={"username": "newusername"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "newusername"

    @pytest.mark.asyncio
    async def test_admin_create_user(self, client, admin_session, mock_db):
        """Admin should be able to create new users."""
        response = client.post(
            "/users",
            headers={"Authorization": f"Bearer {admin_session}"},
            json={"email": "newuser@example.com"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "newuser@example.com"
        assert data["is_admin"] is False

    @pytest.mark.asyncio
    async def test_admin_cannot_delete_self(
        self, client, admin_session, admin_user, mock_db
    ):
        """Admin should not be able to delete their own account."""
        response = client.delete(
            f"/users/{admin_user.id}",
            headers={"Authorization": f"Bearer {admin_session}"},
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_admin_cannot_remove_own_admin_status(
        self, client, admin_session, admin_user, mock_db
    ):
        """Admin should not be able to remove their own admin status."""
        response = client.patch(
            f"/users/{admin_user.id}",
            headers={"Authorization": f"Bearer {admin_session}"},
            json={"is_admin": False},
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_update_me_no_changes(self, client, test_session, mock_db):
        """Update with empty body should return current user."""
        response = client.patch(
            "/users/me",
            headers={"Authorization": f"Bearer {test_session}"},
            json={},
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_update_me_username_conflict(
        self, client, test_session, admin_user, mock_db
    ):
        """Update username to existing username should fail."""
        # First give admin a username
        admin_user.username = "adminuser"
        await admin_user.save()

        response = client.patch(
            "/users/me",
            headers={"Authorization": f"Bearer {test_session}"},
            json={"username": "adminuser"},
        )
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_admin_create_user_email_conflict(
        self, client, admin_session, test_user, mock_db
    ):
        """Creating user with existing email should fail."""
        response = client.post(
            "/users",
            headers={"Authorization": f"Bearer {admin_session}"},
            json={"email": test_user.email},
        )
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_admin_create_user_username_conflict(
        self, client, admin_session, test_user, mock_db
    ):
        """Creating user with existing username should fail."""
        # First give test_user a username
        test_user.username = "existinguser"
        await test_user.save()

        response = client.post(
            "/users",
            headers={"Authorization": f"Bearer {admin_session}"},
            json={"email": "new@example.com", "username": "existinguser"},
        )
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_admin_get_user_by_id(
        self, client, admin_session, test_user, mock_db
    ):
        """Admin should be able to get user by ID and see all fields."""
        response = client.get(
            f"/users/{test_user.id}",
            headers={"Authorization": f"Bearer {admin_session}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user.email
        # Admin endpoints should include is_admin and is_active
        assert "is_admin" in data
        assert "is_active" in data
        assert data["is_admin"] == test_user.is_admin
        assert data["is_active"] == test_user.is_active

    @pytest.mark.asyncio
    async def test_admin_get_user_not_found(self, client, admin_session, mock_db):
        """Getting nonexistent user should return 404."""
        response = client.get(
            "/users/000000000000000000000000",
            headers={"Authorization": f"Bearer {admin_session}"},
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_admin_update_user_not_found(self, client, admin_session, mock_db):
        """Updating nonexistent user should return 404."""
        response = client.patch(
            "/users/000000000000000000000000",
            headers={"Authorization": f"Bearer {admin_session}"},
            json={"username": "newname"},
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_admin_update_user_no_changes(
        self, client, admin_session, test_user, mock_db
    ):
        """Update user with empty body should return current user."""
        response = client.patch(
            f"/users/{test_user.id}",
            headers={"Authorization": f"Bearer {admin_session}"},
            json={},
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_admin_update_user_username_conflict(
        self, client, admin_session, test_user, admin_user, mock_db
    ):
        """Updating user username to existing username should fail."""
        admin_user.username = "takenname"
        await admin_user.save()

        response = client.patch(
            f"/users/{test_user.id}",
            headers={"Authorization": f"Bearer {admin_session}"},
            json={"username": "takenname"},
        )
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_admin_update_user_success(
        self, client, admin_session, test_user, mock_db
    ):
        """Admin should be able to update another user."""
        response = client.patch(
            f"/users/{test_user.id}",
            headers={"Authorization": f"Bearer {admin_session}"},
            json={"username": "updatedname", "is_active": False},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "updatedname"
        assert data["is_active"] is False

    @pytest.mark.asyncio
    async def test_admin_delete_user_not_found(self, client, admin_session, mock_db):
        """Deleting nonexistent user should return 404."""
        response = client.delete(
            "/users/000000000000000000000000",
            headers={"Authorization": f"Bearer {admin_session}"},
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_admin_delete_user_success(
        self, client, admin_session, test_user, mock_db
    ):
        """Admin should be able to delete another user."""
        response = client.delete(
            f"/users/{test_user.id}",
            headers={"Authorization": f"Bearer {admin_session}"},
        )
        assert response.status_code == 204

    @pytest.mark.asyncio
    async def test_get_user_invalid_object_id(self, client, admin_session, mock_db):
        """Getting user with invalid ObjectId should return 404."""
        response = client.get(
            "/users/invalid-id-format",
            headers={"Authorization": f"Bearer {admin_session}"},
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_update_user_invalid_object_id(self, client, admin_session, mock_db):
        """Updating user with invalid ObjectId should return 404."""
        response = client.patch(
            "/users/invalid-id-format",
            headers={"Authorization": f"Bearer {admin_session}"},
            json={"username": "newname"},
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_user_invalid_object_id(self, client, admin_session, mock_db):
        """Deleting user with invalid ObjectId should return 404."""
        response = client.delete(
            "/users/invalid-id-format",
            headers={"Authorization": f"Bearer {admin_session}"},
        )
        assert response.status_code == 404


class TestDeactivatedUser:
    """Tests for deactivated user scenarios."""

    @pytest.mark.asyncio
    async def test_verify_deactivated_user(self, client, mock_db):
        """Verifying magic link for deactivated user should return 403."""
        # Create a deactivated user
        user = User(email="deactivated@example.com", is_active=False)
        await user.insert()

        # Create a valid magic token
        token = create_magic_token(user.email)
        await record_magic_token(token, user.email)

        response = client.get(f"/auth/verify?token={token}")
        assert response.status_code == 403
        assert "deactivated" in response.json()["detail"].lower()


class TestSessionLifecycle:
    """Tests for session expiry and refresh."""

    @pytest.mark.asyncio
    async def test_session_absolute_max_lifetime(self, test_user, mock_db):
        """Session should be deleted after absolute max lifetime."""
        from datetime import timedelta

        from auth import get_user_from_session
        from core.config import settings

        # Create session with old created_at
        token = await create_session(test_user)
        session = await Session.find_one(Session.token == token)

        # Backdate created_at beyond absolute max
        session.created_at = datetime.now(UTC) - timedelta(
            days=settings.session_absolute_max_days + 1
        )
        await session.save()

        # Session should be invalid now
        user = await get_user_from_session(token)
        assert user is None

        # Session should be deleted
        deleted_session = await Session.find_one(Session.token == token)
        assert deleted_session is None

    @pytest.mark.asyncio
    async def test_session_sliding_window_refresh(self, test_user, mock_db):
        """Session should be extended when close to expiry."""
        from datetime import timedelta

        from auth import get_user_from_session
        from core.config import settings

        token = await create_session(test_user)
        session = await Session.find_one(Session.token == token)

        # Set expires_at to be within refresh threshold
        original_expires = datetime.now(UTC) + timedelta(
            days=settings.session_refresh_threshold_days - 1
        )
        session.expires_at = original_expires
        await session.save()

        # Access session should extend it
        user = await get_user_from_session(token)
        assert user is not None

        # Check that expiry was extended
        updated_session = await Session.find_one(Session.token == token)
        # MongoDB may return naive datetime, make both timezone-aware for comparison
        updated_expires = updated_session.expires_at
        if updated_expires.tzinfo is None:
            updated_expires = updated_expires.replace(tzinfo=UTC)
        assert updated_expires > original_expires

    @pytest.mark.asyncio
    async def test_delete_existing_session(self, test_user, mock_db):
        """Deleting existing session should return True."""
        from auth import delete_session

        token = await create_session(test_user)
        result = await delete_session(token)
        assert result is True

        # Session should be gone
        session = await Session.find_one(Session.token == token)
        assert session is None
