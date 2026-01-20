"""Unit tests for auth service functions."""

from auth import create_magic_token, verify_magic_token


class TestMagicTokens:
    """Tests for magic link token generation and verification."""

    def test_create_magic_token(self):
        """Token generation should produce a non-empty string."""
        token = create_magic_token("test@example.com")
        assert token is not None
        assert len(token) > 0

    def test_verify_valid_token(self):
        """Valid token should return the original email."""
        email = "test@example.com"
        token = create_magic_token(email)
        result = verify_magic_token(token)
        assert result == email

    def test_verify_invalid_token(self):
        """Invalid token should return None."""
        result = verify_magic_token("invalid-token")
        assert result is None

    def test_verify_tampered_token(self):
        """Tampered token should return None."""
        token = create_magic_token("test@example.com")
        # Tamper with the token
        tampered = token[:-1] + ("a" if token[-1] != "a" else "b")
        result = verify_magic_token(tampered)
        assert result is None

    def test_different_emails_different_tokens(self):
        """Different emails should produce different tokens."""
        token1 = create_magic_token("user1@example.com")
        token2 = create_magic_token("user2@example.com")
        assert token1 != token2
