"""
Common settings for the openedx_ai_extensions application.
"""

import logging
from pathlib import Path

from event_routing_backends.utils.settings import event_tracking_backends_config

from openedx_ai_extensions.xapi.constants import ALL_EVENTS

logger = logging.getLogger(__name__)


DEFAULT_OPENAI_MODEL = "openai/gpt-5.4-mini"
DEFAULT_ANTHROPIC_MODEL = "anthropic/claude-haiku-4-5"
DEFAULT_GEMINI_MODEL = "gemini/gemini-3.1-flash-lite"

DEFAULT_FIELD_FILTERS = {
    "allowed_fields": [
        "name",
        "display_name",
        "tags",
        "title",
        "format",
        "text",
        "type",
        "due",
        "source_file",
        "data",
        "graded",
    ],
    "allowed_field_substrings": [
        "description",
        "name",
    ],
}

BASE_DIR = Path(__file__).resolve().parent.parent


def plugin_settings(settings):
    """
    Add plugin settings to main settings object.

    Args:
        settings (dict): Django settings object
    """

    if not hasattr(settings, "AI_EXTENSIONS_MCP_CONFIGS"):
        # Here we cannot update AI_EXTENSIONS_MCP_CONFIGS if we're already setting it with Tutor configs
        # because 'openedx-common-settings' will override it
        settings.AI_EXTENSIONS_MCP_CONFIGS = {}

    # -------------------------
    # Edxapp wrapper settings
    # -------------------------
    settings.CONTENT_LIBRARIES_MODULE_BACKEND = (
        "openedx_ai_extensions.edxapp_wrapper.backends.content_libraries_module_t_v1"
    )
    settings.STUDENT_MODULE_BACKEND = (
        "openedx_ai_extensions.edxapp_wrapper.backends.student_module_t_v1"
    )

    # -------------------------
    # Settings based config router
    # -------------------------

    if not hasattr(settings, "WORKFLOW_TEMPLATE_DIRS"):
        settings.WORKFLOW_TEMPLATE_DIRS = []

    profile_dir = BASE_DIR / "workflows" / "profiles"
    if profile_dir not in settings.WORKFLOW_TEMPLATE_DIRS:
        settings.WORKFLOW_TEMPLATE_DIRS.append(profile_dir)

    # -------------------------
    # ThreadedOrchestrator
    # -------------------------
    # This prevents context window from growing too large while maintaining conversation continuity
    if not hasattr(settings, "AI_EXTENSIONS_MAX_CONTEXT_MESSAGES"):
        settings.AI_EXTENSIONS_MAX_CONTEXT_MESSAGES = 3

    # -------------------------
    # Caching
    # -------------------------
    # Toggle LLM-level response caching (identical prompt+model pairs served
    # from cache).  Set AI_EXTENSIONS_ENABLE_LLM_CACHE = True to activate,
    # then configure the backend via AI_EXTENSIONS_LLM_CACHE.
    #
    # Supported types mirror LiteLLM: "redis", "redis-semantic", "s3",
    # "disk", "in-memory".
    #
    # Example for Redis:
    #   AI_EXTENSIONS_ENABLE_LLM_CACHE = True
    #   AI_EXTENSIONS_LLM_CACHE = {
    #       "type": "redis",
    #       "host": "localhost",
    #       "port": 6379,
    #       "password": "...",  # if the server requires one
    #       "ttl": 259200,  # 72 hours
    #   }
    if not hasattr(settings, "AI_EXTENSIONS_ENABLE_LLM_CACHE"):
        settings.AI_EXTENSIONS_ENABLE_LLM_CACHE = False
    if not hasattr(settings, "AI_EXTENSIONS_LLM_CACHE"):
        settings.AI_EXTENSIONS_LLM_CACHE = {}

    # -------------------------
    # Default field filters
    # -------------------------
    if not hasattr(settings, "AI_EXTENSIONS_FIELD_FILTERS"):
        settings.AI_EXTENSIONS_FIELD_FILTERS = DEFAULT_FIELD_FILTERS.copy()

    # -------------------------
    # xAPI Event Tracking
    # -------------------------
    # Whitelist AI workflow events for use with event routing backends xAPI backend.
    # If these settings don't already exist, it means event routing is not running.
    if not hasattr(settings, 'EVENT_TRACKING_BACKENDS_ALLOWED_XAPI_EVENTS'):
        settings.EVENT_TRACKING_BACKENDS_ALLOWED_XAPI_EVENTS = []
    if not hasattr(settings, 'EVENT_TRACKING_BACKENDS_ALLOWED_CALIPER_EVENTS'):
        settings.EVENT_TRACKING_BACKENDS_ALLOWED_CALIPER_EVENTS = []

    # Add all AI workflow events to the xAPI allowlist
    settings.EVENT_TRACKING_BACKENDS_ALLOWED_XAPI_EVENTS += ALL_EVENTS

    # Configure event tracking backends using the event routing backend utility
    # Only do this if EVENT_TRACKING_BACKENDS exists (i.e., we're in an Open edX environment, not tests)
    if hasattr(settings, 'EVENT_TRACKING_BACKENDS') and settings.EVENT_TRACKING_BACKENDS:
        settings.EVENT_TRACKING_BACKENDS.update(event_tracking_backends_config(
            settings,
            settings.EVENT_TRACKING_BACKENDS_ALLOWED_XAPI_EVENTS,
            settings.EVENT_TRACKING_BACKENDS_ALLOWED_CALIPER_EVENTS,
        ))

    if (hasattr(settings, 'AI_EXTENSIONS_ENABLE_EVENT_BUS_CONSUMER') and
            settings.AI_EXTENSIONS_ENABLE_EVENT_BUS_CONSUMER):
        if not getattr(settings, 'EVENT_BUS_CONSUMER', None):
            settings.EVENT_BUS_CONSUMER = "edx_event_bus_redis.RedisEventConsumer"

        consumer_config = getattr(settings, 'EVENT_BUS_CONSUMER_CONFIG', {})
        event_type = "org.openedx.ai_extensions.orchestration.requested.v1"
        topic = "ai-orchestration-requests"
        consumer_config.setdefault(event_type, {}).setdefault(topic, {
            "group_id": "ai-extensions-orchestrator",
            "enabled": True,
        })
        settings.EVENT_BUS_CONSUMER_CONFIG = consumer_config

    if hasattr(settings, "AI_EXTENSIONS"):
        configs = getattr(settings, "AI_EXTENSIONS", {})
        if "openai" in configs and "MODEL" not in configs["openai"]:
            configs["openai"]["MODEL"] = DEFAULT_OPENAI_MODEL
        if "anthropic" in configs and "MODEL" not in configs["anthropic"]:
            configs["anthropic"]["MODEL"] = DEFAULT_ANTHROPIC_MODEL
        if "gemini" in configs and "MODEL" not in configs["gemini"]:
            configs["gemini"]["MODEL"] = DEFAULT_GEMINI_MODEL
