"""
Tests for the LLM cache setup in the app config.
"""
from unittest.mock import patch

from django.apps import apps
from django.test import override_settings


@override_settings(
    AI_EXTENSIONS_ENABLE_LLM_CACHE=True,
    AI_EXTENSIONS_LLM_CACHE={"type": "redis", "host": "redis.example.com", "password": "s3cret"},
)
def test_failed_cache_setup_does_not_log_the_password(caplog):
    """
    The config is logged to help debugging, without its password.
    """
    with patch("litellm.Cache", side_effect=ValueError("no such cache")):
        apps.get_app_config("openedx_ai_extensions")._configure_llm_cache()  # pylint: disable=protected-access

    assert "Failed to initialise LiteLLM cache" in caplog.text
    assert "redis.example.com" in caplog.text
    assert "s3cret" not in caplog.text
