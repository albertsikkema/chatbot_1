import pytest


@pytest.mark.unit
def test_mongo_database_extraction_from_url():
    """Test database name is correctly extracted from MongoDB URL."""
    from core.config import Settings

    # Test with database name in URL
    settings = Settings(mongodb_url="mongodb://user:pass@localhost:27017/test_db")
    assert settings.mongo_database == "test_db"


@pytest.mark.unit
def test_mongo_database_extraction_with_query_params():
    """Test database name extraction with query parameters."""
    from core.config import Settings

    settings = Settings(
        mongodb_url="mongodb://user:pass@localhost:27017/prod_db?authSource=admin"
    )
    assert settings.mongo_database == "prod_db"


@pytest.mark.unit
def test_mongo_database_fallback_when_missing():
    """Test fallback to default when database name is missing from URL."""
    from core.config import Settings

    # URL without database name
    settings = Settings(mongodb_url="mongodb://localhost:27017")
    assert settings.mongo_database == "app_db"


@pytest.mark.unit
def test_mongo_database_fallback_when_empty():
    """Test fallback to default when database name is empty."""
    from core.config import Settings

    # URL with empty database name
    settings = Settings(mongodb_url="mongodb://localhost:27017/")
    assert settings.mongo_database == "app_db"


@pytest.mark.unit
def test_valid_rate_limit_formats():
    """Test rate limit validator accepts valid formats."""
    from core.config import Settings

    # Test valid formats
    valid_formats = ["100/second", "50/minute", "1000/hour", "10000/day"]
    for format_str in valid_formats:
        settings = Settings(rate_limit_default=format_str)
        assert settings.rate_limit_default == format_str


@pytest.mark.unit
def test_invalid_rate_limit_format_raises_error():
    """Test rate limit validator rejects invalid formats."""
    from pydantic import ValidationError

    from core.config import Settings

    # Test various invalid formats
    invalid_formats = [
        "invalid",  # No number/unit separator
        "100",  # Missing unit
        "100/week",  # Invalid unit
        "abc/minute",  # Non-numeric count
        "100 per minute",  # Wrong separator
        "",  # Empty string
        "100/",  # Missing unit after separator
        "/minute",  # Missing count
    ]

    for invalid_format in invalid_formats:
        with pytest.raises(ValidationError) as exc_info:
            Settings(rate_limit_default=invalid_format)

        # Verify error message contains helpful information
        error_str = str(exc_info.value)
        assert "Invalid rate limit format" in error_str
        assert "second|minute|hour|day" in error_str
