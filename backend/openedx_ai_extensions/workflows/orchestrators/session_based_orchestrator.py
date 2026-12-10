"""
Session-based orchestrator.
"""
import logging

from celery import shared_task
from celery.exceptions import SoftTimeLimitExceeded

from openedx_ai_extensions.processors import SubmissionProcessor
from openedx_ai_extensions.utils import redact_sensitive_config
from openedx_ai_extensions.workflows.models import AIWorkflowSession

from .base_orchestrator import BaseOrchestrator

logger = logging.getLogger(__name__)


@shared_task(
    name="openedx_ai_extensions.workflows.execute_orchestrator",
    bind=True,
    time_limit=300,
    soft_time_limit=270
)
def _execute_orchestrator_async(task_self, session_id, action, params=None):
    """
    Execute an orchestrator action asynchronously.

    Args:
        task_self: Celery task instance (bound)
        session_id: UUID of the AIWorkflowSession
        action: Method name to call on the orchestrator (e.g., 'run')
        params: Dictionary of parameters to pass to the action method

    Returns:
        Result from the orchestrator action method
    """

    task_id = task_self.request.id
    params = params or {}

    try:
        # 1. Get the session from the database
        session = AIWorkflowSession.objects.select_related('scope', 'profile', 'user').get(id=session_id)

        # 2. Build context from session
        metadata = session.metadata or {}
        location_id = metadata.get('location_id') or session.location_id
        context = {
            'course_id': str(session.course_id) if session.course_id is not None else None,
            'location_id': str(location_id) if location_id is not None else None,
            # Without it the rebuilt orchestrator may look up a different row than the one enqueued.
            'session_id': str(session.id),
        }

        # 3. Resolve and instantiate orchestrator via centralized factory
        orchestrator_name = session.profile.orchestrator_class
        # Run with the profile the session was enqueued with, even if the scope was reassigned since;
        # otherwise the factory builds another class and the session_id lookup can't find this row.
        workflow = session.scope
        workflow.profile = session.profile
        try:
            orchestrator = BaseOrchestrator.get_orchestrator(
                workflow=workflow,
                user=session.user,
                context=context,
            )
        except (AttributeError, TypeError) as exc:
            logger.error(
                f"Task {task_id}: Failed to resolve orchestrator: {exc}",
                exc_info=True,
            )
            raise

        # 4. Set the runtime action so xAPI events carry the correct action name
        orchestrator.workflow.action = action

        # 5. Validate action exists
        if not hasattr(orchestrator, action):
            error_msg = f"Orchestrator '{orchestrator_name}' does not have method '{action}'"
            logger.error(f"Task {task_id}: {error_msg}")
            raise AttributeError(error_msg)

        # 6. Call the action method with params
        orchestrator_method = getattr(orchestrator, action)
        logger.info(f"Task {task_id}: Executing {orchestrator_name}.{action} for session {session_id}")
        result = orchestrator_method(**params)

        # 7. Update session metadata with result
        # Re-fetch from DB to pick up any metadata changes the orchestrator method
        # saved during execution (e.g. question_slots, collection_name), so we
        # don't overwrite them with the stale in-memory copy.
        session.refresh_from_db(fields=['metadata'])
        session.metadata['task_result'] = result
        session.metadata['task_status'] = 'completed'
        session.save(update_fields=['metadata'])

        logger.info(f"Task {task_id}: Completed successfully")
        return result

    except SoftTimeLimitExceeded:
        logger.error(f"Task {task_id}: Soft time limit exceeded for session {session_id}")
        session.metadata['task_status'] = 'timeout'
        session.metadata['task_error'] = 'Task exceeded time limit'
        session.save(update_fields=['metadata'])
        raise

    except AIWorkflowSession.DoesNotExist:
        logger.error(f"Task {task_id}: Session {session_id} not found")
        raise

    except Exception as e:
        logger.error(f"Task {task_id}: Error executing {action} for session {session_id}: {str(e)}")
        session.metadata['task_status'] = 'error'
        session.metadata['task_error'] = str(e)
        session.save(update_fields=['metadata'])
        raise


class SessionBasedOrchestrator(BaseOrchestrator):
    """Orchestrator that provides session-based LLM responses."""

    def __init__(self, workflow, user, context):

        super().__init__(workflow, user, context)
        self.session = self._get_session(context.get("session_id"))

    def _get_session(self, session_id):
        """Resolve the session by id, create one for an in-memory scope, or fall back to the scope lookup."""
        # pk alone is not enough: UUID pks are set before save.
        # An in-memory profile can't be stored as a FK, so its sessions keep profile=None.
        profile = None if self.profile._state.adding else self.profile  # pylint: disable=protected-access
        if session_id:
            # User keeps a guessed UUID private; profile keeps another workflow's session from being resumed here.
            session = AIWorkflowSession.objects.get(id=session_id, user=self.user, profile=profile)
            # Profile-less sessions have no FK to compare, so match the config copy they were created with.
            snapshot = session.metadata.get("profile_config")
            if profile is None and snapshot is not None and snapshot != redact_sensitive_config(self.profile.config):
                raise AIWorkflowSession.DoesNotExist("Session belongs to a different profile")
            return session
        if self.workflow._state.adding:  # pylint: disable=protected-access
            # In-memory scopes may hold several sessions per location: callers keep the id to resume.
            return AIWorkflowSession.objects.create(
                user=self.user,
                scope=None,
                profile=profile,
                course_id=self.course_id,
                location_id=self.location_id,
                # Without a profile row, keep what the session ran with; secrets are redacted.
                metadata={"profile_config": redact_sensitive_config(self.profile.config)} if profile is None else {},
            )
        return self._lookup_session()

    def _lookup_session(self):
        """Find or create the session keyed on the persisted scope."""
        session, _ = AIWorkflowSession.objects.get_or_create(
            user=self.user,
            scope=self.workflow,
            profile=self.workflow.profile,
            course_id=self.course_id,
            location_id=self.location_id,
        )
        return session

    def _check_async_supported(self):
        # The Celery task rebuilds the orchestrator from session.scope, so it cannot run without one.
        if self.session.scope_id is None:
            raise ValueError("Async runs require a session with a persisted scope")

    def clear_session(self, _):
        self.session.delete()
        return {
            "response": "",
            "status": "session_cleared",
        }

    def _get_submission_processor(self):
        return SubmissionProcessor(
            self.profile.processor_config, self.session
        )

    def run(self, input_data):
        raise NotImplementedError("Subclasses must implement run method")

    def _set_status_message(self, message):
        """
        Write an intermediate status message to session metadata so pollers
        can surface step-level progress while the task is running.
        """
        self.session.metadata['task_status_message'] = message
        self.session.save(update_fields=['metadata'])

    def run_async(self, input_data):
        """
        Launch async task to execute the run method.

        Args:
            input_data: Input data to pass to the run method
        """

        self._check_async_supported()
        self.session.course_id = self.course_id
        self.session.location_id = self.location_id
        self.session.metadata = self.session.metadata or {}
        self.session.metadata['task_status'] = 'processing'
        self.session.metadata.pop('task_result', None)
        self.session.metadata.pop('task_error', None)
        self.session.metadata.pop('task_status_message', None)
        self.session.save()

        task = _execute_orchestrator_async.delay(
            session_id=self.session.id,
            action='run',
            params={
                "input_data": input_data,
            }
        )

        return {
            'status': 'processing',
            'task_id': task.id,
            'message': 'AI workflow has started'
        }

    def get_run_status(self, input_data):  # pylint: disable=unused-argument
        """
        Get the status of an async task from session metadata.

        Returns:
            dict: Status information including task result if completed
        """
        metadata = self.session.metadata or {}
        task_status = metadata.get('task_status', 'idle')

        if task_status == 'completed':
            return metadata.get('task_result', {
                'status': 'completed',
                'message': 'Task completed but no result found'
            })
        elif task_status == 'error':
            return {
                'status': 'error',
                'error': metadata.get('task_error', 'Unknown error occurred')
            }
        elif task_status == 'timeout':
            return {
                'status': 'timeout',
                'error': metadata.get('task_error', 'Task exceeded time limit')
            }
        elif task_status == 'processing':
            return {
                'status': 'processing',
                'message': metadata.get('task_status_message', 'AI workflow is running'),
            }
        else:
            # 'idle' or any unknown status — no task has been started yet
            return {
                'status': 'idle',
            }


class ScopedSessionOrchestrator(SessionBasedOrchestrator):  # pylint: disable=abstract-method
    """
    Orchestrator that follows the scope's location specificity for sessions.

    Overrides the scope lookup to avoid a location-specific session; instead
    uses a course-scoped session shared across locations.
    """

    def _lookup_session(self):
        session, _ = AIWorkflowSession.objects.get_or_create(
            user=self.user,
            scope=self.workflow,
            profile=self.workflow.profile,
            course_id=self.course_id,
        )
        return session

    def run_async(self, input_data):
        """
        Launch async task for scoped sessions.

        Unlike the parent implementation, this does **not** write
        ``location_id`` to the session row (which has no location_id in its
        unique-together lookup).  Instead the current location is persisted
        in ``metadata['location_id']`` so the Celery task can recover it
        without risking an integrity-error collision with any pre-existing
        location-scoped session.
        """
        self._check_async_supported()
        self.session.course_id = self.course_id
        self.session.metadata = self.session.metadata or {}
        self.session.metadata['task_status'] = 'processing'
        self.session.metadata['location_id'] = self.location_id
        self.session.metadata.pop('task_result', None)
        self.session.metadata.pop('task_error', None)
        self.session.metadata.pop('task_status_message', None)
        self.session.save()

        task = _execute_orchestrator_async.delay(
            session_id=self.session.id,
            action='run',
            params={
                "input_data": input_data,
            }
        )

        return {
            'status': 'processing',
            'task_id': task.id,
            'message': 'AI workflow has started'
        }


class CourseSessionOrchestrator(ScopedSessionOrchestrator):  # pylint: disable=abstract-method
    """
    ScopedSessionOrchestrator variant whose session is shared not only across
    locations, but across every UI slot (``AIWorkflowScope`` row) that points
    at the same profile within a course.

    Use this instead of ``ScopedSessionOrchestrator`` when one profile is
    attached to multiple scopes (e.g. a course-outline sidebar widget and an
    educator-tools widget) and authors should see one shared session no
    matter which widget they used. ``ScopedSessionOrchestrator`` itself keeps
    keying sessions on scope, since some workflows (e.g. flashcards) are
    expected to keep a separate session per widget even when they share a
    profile.

    Looked up via filter().first() rather than get_or_create() because a
    scope-keyed row for this same (user, profile, course_id) may already
    exist from before this class was introduced — get_or_create would raise
    MultipleObjectsReturned once a second scope creates its own row.
    """

    def _lookup_session(self):
        session = AIWorkflowSession.objects.filter(
            user=self.user,
            profile=self.workflow.profile,
            course_id=self.course_id,
            scope__isnull=False,  # scope-less rows belong to in-memory scopes and can't run async
        ).order_by("created_at").first()
        if session is None:
            session = AIWorkflowSession.objects.create(
                user=self.user,
                scope=self.workflow,
                profile=self.workflow.profile,
                course_id=self.course_id,
            )
        return session
