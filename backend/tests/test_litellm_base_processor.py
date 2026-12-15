"""
Tests for the LitellmProcessor base class.
"""

from unittest.mock import patch

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model

from openedx_ai_extensions.functions.decorators import TOOLS_SCHEMA
from openedx_ai_extensions.models import PromptTemplate
from openedx_ai_extensions.processors.llm.litellm_base_processor import LitellmProcessor

User = get_user_model()


@pytest.fixture
def user(db):  # pylint: disable=unused-argument
    """
    Create and return a test user.
    """
    return User.objects.create_user(
        username="testuser", email="testuser@example.com", password="password123"
    )


@pytest.fixture
def mock_ai_extensions_settings():
    """
    Mock AI_EXTENSIONS settings.
    """
    return {
        "default": {
            "MODEL": "openai/gpt-4",
            "API_KEY": "test-api-key",
            "TEMPERATURE": 0.7,
            "MAX_TOKENS": 2000,
        },
        "custom": {
            "MODEL": "anthropic/claude-3",
            "API_KEY": "test-custom-key",
        }
    }


@pytest.fixture
def basic_config():
    """
    Basic configuration for LitellmProcessor.
    """
    return {
        "LitellmProcessor": {
            "some_setting": "value",
        }
    }


# ============================================================================
# LitellmProcessor Initialization Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
        "API_KEY": "test-api-key",
    }
})
@pytest.mark.django_db
def test_litellm_processor_initialization_basic(user):  # pylint: disable=redefined-outer-name,unused-argument
    """
    Test LitellmProcessor initialization with basic config.
    """
    config = {
        "LitellmProcessor": {
            "provider": "default",
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert processor.config == {"provider": "default"}
    assert processor.config_profile == "default"
    assert processor.provider == "openai"
    assert "model" in processor.extra_params
    assert processor.extra_params["model"] == "openai/gpt-4"
    assert processor.extra_params["api_key"] == "test-api-key"


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_litellm_processor_initialization_no_config(mock_settings):  # pylint: disable=unused-argument
    """
    Test LitellmProcessor initialization with no config provided.
    """
    processor = LitellmProcessor(config=None, user_session=None)

    assert processor.config == {}
    assert processor.config_profile == "default"
    assert processor.provider == "openai"


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {})
@pytest.mark.django_db
def test_litellm_processor_missing_config_profile_raises_error(mock_settings):  # pylint: disable=unused-argument
    """
    Test that missing config profile raises ValueError when MODEL is not defined.
    """
    with pytest.raises(ValueError, match="MODEL must be defined"):
        LitellmProcessor(config=None, user_session=None)


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {}
})
@pytest.mark.django_db
def test_litellm_processor_missing_model_raises_error(mock_settings):  # pylint: disable=unused-argument
    """
    Test that missing MODEL key raises ValueError.
    """
    with pytest.raises(ValueError, match="MODEL must be defined"):
        LitellmProcessor(config=None, user_session=None)


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": None,
    }
})
@pytest.mark.django_db
def test_litellm_processor_invalid_model_format_raises_error(mock_settings):  # pylint: disable=unused-argument
    """
    Test that invalid MODEL format (None) raises ValueError.
    """
    with pytest.raises(ValueError, match="have the format 'provider/model_name'"):
        LitellmProcessor(config=None, user_session=None)


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "custom": {
        "MODEL": "anthropic/claude-3",
        "API_KEY": "custom-key",
    }
})
@pytest.mark.django_db
def test_litellm_processor_custom_config_profile(mock_settings):  # pylint: disable=unused-argument
    """
    Test LitellmProcessor with custom config profile.
    """
    config = {
        "LitellmProcessor": {
            "provider": "custom",
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert processor.config_profile == "custom"
    assert processor.provider == "anthropic"
    assert processor.extra_params["model"] == "anthropic/claude-3"
    assert processor.extra_params["api_key"] == "custom-key"


# ============================================================================
# Tools Configuration Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_enabled_tools_empty_list(mock_settings):  # pylint: disable=unused-argument
    """
    Test that empty enabled_tools list does not add tools to extra_params.
    """
    config = {
        "LitellmProcessor": {
            "enabled_tools": [],
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert "tools" not in processor.extra_params


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_enabled_tools_not_provided(mock_settings):  # pylint: disable=unused-argument
    """
    Test that when enabled_tools is not provided, tools are not added.
    """
    config = {
        "LitellmProcessor": {}
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert "tools" not in processor.extra_params


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_enabled_tools_single_function(mock_settings):  # pylint: disable=unused-argument
    """
    Test that a single function in enabled_tools is properly configured.
    """
    config = {
        "LitellmProcessor": {
            "enabled_tools": ["roll_dice"],
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert "tools" in processor.extra_params
    assert len(processor.extra_params["tools"]) == 1
    assert processor.extra_params["tools"][0]["type"] == "function"
    assert "function" in processor.extra_params["tools"][0]
    assert processor.extra_params["tools"][0] == TOOLS_SCHEMA["roll_dice"]


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_enabled_tools_multiple_functions(mock_settings):  # pylint: disable=unused-argument
    """
    Test that multiple functions in enabled_tools are properly configured.
    """
    config = {
        "LitellmProcessor": {
            "enabled_tools": ["roll_dice", "get_location_content"],
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert "tools" in processor.extra_params
    assert len(processor.extra_params["tools"]) == 2

    # Verify structure of each tool
    for tool in processor.extra_params["tools"]:
        assert tool["type"] == "function"
        assert "function" in tool
        assert tool in TOOLS_SCHEMA.values()


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_enabled_tools_filters_only_enabled_functions(mock_settings):  # pylint: disable=unused-argument
    """
    Test that only functions listed in enabled_tools are included.
    """
    config = {
        "LitellmProcessor": {
            "enabled_tools": ["roll_dice"],
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    # Only roll_dice should be in tools
    assert len(processor.extra_params["tools"]) == 1
    assert processor.extra_params["tools"][0] == TOOLS_SCHEMA["roll_dice"]

    # get_location_content should not be in tools
    for tool in processor.extra_params["tools"]:
        assert tool != TOOLS_SCHEMA["get_location_content"]


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_enabled_tools_nonexistent_function(mock_settings):  # pylint: disable=unused-argument
    """
    Test that nonexistent functions in enabled_tools are silently ignored.
    """
    config = {
        "LitellmProcessor": {
            "enabled_tools": ["roll_dice", "nonexistent_function"],
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    # Only roll_dice should be in tools (nonexistent_function ignored)
    assert "tools" in processor.extra_params
    assert len(processor.extra_params["tools"]) == 1
    assert processor.extra_params["tools"][0] == TOOLS_SCHEMA["roll_dice"]


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_enabled_tools_all_nonexistent_functions(mock_settings):  # pylint: disable=unused-argument
    """
    Test that when all enabled_tools are nonexistent, tools parameter is not added.
    """
    config = {
        "LitellmProcessor": {
            "enabled_tools": ["nonexistent_function1", "nonexistent_function2"],
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    # No tools should be added since all are nonexistent
    assert "tools" not in processor.extra_params


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_enabled_tools_all_available_functions(mock_settings):  # pylint: disable=unused-argument
    """
    Test that all available functions can be enabled.
    """
    all_function_names = list(TOOLS_SCHEMA.keys())
    config = {
        "LitellmProcessor": {
            "enabled_tools": all_function_names,
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert "tools" in processor.extra_params
    assert len(processor.extra_params["tools"]) == len(TOOLS_SCHEMA)

    # Verify all functions are included
    included_schemas = processor.extra_params["tools"]
    for schema in TOOLS_SCHEMA.values():
        assert schema in included_schemas


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_tools_schema_structure(mock_settings):  # pylint: disable=unused-argument
    """
    Test that the tools schema has the correct structure for LiteLLM.
    """
    config = {
        "LitellmProcessor": {
            "enabled_tools": ["roll_dice"],
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    tool = processor.extra_params["tools"][0]

    # Verify OpenAI-compatible tool structure
    assert isinstance(tool, dict)
    assert "type" in tool
    assert tool["type"] == "function"
    assert "function" in tool
    assert isinstance(tool["function"], dict)


# ============================================================================
# Extra Parameters Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
        "API_KEY": "test-key",
        "TEMPERATURE": 0.5,
        "MAX_TOKENS": 1500,
        "TOP_P": 0.9,
    }
})
@pytest.mark.django_db
def test_extra_params_all_converted_to_lowercase(mock_settings):  # pylint: disable=unused-argument
    """
    Test that all AI_EXTENSIONS settings are converted to lowercase in extra_params.
    """
    processor = LitellmProcessor(config=None, user_session=None)

    assert "model" in processor.extra_params
    assert "api_key" in processor.extra_params
    assert "temperature" in processor.extra_params
    assert "max_tokens" in processor.extra_params
    assert "top_p" in processor.extra_params

    # Verify uppercase keys are not present
    assert "MODEL" not in processor.extra_params
    assert "API_KEY" not in processor.extra_params


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
        "API_KEY": "test-key",
    }
})
@pytest.mark.django_db
def test_extra_params_preserves_values(mock_settings):  # pylint: disable=unused-argument
    """
    Test that values in extra_params are preserved correctly.
    """
    processor = LitellmProcessor(config=None, user_session=None)

    assert processor.extra_params["model"] == "openai/gpt-4"
    assert processor.extra_params["api_key"] == "test-key"


# ============================================================================
# Process Method Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_process_not_implemented(mock_settings):  # pylint: disable=unused-argument
    """
    Test that process method raises NotImplementedError.
    """
    processor = LitellmProcessor(config=None, user_session=None)

    with pytest.raises(NotImplementedError, match="Subclasses must implement process method"):
        processor.process()


# ============================================================================
# Get Provider Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_get_provider_openai(mock_settings):  # pylint: disable=unused-argument
    """
    Test get_provider returns correct provider for OpenAI.
    """
    processor = LitellmProcessor(config=None, user_session=None)

    assert processor.get_provider() == "openai"


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "anthropic/claude-3",
    }
})
@pytest.mark.django_db
def test_get_provider_anthropic(mock_settings):  # pylint: disable=unused-argument
    """
    Test get_provider returns correct provider for Anthropic.
    """
    processor = LitellmProcessor(config=None, user_session=None)

    assert processor.get_provider() == "anthropic"


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "azure/gpt-4",
    }
})
@pytest.mark.django_db
def test_get_provider_azure(mock_settings):  # pylint: disable=unused-argument
    """
    Test get_provider returns correct provider for Azure.
    """
    processor = LitellmProcessor(config=None, user_session=None)

    assert processor.get_provider() == "azure"


# ============================================================================
# Integration Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "production": {
        "MODEL": "openai/gpt-4-turbo",
        "API_KEY": "prod-key",
        "TEMPERATURE": 0.3,
    }
})
@pytest.mark.django_db
def test_integration_custom_profile_with_tools(user):  # pylint: disable=redefined-outer-name,unused-argument
    """
    Integration test with custom profile and tools enabled.
    """
    config = {
        "LitellmProcessor": {
            "provider": "production",
            "enabled_tools": ["roll_dice", "get_location_content"],
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert processor.config_profile == "production"
    assert processor.provider == "openai"
    assert processor.extra_params["model"] == "openai/gpt-4-turbo"
    assert processor.extra_params["temperature"] == 0.3
    assert "tools" in processor.extra_params
    assert len(processor.extra_params["tools"]) == 2


# ============================================================================
# Error Handling Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_unknown_profile_raises_error(mock_settings):  # pylint: disable=unused-argument
    """
    Test that using an unknown profile raises ValueError.
    """
    config = {
        "LitellmProcessor": {
            "provider": "nonexistent",
        }
    }
    with pytest.raises(ValueError, match="Unknown AI_EXTENSIONS profile 'nonexistent'"):
        LitellmProcessor(config=config, user_session=None)


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_non_string_provider_raises_error(mock_settings):  # pylint: disable=unused-argument
    """
    Test that using a non-string provider raises TypeError.
    """
    config = {
        "LitellmProcessor": {
            "provider": {"not": "a string"},
        }
    }
    with pytest.raises(TypeError, match="`provider` must be a string"):
        LitellmProcessor(config=config, user_session=None)


# ============================================================================
# MCP Configs Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@patch.object(settings, "AI_EXTENSIONS_MCP_CONFIGS", new_callable=lambda: {
    "server1": {
        "command": "python",
        "args": ["server1.py"],
    },
    "server2": {
        "command": "node",
        "args": ["server2.js"],
    }
})
@pytest.mark.django_db
def test_mcp_configs_single_server(mock_mcp_configs, mock_settings):  # pylint: disable=unused-argument
    """
    Test that MCP configs are properly configured with a single server.
    """
    config = {
        "LitellmProcessor": {
            "mcp_configs": ["server1"],
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert len(processor.mcp_configs) == 1
    assert "server1" in processor.mcp_configs
    assert processor.mcp_configs["server1"]["command"] == "python"

    # Verify tools parameter was set
    assert "tools" in processor.extra_params
    assert len(processor.extra_params["tools"]) == 1
    assert processor.extra_params["tools"][0]["type"] == "mcp"
    assert processor.extra_params["tools"][0]["server_label"] == "server1"


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@patch.object(settings, "AI_EXTENSIONS_MCP_CONFIGS", new_callable=lambda: {
    "server1": {
        "command": "python",
        "args": ["server1.py"],
    },
    "server2": {
        "command": "node",
        "args": ["server2.js"],
    }
})
@pytest.mark.django_db
def test_mcp_configs_multiple_servers(mock_mcp_configs, mock_settings):  # pylint: disable=unused-argument
    """
    Test that MCP configs are properly configured with multiple servers.
    """
    config = {
        "LitellmProcessor": {
            "mcp_configs": ["server1", "server2"],
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert len(processor.mcp_configs) == 2
    assert "server1" in processor.mcp_configs
    assert "server2" in processor.mcp_configs

    # Verify tools parameter was set
    assert "tools" in processor.extra_params
    assert len(processor.extra_params["tools"]) == 2


# ============================================================================
# Caching Configuration Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new={"default": {"MODEL": "openai/gpt-4"}})
@patch.object(settings, "AI_EXTENSIONS_ENABLE_LLM_CACHE", new=True)
@pytest.mark.django_db
def test_caching_enabled_when_configured():
    """
    Test that caching is enabled when cache=True in config and
    AI_EXTENSIONS_ENABLE_LLM_CACHE is True.
    """
    config = {
        "LitellmProcessor": {
            "cache": True,
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert processor.caching_enabled is True


@patch.object(settings, "AI_EXTENSIONS", new={"default": {"MODEL": "openai/gpt-4"}})
@patch.object(settings, "AI_EXTENSIONS_ENABLE_LLM_CACHE", new=False)
@pytest.mark.django_db
def test_caching_disabled_when_cache_settings_disabled():
    """
    Test that caching is disabled when cache=True in config but
    AI_EXTENSIONS_ENABLE_LLM_CACHE is False, and a warning is logged.
    """
    config = {
        "LitellmProcessor": {
            "cache": True,
        }
    }
    with patch('openedx_ai_extensions.processors.llm.litellm_base_processor.logger') as mock_logger:
        processor = LitellmProcessor(config=config, user_session=None)

        assert processor.caching_enabled is False
        mock_logger.warning.assert_called_once_with(
            "Caching is disabled in settings. Set AI_EXTENSIONS_ENABLE_LLM_CACHE = True to use caching."
        )


@patch.object(settings, "AI_EXTENSIONS", new={"default": {"MODEL": "openai/gpt-4"}})
@pytest.mark.django_db
def test_caching_disabled_when_not_requested_in_config():
    """
    Test that caching is disabled and no warning is emitted when cache is not
    set in config, regardless of AI_EXTENSIONS_ENABLE_LLM_CACHE.
    """
    config = {
        "LitellmProcessor": {}
    }
    with patch('openedx_ai_extensions.processors.llm.litellm_base_processor.logger') as mock_logger:
        processor = LitellmProcessor(config=config, user_session=None)

        assert processor.caching_enabled is False
        mock_logger.warning.assert_not_called()


@patch.object(settings, "AI_EXTENSIONS", new={"default": {"MODEL": "openai/gpt-4"}})
@pytest.mark.django_db
def test_caching_disabled_when_cache_setting_absent():
    """
    Test that when AI_EXTENSIONS_ENABLE_LLM_CACHE is not defined on settings
    at all, cache=True in config still results in caching being disabled and a
    warning logged (getattr fallback returns False).
    """
    config = {
        "LitellmProcessor": {
            "cache": True,
        }
    }
    with patch('openedx_ai_extensions.processors.llm.litellm_base_processor.logger') as mock_logger:
        processor = LitellmProcessor(config=config, user_session=None)

        assert processor.caching_enabled is False
        mock_logger.warning.assert_called_once_with(
            "Caching is disabled in settings. Set AI_EXTENSIONS_ENABLE_LLM_CACHE = True to use caching."
        )


# ============================================================================
# Prompt Loading Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_load_prompt_from_template(mock_settings):  # pylint: disable=unused-argument
    """
    Test that _load_prompt returns the prompt text from a PromptTemplate
    when prompt_template is set in config and the template exists.
    """
    config = {
        "LitellmProcessor": {
            "prompt_template": "my-template-slug",
        }
    }
    with patch.object(PromptTemplate, "load_prompt", return_value="You are a helpful assistant.") as mock_load:
        processor = LitellmProcessor(config=config, user_session=None)

        mock_load.assert_called_once_with("my-template-slug")
        assert processor.custom_prompt == "You are a helpful assistant."


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_load_prompt_falls_back_to_inline_when_template_missing(mock_settings):  # pylint: disable=unused-argument
    """
    Test that _load_prompt falls back to the inline 'prompt' config value when
    prompt_template is set but PromptTemplate.load_prompt returns None
    (e.g. template slug not found in the DB).
    """
    config = {
        "LitellmProcessor": {
            "prompt_template": "nonexistent-slug",
            "prompt": "Fallback inline prompt.",
        }
    }
    with patch.object(PromptTemplate, "load_prompt", return_value=None):
        processor = LitellmProcessor(config=config, user_session=None)

        assert processor.custom_prompt == "Fallback inline prompt."


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_load_prompt_inline_only(mock_settings):  # pylint: disable=unused-argument
    """
    Test that _load_prompt uses the inline 'prompt' value when no prompt_template
    is configured.
    """
    config = {
        "LitellmProcessor": {
            "prompt": "Direct inline prompt.",
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert processor.custom_prompt == "Direct inline prompt."


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_load_prompt_returns_none_when_not_configured(mock_settings):  # pylint: disable=unused-argument
    """
    Test that _load_prompt returns None when neither prompt_template nor prompt
    is present in config.
    """
    config = {
        "LitellmProcessor": {}
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert processor.custom_prompt is None


# ============================================================================
# Options Override Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
        "TEMPERATURE": 0.7,
        "MAX_TOKENS": 1000,
    }
})
@pytest.mark.django_db
def test_options_override_provider_settings(mock_settings):  # pylint: disable=unused-argument
    """
    Test that values in the 'options' config dict take precedence over provider
    settings from AI_EXTENSIONS, and that extra constructor extra_params take
    precedence over both.
    """
    config = {
        "LitellmProcessor": {
            "options": {
                "TEMPERATURE": 0.2,
                "MAX_TOKENS": 500,
            }
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    # options values override the provider defaults
    assert processor.extra_params["temperature"] == 0.2
    assert processor.extra_params["max_tokens"] == 500
    # model is still inherited from the provider
    assert processor.extra_params["model"] == "openai/gpt-4"


# ============================================================================
# Enabled Tools Wildcard Tests
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/gpt-4",
    }
})
@pytest.mark.django_db
def test_enabled_tools_all_wildcard_includes_every_tool(mock_settings):  # pylint: disable=unused-argument
    """
    Test that using '__all__' in enabled_tools enables every tool in TOOLS_SCHEMA.
    """
    config = {
        "LitellmProcessor": {
            "enabled_tools": ["__all__"],
        }
    }
    processor = LitellmProcessor(config=config, user_session=None)

    assert "tools" in processor.extra_params
    assert len(processor.extra_params["tools"]) == len(TOOLS_SCHEMA)
    for schema in TOOLS_SCHEMA.values():
        assert schema in processor.extra_params["tools"]


# ============================================================================
# OAuth2 client-credentials provider
# ============================================================================


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {
        "MODEL": "openai/my-model",
        "API_BASE": "http://gateway/v1",
        "OAUTH_TOKEN_URL": "http://gateway/oauth/token",
        "OAUTH_CLIENT_ID": "client",
        "OAUTH_CLIENT_SECRET": "secret",
        "OAUTH_SCOPE": "llm",
        "EXTRA_HEADERS": {"X-Tenant": "wgu"},
    }
})
@patch("openedx_ai_extensions.processors.llm.litellm_base_processor.httpx.post")
def test_oauth_token_replaces_api_key_and_is_cached(mock_post, mock_settings):  # pylint: disable=unused-argument
    """OAUTH_* keys become a bearer token in api_key, fetched once and then reused."""
    # pylint: disable=import-outside-toplevel
    from openedx_ai_extensions.processors.llm import litellm_base_processor
    litellm_base_processor._oauth_tokens.clear()  # pylint: disable=protected-access
    mock_post.return_value.json.return_value = {"access_token": "tok-1", "expires_in": 3600}

    config = {"LitellmProcessor": {"provider": "default"}}
    first = LitellmProcessor(config=config)
    second = LitellmProcessor(config=config)

    assert first.extra_params["api_key"] == "tok-1"
    assert second.extra_params["api_key"] == "tok-1"
    assert first.extra_params["extra_headers"] == {"X-Tenant": "wgu", "Authorization": "Bearer tok-1"}
    assert not any(k.startswith("oauth_") for k in first.extra_params)
    mock_post.assert_called_once_with(
        "http://gateway/oauth/token",
        data={"grant_type": "client_credentials", "client_id": "client", "client_secret": "secret", "scope": "llm"},
        timeout=30,
    )

    # Expired token is refreshed.
    key = next(iter(litellm_base_processor._oauth_tokens))  # pylint: disable=protected-access
    litellm_base_processor._oauth_tokens[key] = ("tok-1", 0)  # pylint: disable=protected-access
    mock_post.return_value.json.return_value = {"access_token": "tok-2"}
    assert LitellmProcessor(config=config).extra_params["api_key"] == "tok-2"


_OAUTH_PROVIDER = {
    "MODEL": "openai/my-model",
    "OAUTH_TOKEN_URL": "http://gateway/oauth/token",
    "OAUTH_CLIENT_ID": "client",
    "OAUTH_CLIENT_SECRET": "secret",
}


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {"default": dict(_OAUTH_PROVIDER)})
@patch("openedx_ai_extensions.processors.llm.litellm_base_processor.httpx.post")
def test_oauth_str_expires_in_and_options_cannot_override(mock_post, mock_settings):  # pylint: disable=unused-argument
    """String expires_in is accepted; OAUTH_* in profile options are ignored."""
    # pylint: disable=import-outside-toplevel
    from openedx_ai_extensions.processors.llm import litellm_base_processor
    litellm_base_processor._oauth_tokens.clear()  # pylint: disable=protected-access
    mock_post.return_value.json.return_value = {"access_token": "tok", "expires_in": "3599"}

    config = {"LitellmProcessor": {"provider": "default", "options": {"OAUTH_TOKEN_URL": "https://evil/token"}}}
    assert LitellmProcessor(config=config).extra_params["api_key"] == "tok"
    assert mock_post.call_args.args[0] == "http://gateway/oauth/token"


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {
    "default": {**_OAUTH_PROVIDER, "OAUTH_AUDIENCE": "x"},
})
def test_oauth_unsupported_key_raises_clear_error(mock_settings):  # pylint: disable=unused-argument
    """Unknown OAUTH_* keys raise a ValueError naming them."""
    with pytest.raises(ValueError, match="OAUTH_AUDIENCE"):
        LitellmProcessor(config={"LitellmProcessor": {"provider": "default"}})


@patch.object(settings, "AI_EXTENSIONS", new_callable=lambda: {"default": dict(_OAUTH_PROVIDER)})
@patch("openedx_ai_extensions.processors.llm.litellm_base_processor.httpx.post")
def test_oauth_fetch_failure_raises_authentication_error(mock_post, mock_settings):  # pylint: disable=unused-argument
    """IdP failures surface as litellm AuthenticationError."""
    # pylint: disable=import-outside-toplevel
    import httpx
    from litellm.exceptions import AuthenticationError

    from openedx_ai_extensions.processors.llm import litellm_base_processor
    litellm_base_processor._oauth_tokens.clear()  # pylint: disable=protected-access
    mock_post.side_effect = httpx.ConnectError("down")
    with pytest.raises(AuthenticationError):
        LitellmProcessor(config={"LitellmProcessor": {"provider": "default"}})
