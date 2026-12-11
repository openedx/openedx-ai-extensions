"""Tests for the ``ai_extensions`` XBlock runtime service PoC (ADR-0011)."""

from unittest.mock import MagicMock, Mock, patch

import pytest
from django.contrib.auth import get_user_model

from openedx_ai_extensions.workflows.models import AIWorkflowProfile, AIWorkflowScope
from openedx_ai_extensions.xblock_service import AIExtensionsService


def make_block(usage_key="block-v1:org+course+run+type@problem+block@1",
               context_key="course-v1:org+course+run",
               user_id=42):
    """Build a mock XBlock exposing the scope_ids attributes the service reads."""
    usage_id = MagicMock()
    usage_id.context_key = context_key
    usage_id.__str__.return_value = usage_key
    block = Mock()
    block.scope_ids.usage_id = usage_id
    block.scope_ids.user_id = user_id
    return block


def test_service_instantiates_with_runtime_contract():
    runtime = Mock()
    block = make_block()
    service = AIExtensionsService(runtime=runtime, xblock=block)
    assert service.runtime is runtime
    assert service.xblock is block


@patch("openedx_ai_extensions.xblock_service.service.responses")
def test_get_response_calls_responses_api(mock_responses):
    mock_responses.return_value = Mock(output=[
        Mock(type="message", content=[Mock(type="output_text", text="AI feedback")]),
    ])
    service = AIExtensionsService()

    result = service.get_response("test-key", "gpt-4o", "Evaluate this answer", "My answer")

    assert result == "AI feedback"
    mock_responses.assert_called_once_with(
        api_key="test-key",
        model="gpt-4o",
        instructions="Evaluate this answer",
        input="My answer",
    )


def make_profile(slug="xblock-test", base_filepath="base/mocked_llm_completion.json", content_patch=""):
    """Create a workflow profile backed by a bundled template."""
    return AIWorkflowProfile.objects.create(
        slug=slug,
        base_filepath=base_filepath,
        content_patch=content_patch,
    )


@pytest.mark.django_db
def test_run_profile_executes_workflow_with_block_location():
    user = get_user_model().objects.create_user(username="xblock-service")
    profile = make_profile()
    service = AIExtensionsService(runtime=Mock(), xblock=make_block(user_id=user.id))
    scope = Mock()
    expected = {"response": "AI result", "status": "completed"}
    scope.execute.return_value = expected

    with patch.object(AIWorkflowScope.objects, "get_or_create", return_value=(scope, True)) as get_scope:
        result = service.run_profile(profile.slug, "hello", location_id=service.usage_key)

    assert result is expected
    get_scope.assert_called_once_with(
        profile=profile,
        course_id=service.course_key,
        location_regex=None,
        ui_slot_selector_id="xblock",
        service_variant="lms",
        defaults={"enabled": True},
    )
    assert scope.location_id == str(service.usage_key)
    scope.execute.assert_called_once_with(
        user_input="hello",
        action="run",
        user=user,
        running_context={
            "course_id": str(service.course_key),
            "location_id": str(service.usage_key),
        },
    )


@pytest.mark.django_db
def test_run_profile_applies_request_patch_without_saving_profile():
    user = get_user_model().objects.create_user(username="xblock-patch")
    original_patch = '{"processor_config": {"LLMProcessor": {"provider": "default"}}}'
    profile = make_profile(
        base_filepath="examples/openai/chat.json",
        content_patch=original_patch,
    )
    original_config = profile.config
    service = AIExtensionsService(runtime=Mock(), xblock=make_block(user_id=user.id))
    scope = Mock()

    with patch.object(AIWorkflowScope.objects, "get_or_create", return_value=(scope, True)):
        service.run_profile(
            profile.slug,
            "hello",
            content_patch={
                "processor_config": {
                    "LLMProcessor": {"prompt": "Evaluate this", "stream": False},
                },
            },
        )

    patched_profile = scope.profile
    assert patched_profile.pk == profile.pk
    assert patched_profile is not profile
    assert patched_profile.config["processor_config"]["LLMProcessor"] == {
        **original_config["processor_config"]["LLMProcessor"],
        "prompt": "Evaluate this",
        "stream": False,
    }
    profile.refresh_from_db()
    assert profile.content_patch == original_patch


@pytest.mark.django_db
def test_run_profile_calls_real_orchestrator():
    user = get_user_model().objects.create_user(username="xblock-orchestrator")
    profile = make_profile()
    service = AIExtensionsService(runtime=Mock(), xblock=make_block(user_id=user.id))

    result = service.run_profile(profile.slug, "hello")

    assert result["status"] == "completed"
    assert "Mock response for run" in result["response"]
    assert AIWorkflowScope.objects.filter(profile=profile, ui_slot_selector_id="xblock").count() == 1


def test_run_profile_requires_runtime_user():
    service = AIExtensionsService()

    with pytest.raises(ValueError, match="A runtime user is required"):
        service.run_profile("p1", "input")


def test_run_profile_rejects_non_dict_content_patch():
    service = AIExtensionsService()

    with pytest.raises(TypeError, match="content_patch must be a dict"):
        service.run_profile("p1", "input", content_patch="not-a-dict")


def test_entry_point_target_is_importable():
    # Guards the setup.py entry point target string.
    from openedx_ai_extensions.xblock_service import service as service_module
    assert service_module.AIExtensionsService is AIExtensionsService
