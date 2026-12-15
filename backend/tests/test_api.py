"""
Tests for the `openedx-ai-extensions` API endpoints.
"""

import json
import sys
from unittest.mock import MagicMock, Mock, patch

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.urls import reverse
from opaque_keys.edx.keys import CourseKey
from opaque_keys.edx.locator import BlockUsageLocator
from rest_framework.exceptions import ParseError
from rest_framework.test import APIClient, APIRequestFactory

# Mock the submissions module before any imports that depend on it
sys.modules["submissions"] = MagicMock()
sys.modules["submissions.api"] = MagicMock()

from openedx_ai_extensions.api.v1.workflows.permissions import (  # noqa: E402 pylint: disable=wrong-import-position
    CourseStaffPermission,
    get_context_from_request,
)
from openedx_ai_extensions.api.v1.workflows.serializers import (  # noqa: E402 pylint: disable=wrong-import-position
    AIWorkflowProfileListSerializer,
    AIWorkflowProfileSerializer,
    AIWorkflowScopeSerializer,
    PromptTemplateSerializer,
    redact_sensitive_config,
)
from openedx_ai_extensions.api.v1.workflows.views import (  # noqa: E402 pylint: disable=wrong-import-position
    AIWorkflowProfilesListView,
    AIWorkflowProfileView,
)
from openedx_ai_extensions.decorators import handle_ai_errors  # noqa: E402 pylint: disable=wrong-import-position
from openedx_ai_extensions.models import PromptTemplate  # noqa: E402 pylint: disable=wrong-import-position
from openedx_ai_extensions.workflows.models import (  # noqa: E402 pylint: disable=wrong-import-position
    AIWorkflowProfile,
    AIWorkflowScope,
)

User = get_user_model()


@pytest.fixture
def api_client():
    """
    Return a REST framework API client.
    """
    return APIClient()


@pytest.fixture
def user():
    """
    Create and return a test user.
    """
    return User.objects.create_user(
        username="testuser", email="testuser@example.com", password="password123"
    )


@pytest.fixture
def staff_user():
    """
    Create and return a test staff user.
    """
    return User.objects.create_user(
        username="staffuser",
        email="staffuser@example.com",
        password="password123",
        is_staff=True,
    )


@pytest.fixture
def course_key():
    """
    Create and return a test course key.
    """
    return CourseKey.from_string("course-v1:edX+DemoX+Demo_Course")


@pytest.fixture
def workflow_profile(db):  # pylint: disable=unused-argument
    """
    Create a real AIWorkflowProfile for tests.
    """
    profile = AIWorkflowProfile.objects.create(
        slug="test-summarize",
        description="Test summarization workflow",
        base_filepath="base/default.json",
        content_patch='{}'
    )
    return profile


@pytest.fixture
def workflow_scope(workflow_profile, course_key):  # pylint: disable=redefined-outer-name
    """
    Create a mock workflow scope for unit tests.
    """
    scope = AIWorkflowScope.objects.create(
        location_regex=".*test_unit.*",
        course_id=course_key,
        service_variant="lms",
        profile=workflow_profile,
        enabled=True,
        ui_slot_selector_id="test-slot",
    )
    return scope


# ============================================================================
# Integration Tests - Full HTTP Stack
# ============================================================================


@pytest.mark.django_db
def test_api_urls_are_registered():
    """
    Test that the API URLs are properly registered and accessible.
    """
    # Test that the v1 workflows URL can be reversed
    url = reverse("openedx_ai_extensions:api:v1:aiext_workflows")
    assert url == "/openedx-ai-extensions/v1/workflows/"

    # Test that the v1 config URL can be reversed
    config_url = reverse("openedx_ai_extensions:api:v1:aiext_ui_config")
    assert config_url == "/openedx-ai-extensions/v1/profile/"


@pytest.mark.django_db
def test_workflows_endpoint_requires_authentication(api_client):  # pylint: disable=redefined-outer-name
    """
    Test that the workflows endpoint requires authentication.
    """
    url = reverse("openedx_ai_extensions:api:v1:aiext_workflows")

    # DRF IsAuthenticated with SessionAuthentication returns 403 (no WWW-Authenticate challenge)
    response = api_client.post(url, {}, format="json")
    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_workflows_post_with_authentication(api_client, course_key):  # pylint: disable=redefined-outer-name
    """
    Test POST request to workflows endpoint with authentication.
    """
    api_client.login(username="testuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_workflows")

    # Create a proper BlockUsageLocator for the locationId
    location = BlockUsageLocator(course_key, block_type="vertical", block_id="unit-123")

    payload = {
        "action": "summarize",
        "courseId": str(course_key),
        "context": {"locationId": str(location)},
        "user_input": {"text": "Explain quantum physics"},
        "requestId": "test-request-123",
    }

    response = api_client.post(url, payload, format="json")

    # Should return 200 or 500 depending on workflow execution
    assert response.status_code in [200, 400, 500]

    # Response should be JSON
    assert response["Content-Type"] == "application/json"

    # Check for expected fields in response
    data = response.json()
    assert "timestamp" in data
    # requestId and workflow_created may not be present if config not found


@pytest.mark.django_db
@pytest.mark.usefixtures("user", "course_key")
def test_workflows_get_with_authentication(api_client):  # pylint: disable=redefined-outer-name
    """
    Test GET request to workflows endpoint with authentication.
    """
    api_client.login(username="testuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_workflows")

    response = api_client.get(url)

    # Should return 405 (Method Not Allowed) since workflow view might not support GET
    assert response.status_code in [200, 400, 405, 500]


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_workflows_post_with_staff_user(api_client, course_key):  # pylint: disable=redefined-outer-name
    """
    Test POST request to workflows endpoint with staff user authentication.
    """
    api_client.login(username="staffuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_workflows")

    # Create a proper BlockUsageLocator for the locationId
    location = BlockUsageLocator(course_key, block_type="vertical", block_id="unit-456")

    payload = {
        "action": "analyze",
        "courseId": str(course_key),
        "context": {"locationId": str(location)},
        "user_input": {"text": "Analyze student performance"},
        "requestId": "staff-request-789",
    }

    response = api_client.post(url, payload, format="json")

    # Should return 200 or 500 depending on workflow execution
    assert response.status_code in [200, 400, 500]

    # Response should be JSON
    assert response["Content-Type"] == "application/json"


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_config_endpoint_get_with_action(api_client):  # pylint: disable=redefined-outer-name
    """
    Test GET request to config endpoint with required action parameter.
    """
    api_client.login(username="testuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_ui_config")

    # Test with action parameter and minimal context
    # Use dummy course key that won't match any config
    dummy_course = "course-v1:TestOrg+Test+Run"
    dummy_location = "block-v1:TestOrg+Test+Run+type@vertical+block@test"
    context = json.dumps({"courseId": dummy_course, "locationId": dummy_location})
    response = api_client.get(url, {"action": "summarize", "context": context})

    assert response.status_code in [200, 404]
    assert response["Content-Type"] == "application/json"

    data = response.json()
    # Config might not exist, so check for either valid response or no_config status
    if "status" in data and data["status"] == "no_config":
        # Expected when no config exists
        assert True
    elif response.status_code == 200 and "course_id" in data:
        # Check response structure if config exists
        assert "course_id" in data
        assert "ui_components" in data


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_config_endpoint_get_with_action_and_course(api_client, course_key):  # pylint: disable=redefined-outer-name
    """
    Test GET request to config endpoint with action and courseId parameters.
    """
    api_client.login(username="testuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_ui_config")

    # Put both course_id and location_id in the context JSON
    dummy_location = f"block-v1:{course_key}+type@vertical+block@test"
    context = json.dumps({"courseId": str(course_key), "locationId": dummy_location})
    response = api_client.get(
        url,
        {"action": "explain_like_five", "context": context},
    )

    assert response.status_code in [200, 404]

    data = response.json()
    # Config might not exist, so check for either valid response or no_config status
    if "status" in data and data["status"] == "no_config":
        # Expected when no config exists
        assert True
    elif response.status_code == 200 and "course_id" in data:
        assert data["course_id"] == str(course_key)
        assert "ui_components" in data


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_config_endpoint_ui_components_structure(api_client):  # pylint: disable=redefined-outer-name
    """
    Test that ui_components has the expected structure.
    """
    api_client.login(username="testuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_ui_config")

    dummy_course = "course-v1:TestOrg+Test+Run"
    dummy_location = "block-v1:TestOrg+Test+Run+type@vertical+block@test"
    context = json.dumps({"courseId": dummy_course, "locationId": dummy_location})
    response = api_client.get(url, {"action": "explain_like_five", "context": context})
    assert response.status_code in [200, 404]

    data = response.json()
    if response.status_code == 200 and "ui_components" in data:
        ui_components = data["ui_components"]

        # Check for request component
        assert "request" in ui_components
        assert "component" in ui_components["request"]
        assert "config" in ui_components["request"]

        # Verify component type
        assert ui_components["request"]["component"] == "AIRequestComponent"


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_config_endpoint_multi_scope_requires_ui_slot_selector_id(  # pylint: disable=redefined-outer-name
    api_client, course_key,
):
    """When no uiSlotSelectorId is sent, return no_config.

    ui_slot_selector_id is required for resolution. Without it, get_profile
    returns None immediately and the profile endpoint responds HTTP 200
    with status='no_config'.
    """
    api_client.login(username="testuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_ui_config")

    location = BlockUsageLocator(course_key, block_type="vertical", block_id="unit-ambiguous")

    profile_a = AIWorkflowProfile.objects.create(
        slug="api-multi-scope-a",
        description="A",
        base_filepath="base/default.json",
        content_patch="{}",
    )
    profile_b = AIWorkflowProfile.objects.create(
        slug="api-multi-scope-b",
        description="B",
        base_filepath="base/default.json",
        content_patch="{}",
    )

    AIWorkflowScope.objects.create(
        location_regex=r"unit-ambiguous$",
        course_id=course_key,
        service_variant="lms",
        profile=profile_a,
        enabled=True,
        ui_slot_selector_id="slot-a",
    )
    AIWorkflowScope.objects.create(
        location_regex=r"unit-ambiguous$",
        course_id=course_key,
        service_variant="lms",
        profile=profile_b,
        enabled=True,
        ui_slot_selector_id="slot-b",
    )

    context = json.dumps({"courseId": str(course_key), "locationId": str(location)})
    response = api_client.get(url, {"action": "explain_like_five", "context": context})

    # No uiSlotSelectorId → get_profile returns None immediately → 200 no_config
    assert response.status_code == 200
    data = response.json()
    assert data.get("status") == "no_config"


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_config_endpoint_multi_scope_with_selector_returns_200(  # pylint: disable=redefined-outer-name
    api_client, course_key,
):
    """When uiSlotSelectorId is provided, the matching selector scope is returned."""
    api_client.login(username="testuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_ui_config")

    location = BlockUsageLocator(course_key, block_type="vertical", block_id="unit-choose")

    profile_a = AIWorkflowProfile.objects.create(
        slug="api-multi-scope-choose-a",
        description="A",
        base_filepath="base/default.json",
        content_patch="{}",
    )
    profile_b = AIWorkflowProfile.objects.create(
        slug="api-multi-scope-choose-b",
        description="B",
        base_filepath="base/default.json",
        content_patch="{}",
    )

    AIWorkflowScope.objects.create(
        location_regex=r"unit-choose$",
        course_id=course_key,
        service_variant="lms",
        profile=profile_a,
        enabled=True,
        ui_slot_selector_id="slot-a",
    )
    AIWorkflowScope.objects.create(
        location_regex=r"unit-choose$",
        course_id=course_key,
        service_variant="lms",
        profile=profile_b,
        enabled=True,
        ui_slot_selector_id="slot-b",
    )

    context = json.dumps({
        "courseId": str(course_key),
        "locationId": str(location),
        "uiSlotSelectorId": "slot-b",
    })
    response = api_client.get(url, {"action": "explain_like_five", "context": context})

    assert response.status_code == 200
    data = response.json()
    assert data.get("course_id") == str(course_key)
    assert "ui_components" in data


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_workflows_post_with_invalid_json(api_client):  # pylint: disable=redefined-outer-name
    """
    Test POST request to workflows endpoint with invalid JSON.
    """
    api_client.login(username="testuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_workflows")

    # Send invalid JSON
    response = api_client.post(
        url, data="invalid json", content_type="application/json"
    )

    # ParseError is now mapped to 400 via handle_ai_errors
    assert response.status_code == 400
    data = response.json()
    assert "error" in data


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_workflows_post_with_empty_body(api_client):  # pylint: disable=redefined-outer-name
    """
    Test POST request to workflows endpoint with empty body.
    """
    api_client.login(username="testuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_workflows")

    response = api_client.post(url, {}, format="json")

    # Should handle empty body gracefully
    assert response.status_code in [200, 400, 500]


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_workflows_post_without_action(api_client, course_key):  # pylint: disable=redefined-outer-name
    """
    Test POST request to workflows endpoint without action field.
    """
    api_client.login(username="testuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_workflows")

    payload = {
        "courseId": str(course_key),
        "context": {"locationId": "unit-123"},
        "requestId": "test-request-456",
    }

    response = api_client.post(url, payload, format="json")

    # Should handle missing action
    assert response.status_code in [400, 500]


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_config_endpoint_without_authentication(api_client):  # pylint: disable=redefined-outer-name
    """
    Test that config endpoint requires authentication.
    """
    url = reverse("openedx_ai_extensions:api:v1:aiext_ui_config")

    response = api_client.get(url, {"action": "summarize", "context": "{}"})

    # Should require authentication (401 or 403)
    assert response.status_code in [401, 403]


# ============================================================================
# Unit Tests - Serializers
# ============================================================================


@pytest.mark.django_db
def test_serializer_serialize_config(course_key):  # pylint: disable=redefined-outer-name
    """
    Test AIWorkflowProfileSerializer serializes config correctly.
    """
    # Create a mock AIWorkflowScope with profile
    mock_profile = Mock()
    mock_profile.get_ui_components = Mock(return_value={"request": {"component": "TestComponent"}})

    mock_scope = Mock()
    mock_scope.profile = mock_profile
    mock_scope.course_id = course_key

    serializer = AIWorkflowProfileSerializer(mock_scope)
    data = serializer.data

    assert "course_id" in data
    assert "ui_components" in data


@pytest.mark.django_db
def test_serializer_get_ui_components():
    """
    Test serializer extracts ui_components from profile.
    """
    # Create a mock profile with ui components
    mock_profile = Mock()
    mock_profile.get_ui_components = Mock(return_value={"request": {"component": "TestComponent"}})

    # Create a mock AIWorkflowScope with profile
    mock_scope = Mock()
    mock_scope.profile = mock_profile

    serializer = AIWorkflowProfileSerializer(mock_scope)
    ui_components = serializer.get_ui_components(mock_scope)

    # UI components come from the profile's config
    assert isinstance(ui_components, dict)
    assert "request" in ui_components


@pytest.mark.django_db
def test_serializer_get_ui_components_empty_config():
    """
    Test serializer handles empty profile config.
    """
    # Create a mock profile with empty ui components
    mock_profile = Mock()
    mock_profile.get_ui_components = Mock(return_value={})

    # Create a mock AIWorkflowScope with profile
    mock_scope = Mock()
    mock_scope.profile = mock_profile

    serializer = AIWorkflowProfileSerializer(mock_scope)
    ui_components = serializer.get_ui_components(mock_scope)

    assert isinstance(ui_components, dict)
    assert ui_components == {}


@pytest.mark.django_db
def test_serializer_create_not_implemented():
    """
    Test that serializer.create raises NotImplementedError.
    """
    # Create a mock AIWorkflowScope with profile
    mock_scope = Mock()
    mock_scope.profile = Mock()
    mock_scope.profile.get_ui_components = Mock(return_value={})
    mock_scope.course_id = "test"

    serializer = AIWorkflowProfileSerializer(mock_scope)

    with pytest.raises(NotImplementedError) as exc_info:
        serializer.create({})

    assert "read-only" in str(exc_info.value)


@pytest.mark.django_db
def test_serializer_update_not_implemented():
    """
    Test that serializer.update raises NotImplementedError.
    """
    # Create a mock AIWorkflowScope with profile
    mock_scope = Mock()
    mock_scope.profile = Mock()
    mock_scope.profile.get_ui_components = Mock(return_value={})
    mock_scope.course_id = "test"

    serializer = AIWorkflowProfileSerializer(mock_scope)

    with pytest.raises(NotImplementedError) as exc_info:
        serializer.update(mock_scope, {})

    assert "read-only" in str(exc_info.value)


# ============================================================================
# Unit Tests - Views with Mocks
# ============================================================================


@pytest.mark.django_db
def test_generic_workflow_view_post_validation_error_unit():
    """
    Test AIGenericWorkflowView handles ValidationError (unit test).
    """
    # Skip this test as find_workflow_for_context no longer exists
    pytest.skip("find_workflow_for_context method no longer exists in new model structure")


@pytest.mark.django_db
def test_generic_workflow_view_post_general_exception_unit():
    """
    Test AIGenericWorkflowView handles general exceptions (unit test).
    """
    # Skip this test as find_workflow_for_context no longer exists
    pytest.skip("find_workflow_for_context method no longer exists in new model structure")


@pytest.mark.django_db
@patch("openedx_ai_extensions.api.v1.workflows.views.AIWorkflowScope.get_profile")
def test_workflow_config_view_get_not_found_unit(
    mock_get_profile, user  # pylint: disable=redefined-outer-name
):
    """
    Test AIWorkflowProfileView returns no_config status when no config found (unit test).
    """
    mock_get_profile.return_value = None

    factory = APIRequestFactory()
    request = factory.get(
        "/openedx-ai-extensions/v1/profile/",
        {"action": "nonexistent", "context": "{}"},
    )
    request.user = user

    view = AIWorkflowProfileView.as_view()
    response = view(request)

    assert response.status_code == 200
    response.render()  # Render template response
    data = json.loads(response.content)
    assert data["status"] == "no_config"
    assert "timestamp" in data


@pytest.mark.django_db
@patch("openedx_ai_extensions.api.v1.workflows.views.AIWorkflowScope.get_profile")
def test_workflow_config_view_get_with_location_id_unit(
    mock_get_profile, user, course_key  # pylint: disable=redefined-outer-name
):
    """
    Test AIWorkflowProfileView GET request with location_id in context (unit test).
    """
    # Create a mock profile with ui components
    mock_profile = Mock()
    mock_profile.get_ui_components = Mock(return_value={"request": {"component": "TestComponent"}})

    # Create a mock AIWorkflowScope with profile attribute
    mock_scope = Mock()
    mock_scope.profile = mock_profile
    mock_scope.course_id = course_key
    mock_get_profile.return_value = mock_scope

    location = BlockUsageLocator(course_key, block_type="vertical", block_id="unit-1")
    context_json = json.dumps({"locationId": str(location), "courseId": str(course_key)})

    factory = APIRequestFactory()
    request = factory.get(
        "/openedx-ai-extensions/v1/profile/",
        {
            "action": "summarize",
            "context": context_json,
        },
    )
    request.user = user

    view = AIWorkflowProfileView.as_view()
    response = view(request)

    assert response.status_code == 200
    # Verify get_profile was called with correct parameters
    mock_get_profile.assert_called_once()
    call_kwargs = mock_get_profile.call_args[1]
    assert "course_id" in call_kwargs
    assert "location_id" in call_kwargs
    assert call_kwargs["location_id"] == str(location)
    assert call_kwargs["course_id"] == str(course_key)


@pytest.mark.django_db
@patch("openedx_ai_extensions.api.v1.workflows.views.AIWorkflowScope.get_profile")
def test_workflow_config_view_invalid_context_json_unit(
    mock_get_profile, user  # pylint: disable=redefined-outer-name
):
    """
    Test AIWorkflowProfileView handles invalid JSON in context parameter (unit test).
    """
    # Create a mock profile with ui components
    mock_profile = Mock()
    mock_profile.get_ui_components = Mock(return_value={})

    # Create a mock AIWorkflowScope with profile attribute
    mock_scope = Mock()
    mock_scope.profile = mock_profile
    mock_get_profile.return_value = mock_scope

    factory = APIRequestFactory()
    request = factory.get(
        "/openedx-ai-extensions/v1/profile/",
        {"action": "summarize", "context": "invalid json{"},
    )
    request.user = user

    view = AIWorkflowProfileView.as_view()
    response = view(request)

    # Should return error status for invalid JSON
    assert response.status_code == 400


# ============================================================================
# Tests - Profiles List Endpoint (GET /v1/profiles/)
# ============================================================================


@pytest.mark.django_db
def test_profiles_list_url_is_registered():
    """
    Test that the profiles list URL is properly registered and accessible.
    """
    url = reverse("openedx_ai_extensions:api:v1:aiext_profiles_list")
    assert url == "/openedx-ai-extensions/v1/profiles/"


@pytest.mark.django_db
def test_profiles_list_requires_authentication(api_client):  # pylint: disable=redefined-outer-name
    """
    Test that the profiles list endpoint requires authentication.
    """
    url = reverse("openedx_ai_extensions:api:v1:aiext_profiles_list")
    response = api_client.get(url)
    assert response.status_code in [401, 403]


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_profiles_list_happy_path(api_client, course_key):  # pylint: disable=redefined-outer-name
    """
    Two scopes with different slots pointing to two distinct profiles are both returned.
    """
    api_client.login(username="staffuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_profiles_list")

    profile_a = AIWorkflowProfile.objects.create(
        slug="pl-happy-a", description="A", base_filepath="base/default.json", content_patch="{}"
    )
    profile_b = AIWorkflowProfile.objects.create(
        slug="pl-happy-b", description="B", base_filepath="base/default.json", content_patch="{}"
    )
    AIWorkflowScope.objects.create(
        course_id=course_key, service_variant="lms", profile=profile_a,
        enabled=True, ui_slot_selector_id="slot-a",
    )
    AIWorkflowScope.objects.create(
        course_id=course_key, service_variant="lms", profile=profile_b,
        enabled=True, ui_slot_selector_id="slot-b",
    )

    context = json.dumps({"courseId": str(course_key)})
    response = api_client.get(url, {"context": context})

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 2
    assert len(data["profiles"]) == 2
    slugs = {p["slug"] for p in data["profiles"]}
    assert slugs == {"pl-happy-a", "pl-happy-b"}
    for profile in data["profiles"]:
        assert "id" in profile
        assert "slug" in profile
        assert "description" in profile
        assert "effective_config" in profile
        assert "scopes" in profile
        assert len(profile["scopes"]) == 1
        scope = profile["scopes"][0]
        assert "id" in scope
        assert "course_id" in scope
        assert "service_variant" in scope
        assert "enabled" in scope
        assert "ui_slot_selector_id" in scope
        assert "location_regex" in scope
        assert "specificity_index" in scope


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_profiles_list_no_matches(api_client):  # pylint: disable=redefined-outer-name
    """
    Unknown course returns an empty list without errors.
    """
    api_client.login(username="staffuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_profiles_list")

    context = json.dumps({"courseId": "course-v1:Unknown+X+NoSuchCourse"})
    response = api_client.get(url, {"context": context})

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 0
    assert data["profiles"] == []


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
@patch("openedx_ai_extensions.api.v1.workflows.views.AIWorkflowScope.list_profiles_for_context")
def test_profiles_list_api_keys_are_redacted(  # pylint: disable=redefined-outer-name
    mock_list, api_client, course_key
):
    """
    API keys present in the effective config must not appear in the response.

    Uses a mock profile so the test is not affected by template-file availability.
    The redact_sensitive_config unit tests verify the redaction logic independently.
    """
    mock_profile = Mock()
    mock_profile.id = "00000000-0000-0000-0000-000000000002"
    mock_profile.slug = "pl-redact"
    mock_profile.description = "Redact test"
    mock_profile.config = {
        "processor_config": {"LLMProcessor": {"options": {"api_key": "sk-secret-123"}}}
    }
    mock_profile.matched_scopes = []
    mock_profile.aiworkflowscope_set.count.return_value = 0
    mock_list.return_value = [mock_profile]

    api_client.login(username="staffuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_profiles_list")
    context = json.dumps({"courseId": str(course_key), "uiSlotSelectorId": "slot-redact"})
    response = api_client.get(url, {"context": context})

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    effective_config = data["profiles"][0]["effective_config"]
    processor_opts = effective_config.get("processor_config", {}).get("LLMProcessor", {}).get("options", {})
    assert processor_opts.get("api_key") == "[REDACTED]"
    assert "sk-secret-123" not in json.dumps(data)


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_profiles_list_deduplication(api_client, course_key):  # pylint: disable=redefined-outer-name
    """
    Two scopes pointing to the same profile return only one profile entry.
    """
    api_client.login(username="staffuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_profiles_list")

    profile = AIWorkflowProfile.objects.create(
        slug="pl-dedup", description="Dedup test", base_filepath="base/default.json", content_patch="{}"
    )
    AIWorkflowScope.objects.create(
        course_id=course_key, service_variant="lms", profile=profile,
        enabled=True, ui_slot_selector_id="slot-x",
    )
    AIWorkflowScope.objects.create(
        course_id=course_key, service_variant="lms", profile=profile,
        enabled=True, ui_slot_selector_id="slot-y",
    )

    context = json.dumps({"courseId": str(course_key)})
    response = api_client.get(url, {"context": context})

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["profiles"][0]["slug"] == "pl-dedup"
    # Both matching scopes must be included
    assert len(data["profiles"][0]["scopes"]) == 2
    slot_ids = {s["ui_slot_selector_id"] for s in data["profiles"][0]["scopes"]}
    assert slot_ids == {"slot-x", "slot-y"}


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_profiles_list_filtered_by_ui_slot(api_client, course_key):  # pylint: disable=redefined-outer-name
    """
    When uiSlotSelectorId is provided, only profiles for that slot are returned.
    """
    api_client.login(username="staffuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_profiles_list")

    profile_a = AIWorkflowProfile.objects.create(
        slug="pl-slot-a", description="A", base_filepath="base/default.json", content_patch="{}"
    )
    profile_b = AIWorkflowProfile.objects.create(
        slug="pl-slot-b", description="B", base_filepath="base/default.json", content_patch="{}"
    )
    AIWorkflowScope.objects.create(
        course_id=course_key, service_variant="lms", profile=profile_a,
        enabled=True, ui_slot_selector_id="slot-wanted",
    )
    AIWorkflowScope.objects.create(
        course_id=course_key, service_variant="lms", profile=profile_b,
        enabled=True, ui_slot_selector_id="slot-other",
    )

    context = json.dumps({"courseId": str(course_key), "uiSlotSelectorId": "slot-wanted"})
    response = api_client.get(url, {"context": context})

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["profiles"][0]["slug"] == "pl-slot-a"


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_profiles_list_no_slot_returns_all(api_client, course_key):  # pylint: disable=redefined-outer-name
    """
    When no uiSlotSelectorId is provided, all profiles for the course are returned
    regardless of their individual slot assignments. This is the intended call
    pattern for the Studio settings panel.
    """
    api_client.login(username="staffuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_profiles_list")

    profile_a = AIWorkflowProfile.objects.create(
        slug="pl-noslot-a", description="A", base_filepath="base/default.json", content_patch="{}"
    )
    profile_b = AIWorkflowProfile.objects.create(
        slug="pl-noslot-b", description="B", base_filepath="base/default.json", content_patch="{}"
    )
    AIWorkflowScope.objects.create(
        course_id=course_key, service_variant="lms", profile=profile_a,
        enabled=True, ui_slot_selector_id="slot-lms-widget",
    )
    AIWorkflowScope.objects.create(
        course_id=course_key, service_variant="lms", profile=profile_b,
        enabled=True, ui_slot_selector_id="slot-another-widget",
    )

    context = json.dumps({"courseId": str(course_key)})
    response = api_client.get(url, {"context": context})

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 2
    slugs = {p["slug"] for p in data["profiles"]}
    assert slugs == {"pl-noslot-a", "pl-noslot-b"}


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_profiles_list_invalid_course_id(api_client):  # pylint: disable=redefined-outer-name
    """
    Malformed courseId returns HTTP 400 with an error key.
    """
    api_client.login(username="staffuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_profiles_list")

    context = json.dumps({"courseId": "not-a-valid-course-key"})
    response = api_client.get(url, {"context": context})

    assert response.status_code == 400
    data = response.json()
    assert "error" in data


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_profiles_list_no_context_param(api_client):  # pylint: disable=redefined-outer-name
    """
    Missing context param is treated as empty context — no crash, returns empty list.
    """
    api_client.login(username="staffuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_profiles_list")

    response = api_client.get(url)

    assert response.status_code == 200
    data = response.json()
    assert "count" in data
    assert "profiles" in data


# ============================================================================
# Unit Tests - redact_sensitive_config
# ============================================================================


def test_redact_sensitive_config_top_level_key():
    """API_KEY at the top level is redacted."""
    config = {"api_key": "sk-secret", "model": "gpt-4"}
    result = redact_sensitive_config(config)
    assert result["api_key"] == "[REDACTED]"
    assert result["model"] == "gpt-4"


def test_redact_sensitive_config_nested_key():
    """Sensitive key nested inside a sub-dict is redacted."""
    config = {"processor_config": {"LLMProcessor": {"options": {"API_KEY": "sk-nested"}}}}
    result = redact_sensitive_config(config)
    assert result["processor_config"]["LLMProcessor"]["options"]["API_KEY"] == "[REDACTED]"


def test_redact_sensitive_config_inside_list():
    """Sensitive key inside a list element is redacted."""
    config = {"tools": [{"name": "search", "token": "tok-abc"}]}
    result = redact_sensitive_config(config)
    assert result["tools"][0]["token"] == "[REDACTED]"
    assert result["tools"][0]["name"] == "search"


def test_redact_sensitive_config_does_not_mutate_original():
    """Original config is not mutated."""
    config = {"api_key": "sk-original"}
    redact_sensitive_config(config)
    assert config["api_key"] == "sk-original"


def test_redact_sensitive_config_case_insensitive():
    """Redaction is case-insensitive on the key name."""
    config = {"API_KEY": "upper", "Api_Key": "mixed", "api_key": "lower"}
    result = redact_sensitive_config(config)
    for key in result:
        assert result[key] == "[REDACTED]"


def test_redact_sensitive_config_non_sensitive_keys_preserved():
    """Non-sensitive keys like max_tokens are not redacted."""
    config = {"max_tokens": 4096, "temperature": 0.7}
    result = redact_sensitive_config(config)
    assert result["max_tokens"] == 4096
    assert result["temperature"] == 0.7


# ============================================================================
# Unit Tests - AIWorkflowProfileListSerializer
# ============================================================================


def test_profile_list_serializer_create_not_implemented():
    """AIWorkflowProfileListSerializer.create raises NotImplementedError."""
    mock_profile = Mock()
    mock_profile.config = {}
    serializer = AIWorkflowProfileListSerializer(mock_profile)
    with pytest.raises(NotImplementedError):
        serializer.create({})


def test_profile_list_serializer_update_not_implemented():
    """AIWorkflowProfileListSerializer.update raises NotImplementedError."""
    mock_profile = Mock()
    mock_profile.config = {}
    serializer = AIWorkflowProfileListSerializer(mock_profile)
    with pytest.raises(NotImplementedError):
        serializer.update(mock_profile, {})


def test_profile_list_serializer_handles_none_config():
    """Serializer does not crash when profile.config is None."""
    mock_profile = Mock()
    mock_profile.config = None
    serializer = AIWorkflowProfileListSerializer(mock_profile)
    effective = serializer.get_effective_config(mock_profile)
    assert effective == {}


# ============================================================================
# Unit Tests - AIWorkflowProfilesListView with mocks
# ============================================================================


@pytest.mark.django_db
@patch("openedx_ai_extensions.api.v1.workflows.views.AIWorkflowScope.list_profiles_for_context")
def test_profiles_list_view_returns_200_unit(mock_list, staff_user):  # pylint: disable=redefined-outer-name
    """
    AIWorkflowProfilesListView returns 200 with correct shape (unit test).
    """
    mock_profile = Mock()
    mock_profile.id = "00000000-0000-0000-0000-000000000001"
    mock_profile.slug = "mock-profile"
    mock_profile.description = "Mock"
    mock_profile.config = {}
    mock_profile.matched_scopes = []
    mock_profile.aiworkflowscope_set.count.return_value = 0
    mock_list.return_value = [mock_profile]

    factory = APIRequestFactory()
    request = factory.get("/openedx-ai-extensions/v1/profiles/", {"context": "{}"})
    request.user = staff_user

    view = AIWorkflowProfilesListView.as_view()
    response = view(request)
    response.render()

    assert response.status_code == 200
    data = json.loads(response.content)
    assert data["count"] == 1
    assert len(data["profiles"]) == 1
    assert "timestamp" in data


@pytest.mark.django_db
@patch("openedx_ai_extensions.api.v1.workflows.views.AIWorkflowScope.list_profiles_for_context")
def test_profiles_list_view_invalid_context_json_unit(mock_list, staff_user):  # pylint: disable=redefined-outer-name
    """
    AIWorkflowProfilesListView returns 500 for invalid JSON context (unit test).
    """
    mock_list.return_value = []

    factory = APIRequestFactory()
    request = factory.get(
        "/openedx-ai-extensions/v1/profiles/", {"context": "invalid json{"}
    )
    request.user = staff_user

    view = AIWorkflowProfilesListView.as_view()
    response = view(request)
    response.render()

    assert response.status_code == 400


# ============================================================================
# Tests - Prompt Template Detail Endpoint (GET /v1/prompts/<identifier>/)
# ============================================================================


@pytest.fixture
def prompt_template(db):  # pylint: disable=unused-argument
    """Create a PromptTemplate for tests."""
    return PromptTemplate.objects.create(
        slug="test-prompt",
        body="You are a helpful assistant. Explain: {{ topic }}",
    )


@pytest.mark.django_db
def test_prompt_detail_url_is_registered():
    """Prompt detail URL resolves for both slug and uuid patterns."""
    url = reverse("openedx_ai_extensions:api:v1:aiext_prompt_detail", kwargs={"identifier": "my-slug"})
    assert url == "/openedx-ai-extensions/v1/prompts/my-slug/"


@pytest.mark.django_db
def test_prompt_detail_requires_authentication(api_client, prompt_template):  # pylint: disable=redefined-outer-name
    """Unauthenticated requests are rejected."""
    url = reverse(
        "openedx_ai_extensions:api:v1:aiext_prompt_detail",
        kwargs={"identifier": prompt_template.slug},
    )
    response = api_client.get(url)
    assert response.status_code in [401, 403]


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_prompt_detail_requires_staff(api_client, prompt_template):  # pylint: disable=redefined-outer-name
    """Non-staff authenticated users are rejected."""
    api_client.login(username="testuser", password="password123")
    url = reverse(
        "openedx_ai_extensions:api:v1:aiext_prompt_detail",
        kwargs={"identifier": prompt_template.slug},
    )
    response = api_client.get(url)
    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_prompt_detail_by_slug(api_client, prompt_template):  # pylint: disable=redefined-outer-name
    """Fetching a prompt by slug returns 200 with all fields."""
    api_client.login(username="staffuser", password="password123")
    url = reverse(
        "openedx_ai_extensions:api:v1:aiext_prompt_detail",
        kwargs={"identifier": prompt_template.slug},
    )
    response = api_client.get(url)

    assert response.status_code == 200
    data = response.json()
    assert data["slug"] == prompt_template.slug
    assert data["body"] == prompt_template.body
    assert str(data["id"]) == str(prompt_template.id)
    assert "created_at" in data
    assert "updated_at" in data


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_prompt_detail_by_uuid(api_client, prompt_template):  # pylint: disable=redefined-outer-name
    """Fetching a prompt by UUID returns the same template."""
    api_client.login(username="staffuser", password="password123")
    url = reverse(
        "openedx_ai_extensions:api:v1:aiext_prompt_detail",
        kwargs={"identifier": str(prompt_template.id)},
    )
    response = api_client.get(url)

    assert response.status_code == 200
    data = response.json()
    assert data["slug"] == prompt_template.slug
    assert str(data["id"]) == str(prompt_template.id)


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_prompt_detail_not_found(api_client):  # pylint: disable=redefined-outer-name
    """Unknown identifier returns 404 with a meaningful error."""
    api_client.login(username="staffuser", password="password123")
    url = reverse(
        "openedx_ai_extensions:api:v1:aiext_prompt_detail",
        kwargs={"identifier": "does-not-exist"},
    )
    response = api_client.get(url)

    assert response.status_code == 404
    data = response.json()
    assert "error" in data
    assert data["status"] == "not_found"


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_prompt_detail_unknown_uuid(api_client):  # pylint: disable=redefined-outer-name
    """A well-formed UUID that matches no record returns 404."""
    api_client.login(username="staffuser", password="password123")
    url = reverse(
        "openedx_ai_extensions:api:v1:aiext_prompt_detail",
        kwargs={"identifier": "00000000-0000-0000-0000-000000000000"},
    )
    response = api_client.get(url)

    assert response.status_code == 404


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_prompt_patch_updates_body(api_client, prompt_template):  # pylint: disable=redefined-outer-name
    """PATCH with only body updates the template and returns the full representation."""
    api_client.login(username="staffuser", password="password123")
    url = reverse(
        "openedx_ai_extensions:api:v1:aiext_prompt_detail",
        kwargs={"identifier": prompt_template.slug},
    )
    response = api_client.patch(url, {"body": "New prompt text."}, format="json")

    assert response.status_code == 200
    data = response.json()
    assert data["body"] == "New prompt text."
    prompt_template.refresh_from_db()
    assert prompt_template.body == "New prompt text."


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_prompt_patch_rejects_extra_fields(api_client, prompt_template):  # pylint: disable=redefined-outer-name
    """PATCH with any field besides body is rejected with 400."""
    api_client.login(username="staffuser", password="password123")
    url = reverse(
        "openedx_ai_extensions:api:v1:aiext_prompt_detail",
        kwargs={"identifier": prompt_template.slug},
    )
    response = api_client.patch(
        url, {"body": "ok", "slug": "hacked"}, format="json"
    )

    assert response.status_code == 400
    assert "slug" in response.json()


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_prompt_patch_rejects_id_change(api_client, prompt_template):  # pylint: disable=redefined-outer-name
    """PATCH attempting to change the id is rejected."""
    api_client.login(username="staffuser", password="password123")
    url = reverse(
        "openedx_ai_extensions:api:v1:aiext_prompt_detail",
        kwargs={"identifier": prompt_template.slug},
    )
    response = api_client.patch(
        url, {"id": "00000000-0000-0000-0000-000000000000"}, format="json"
    )

    assert response.status_code == 400


@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
def test_prompt_patch_not_found(api_client):  # pylint: disable=redefined-outer-name
    """PATCH on a non-existent identifier returns 404."""
    api_client.login(username="staffuser", password="password123")
    url = reverse(
        "openedx_ai_extensions:api:v1:aiext_prompt_detail",
        kwargs={"identifier": "no-such-template"},
    )
    response = api_client.patch(url, {"body": "irrelevant"}, format="json")

    assert response.status_code == 404


@pytest.mark.django_db
@pytest.mark.usefixtures("user")
def test_prompt_patch_requires_staff(api_client, prompt_template):  # pylint: disable=redefined-outer-name
    """Non-staff users cannot PATCH."""
    api_client.login(username="testuser", password="password123")
    url = reverse(
        "openedx_ai_extensions:api:v1:aiext_prompt_detail",
        kwargs={"identifier": prompt_template.slug},
    )
    response = api_client.patch(url, {"body": "attempt"}, format="json")

    assert response.status_code == 403


# ============================================================================
# Unit Tests - PromptTemplateSerializer
# ============================================================================


@pytest.mark.django_db
def test_prompt_template_serializer_read_only(prompt_template):  # pylint: disable=redefined-outer-name
    """PromptTemplateDetailView is read-only."""
    serializer = PromptTemplateSerializer(prompt_template)
    with pytest.raises(NotImplementedError):
        serializer.create({})
    with pytest.raises(NotImplementedError):
        serializer.update(prompt_template, {})


# ============================================================================
# AIWorkflowScopeSerializer — read-only guard
# ============================================================================

def test_scope_serializer_create_not_implemented():
    """AIWorkflowScopeSerializer.create raises NotImplementedError."""
    with pytest.raises(NotImplementedError):
        AIWorkflowScopeSerializer().create({})


def test_scope_serializer_update_not_implemented():
    """AIWorkflowScopeSerializer.update raises NotImplementedError."""
    with pytest.raises(NotImplementedError):
        AIWorkflowScopeSerializer().update(None, {})


# ============================================================================
# get_context_from_request — uncovered branches
# ============================================================================

def test_get_context_from_request_invalid_location_id():
    """Invalid locationId format raises ValidationError."""
    mock_request = Mock()
    mock_request.GET = {"context": json.dumps({"locationId": "not-a-valid-block-key"})}
    with pytest.raises(DjangoValidationError):
        get_context_from_request(mock_request)


def test_get_context_from_request_uses_query_params_when_no_get():
    """Falls back to request.query_params when request has no .GET attribute."""
    mock_request = Mock(spec=["query_params"])
    mock_request.query_params = {"context": "{}"}
    result = get_context_from_request(mock_request)
    assert not result


# ============================================================================
# CourseStaffPermission — non-staff paths
# ============================================================================

@pytest.mark.django_db
def test_course_staff_permission_denied_invalid_context(user):  # pylint: disable=redefined-outer-name
    """Non-staff user with unparseable course_id is denied without raising."""
    permission = CourseStaffPermission()
    mock_request = Mock()
    mock_request.user = user
    mock_request.GET = {"context": json.dumps({"courseId": "not-a-valid-key"})}
    assert permission.has_permission(mock_request, None) is False


@pytest.mark.django_db
def test_course_staff_permission_delegates_to_backend(user, course_key):  # pylint: disable=redefined-outer-name
    """Non-staff user with valid course_id reaches permission_is_course_staff (test backend → False)."""
    permission = CourseStaffPermission()
    mock_request = Mock()
    mock_request.user = user
    mock_request.GET = {"context": json.dumps({"courseId": str(course_key)})}
    assert permission.has_permission(mock_request, None) is False


# ============================================================================
# AIWorkflowProfilesListView — unexpected-error path (500)
# ============================================================================

@pytest.mark.django_db
@pytest.mark.usefixtures("staff_user")
@patch("openedx_ai_extensions.api.v1.workflows.views.AIWorkflowScope.list_profiles_for_context")
def test_profiles_list_view_unexpected_error(mock_list, api_client, course_key):  # pylint: disable=redefined-outer-name
    """Unhandled exception inside the view returns 500 with status='error'."""
    mock_list.side_effect = RuntimeError("unexpected boom")
    api_client.login(username="staffuser", password="password123")
    url = reverse("openedx_ai_extensions:api:v1:aiext_profiles_list")
    context = json.dumps({"courseId": str(course_key)})
    response = api_client.get(url, {"context": context})
    assert response.status_code == 500
    assert response.json()["status"] == "error"


# ============================================================================
# Unit Tests - handle_ai_errors decorator
# ============================================================================


def test_handle_ai_errors_maps_parse_error_to_400():
    """DRF ParseError (malformed JSON body) is mapped to HTTP 400, not 500."""
    @handle_ai_errors
    def fake_view(request):
        raise ParseError("bad json")

    response = fake_view(Mock())
    assert response.status_code == 400
    data = json.loads(response.content)
    assert data["error"]["code"] == "parse_error"
    assert data["status"] == "error"


def test_handle_ai_errors_auth_error_evicts_cached_oauth_tokens():
    """An AuthenticationError drops cached OAuth tokens so the next request fetches a fresh one."""
    # pylint: disable=import-outside-toplevel
    from litellm.exceptions import AuthenticationError

    from openedx_ai_extensions.processors.llm.litellm_base_processor import _oauth_tokens
    _oauth_tokens[("url", "client", None)] = ("revoked", float("inf"))

    @handle_ai_errors
    def fake_view(request):
        raise AuthenticationError(message="401", llm_provider="openai", model="openai/x")

    response = fake_view(Mock())
    assert json.loads(response.content)["error"]["code"] == "invalid_api_key"
    assert not _oauth_tokens
