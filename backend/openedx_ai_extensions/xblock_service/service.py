"""
The ``ai_extensions`` XBlock runtime service.

Proof of concept for entry-point based service registration (ADR-0011). The
XBlock runtime instantiates this class as
``AIExtensionsService(runtime=runtime, xblock=block)`` when a block that
declared ``@XBlock.needs("ai_extensions")`` / ``@XBlock.wants("ai_extensions")``
calls ``self.runtime.service(self, "ai_extensions")``.

This module must not import ``xblock``: the provider contract is only "a
class instantiable with ``runtime=`` and ``xblock=`` keyword arguments", so
the plugin stays decoupled from the XBlock library version shipped by the
platform.
"""

import copy
import json
import logging

from litellm import responses

logger = logging.getLogger(__name__)


class AIExtensionsService:
    """Facade giving XBlocks access to AI workflow profiles."""

    def __init__(self, **kwargs):
        self.runtime = kwargs.get("runtime")
        self.xblock = kwargs.get("xblock")

    @property
    def usage_key(self):
        """The usage key of the calling block, or None if unavailable."""
        scope_ids = getattr(self.xblock, "scope_ids", None)
        return getattr(scope_ids, "usage_id", None)

    @property
    def course_key(self):
        """The learning context (course) key of the calling block, or None."""
        return getattr(self.usage_key, "context_key", None)

    @property
    def user_id(self):
        """The runtime user id the block is bound to, or None."""
        scope_ids = getattr(self.xblock, "scope_ids", None)
        return getattr(scope_ids, "user_id", None)

    def run_profile(self, profile_id, user_input, content_patch=None, location_id=None, action="run"):
        """Run a profile with optional request-scoped configuration overrides."""
        if content_patch is not None and not isinstance(content_patch, dict):
            raise TypeError("content_patch must be a dict")

        # Import lazily so entry-point discovery does not require initialized Django apps.
        from django.conf import settings  # pylint: disable=import-outside-toplevel
        from django.contrib.auth import get_user_model  # pylint: disable=import-outside-toplevel
        from openedx_ai_extensions.workflows.models import (  # pylint: disable=import-outside-toplevel
            AIWorkflowProfile,
            AIWorkflowScope,
        )
        from openedx_ai_extensions.workflows.template_utils import (  # pylint: disable=import-outside-toplevel
            merge_template_with_patch,
        )

        if self.user_id is None:
            raise ValueError("A runtime user is required to run an AI workflow profile")
        user = get_user_model().objects.get(id=self.user_id)
        profile = AIWorkflowProfile.objects.get(slug=profile_id)

        location = location_id or self.usage_key
        course_key = getattr(location, "context_key", None) or self.course_key
        context = {
            "course_id": str(course_key) if course_key else None,
            "location_id": str(location) if location else None,
        }

        # Sessions require a persistent scope. Keep one internal scope per profile/course;
        # the session's usage key still isolates each block's conversation.
        scope, _ = AIWorkflowScope.objects.get_or_create(
            profile=profile,
            course_id=course_key,
            location_regex=None,
            ui_slot_selector_id="xblock",
            service_variant=getattr(settings, "SERVICE_VARIANT", "lms"),
            defaults={"enabled": True},
        )

        if content_patch:
            profile = copy.copy(profile)
            profile.content_patch = json.dumps(
                merge_template_with_patch(profile.content_patch_dict, content_patch)
            )
            profile.__dict__.pop("config", None)

        scope.profile = profile
        scope.location_id = context["location_id"]
        return scope.execute(
            user_input=user_input,
            action=action,
            user=user,
            running_context=context,
        )
