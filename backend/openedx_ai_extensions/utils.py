"""
Utility functions for Open edX AI Extensions.
"""

import copy
from types import GeneratorType

# Standardized error message for mid-stream failures.
# This MUST match the frontend's ERROR_MESSAGES.streaming_failed for consistency.
STREAMING_FAILED_MESSAGE = "The AI service encountered an error while generating the response. Please try again."


def normalize_input_to_text(input_data) -> str:
    """
    Coerce input_data to a plain string suitable for use as message content.

    Handles: str, dict with 'text' key, other dicts (JSON-serialised), None.
    """
    if isinstance(input_data, str):
        return input_data
    if isinstance(input_data, dict):
        return input_data.get("text") or ""
    if input_data is None:
        return ""
    return str(input_data)


def is_generator(result):
    """
    Check if the given object is a generator.

    Args:
        result (Any): The object to check.

    Returns:
        bool: True if the object is an instance of GeneratorType, False otherwise.
    """
    return isinstance(result, GeneratorType)


# Keys whose values must never be exposed to the frontend.
_SENSITIVE_KEYS = frozenset({
    "api_key",
    "apikey",
    "secret",
    "password",
    "token",
})


def redact_sensitive_config(config):
    """
    Return a deep copy of config with sensitive leaf values redacted.

    Recursively walks nested dicts and lists. Any dict key that matches
    a name in ``_SENSITIVE_KEYS`` (case-insensitive) has its value replaced
    with the string ``"[REDACTED]"``.

    Args:
        config (dict): Workflow effective configuration dict.

    Returns:
        dict: New dict with sensitive values replaced.
    """
    config_copy = copy.deepcopy(config)
    return _redact_node(config_copy)


def _redact_node(node):
    """
    Recursively redact sensitive keys from a dict or list node.

    Args:
        node: A dict, list, or scalar value.

    Returns:
        The node with sensitive values replaced.
    """
    if isinstance(node, dict):
        for key in node:
            if key.lower() in _SENSITIVE_KEYS:
                node[key] = "[REDACTED]"
            else:
                node[key] = _redact_node(node[key])
    elif isinstance(node, list):
        for i, item in enumerate(node):
            node[i] = _redact_node(item)
    return node
