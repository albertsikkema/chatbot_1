"""Unit tests for chat agent initialization."""

from unittest.mock import MagicMock, patch

import pytest


def test_get_chat_agent_creates_agent():
    """Test creating chat agent."""
    # Reset global agent
    import services.chat.agent as agent_module
    from services.chat.agent import get_chat_agent

    agent_module._chat_agent = None

    with (
        patch("services.chat.agent.Agent") as mock_agent_class,
        patch("services.chat.agent.settings") as mock_settings,
    ):
        mock_settings.openai_api_key = "sk-test-key"
        mock_settings.openai_model = "gpt-4"
        mock_instance = MagicMock()
        mock_agent_class.return_value = mock_instance

        result = get_chat_agent()

        assert result == mock_instance
        mock_agent_class.assert_called_once()


def test_get_chat_agent_raises_without_api_key():
    """Test agent creation fails without API key."""
    # Reset global agent
    import services.chat.agent as agent_module
    from services.chat.agent import get_chat_agent

    agent_module._chat_agent = None

    with patch("services.chat.agent.settings") as mock_settings:
        mock_settings.openai_api_key = None

        with pytest.raises(RuntimeError, match="OpenAI API key not configured"):
            get_chat_agent()


def test_get_chat_agent_returns_cached():
    """Test agent is cached after first creation."""
    # Set a mock agent
    import services.chat.agent as agent_module
    from services.chat.agent import get_chat_agent

    mock_agent = MagicMock()
    agent_module._chat_agent = mock_agent

    result = get_chat_agent()

    assert result == mock_agent


def test_agent_with_search_tool():
    """Test that agent is created successfully with search tool."""
    # Reset global agent
    import services.chat.agent as agent_module
    from services.chat.agent import get_chat_agent

    agent_module._chat_agent = None

    with patch("services.chat.agent.settings") as mock_settings:
        mock_settings.openai_api_key = "sk-test-key"
        mock_settings.openai_model = "gpt-4"

        agent = get_chat_agent()

        # Verify the agent was created successfully
        assert agent is not None
        # Verify it has a function toolset (tools registered)
        assert hasattr(agent, "_function_toolset")
