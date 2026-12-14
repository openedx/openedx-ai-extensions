# 0013 - Explicit session key for AI workflow sessions

## Status

Proposed

## Context

`AIWorkflowSession` identifies a session by the combination of five columns:

```python
unique_together = ("user", "scope", "profile", "course_id", "location_id")
```

`course_id` and `location_id` are nullable, and each orchestrator decides which of them to fill:

| Orchestrator base | Lookup | Used by |
|---|---|---|
| `SessionBasedOrchestrator` | user + scope + profile + course + location | `ThreadedLLMResponse`, `EducatorAssistantOrchestrator` |
| `ScopedSessionOrchestrator` | user + scope + profile + course (`location_id` left NULL) | `FlashCardsOrchestrator` |
| `CourseSessionOrchestrator` | user + profile + course (scope ignored, `filter().first()`) | `ContentSuggestionsOrchestrator` |

This has three problems:

1. **The uniqueness guarantee is already broken.** In MySQL, a unique index does not compare rows where any indexed column is NULL. Every row created by `ScopedSessionOrchestrator` has `location_id=NULL`, so the database does not prevent duplicates for it, and two concurrent `get_or_create` calls can create two sessions. `CourseSessionOrchestrator` works around the same issue by using `filter().first()` instead of `get_or_create`.
2. **The session policy is implicit.** What a row means depends on which columns are NULL and on which orchestrator created it. There is no single place that says "this session is shared across the course" or "this session belongs to one block".
3. **Callers outside a UI scope cannot choose.** Programmatic callers (for example XBlocks) need to decide whether every call starts a new session, or whether the session is reused per block or per course. They have no `AIWorkflowScope`, and the current identity requires one.

The three orchestrator bases differ only in how they look up the session. `ScopedSessionOrchestrator.run_async` also stores the current location in `metadata['location_id']` instead of on the row, only to avoid colliding with the unique constraint.

## Decision

### A single, non-null key defines the session

Add `session_key = CharField(max_length=512)`, NOT NULL, and replace `unique_together` with:

```python
UniqueConstraint(fields=["user", "profile", "session_key"], name="unique_session_key")
```

`scope`, `course_id` and `location_id` stay on the model as **descriptive** columns (filtering, admin, analytics). They no longer take part in identity, so a session no longer needs a scope.

The user is part of the constraint, never part of the key string. This keeps PII out of the key and lets the same key be queried across users (for example, all sessions of one block).

### Key format: `<reach>:<value>`

The prefix comes from a closed list defined in code (`TextChoices`). It describes **who shares the session**, not how the value was computed. The value is human-readable.

| Reach | Value | Built by | Example |
|---|---|---|---|
| `single` | free text, or a generated uuid4 when none is given | the caller, or the system | `single:block-v1:X+type@foo+block@1-attempt-2` |
| `block` | usage key | the system | `block:block-v1:X+type@foo+block@1` |
| `course` | course key | the system | `course:course-v1:X` |
| `scope` | `AIWorkflowScope` id | the system | `scope:12` |

- `block`, `course` and `scope` are deterministic: the same context always resolves to the same session, and the caller does not need to store anything.
- `single` is the only reach whose value a caller may provide. Several threads in the same block or course are expressed as distinct `single` values. The value is bounded by the column length (512 characters including the prefix).
- `scope:<id>` follows whatever the scope covers (a course, a course plus a `location_regex`, or the whole site). Defining the scope correctly is the responsibility of whoever configures it.
- Requesting the `scope` reach without an `AIWorkflowScope` is a validation error. The system never falls back to another reach silently.

All of these rules live in one module, so the policy is explicit in code and not spread across orchestrator lookups:

```python
class SessionReach(models.TextChoices):
    SINGLE = "single", "One conversation, not shared"
    BLOCK = "block", "Shared on one usage key"
    COURSE = "course", "Shared across the course"
    SCOPE = "scope", "Shared wherever the AIWorkflowScope applies"


# SCOPE needs a UI scope, so only an orchestrator default can produce it.
CALLER_REACHES = {SessionReach.SINGLE, SessionReach.BLOCK, SessionReach.COURSE}


@dataclass(frozen=True)
class SessionKey:
    reach: SessionReach
    value: str

    def __str__(self):
        return f"{self.reach}:{self.value}"

    @classmethod
    def build(cls, reach, *, scope=None, course_id=None, location_id=None, value=None):
        reach = SessionReach(reach)
        if value is not None and reach != SessionReach.SINGLE:
            raise ValidationError("A session_key value is only accepted with reach 'single'.")

        if reach == SessionReach.SINGLE:
            key = cls(reach, value or uuid.uuid4().hex)
        elif reach == SessionReach.BLOCK:
            key = cls(reach, str(_required(location_id, "location_id", reach)))
        elif reach == SessionReach.COURSE:
            key = cls(reach, str(_required(course_id, "course_id", reach)))
        else:
            key = cls(reach, str(_required(scope, "AIWorkflowScope", reach).id))

        if len(str(key)) > 512:
            raise ValidationError("session_key exceeds 512 characters.")
        return key

    @classmethod
    def resolve(cls, orchestrator_cls, *, requested_reach=None, requested_value=None, **context):
        """Caller-requested reach wins over the orchestrator default."""
        if requested_reach is not None and SessionReach(requested_reach) not in CALLER_REACHES:
            raise ValidationError(f"Reach '{requested_reach}' cannot be requested by a caller.")
        reach = requested_reach or orchestrator_cls.default_session_reach
        return cls.build(reach, value=requested_value, **context)


def _required(item, name, reach):
    if item is None:
        raise ValidationError(f"Reach '{reach}' requires {name}.")
    return item
```

### Orchestrators declare their reach

`ScopedSessionOrchestrator` and `CourseSessionOrchestrator` are removed. `SessionBasedOrchestrator` becomes the only session base and resolves the session through `get_or_create` on `(user, profile, session_key)`, filling the descriptive columns as `defaults`. Each concrete orchestrator declares a default reach:

| Orchestrator | Default reach |
|---|---|
| `ThreadedLLMResponse` | `block` |
| `EducatorAssistantOrchestrator` | `block` |
| `FlashCardsOrchestrator` | `scope` |
| `ContentSuggestionsOrchestrator` | `course` |

Precedence: a reach passed by the caller overrides the orchestrator default.

The base orchestrator resolves the key and looks the session up; subclasses only declare their policy:

```python
class SessionBasedOrchestrator(BaseOrchestrator):
    default_session_reach = SessionReach.BLOCK

    def __init__(self, workflow, user, context, session_reach=None, session_key=None):
        super().__init__(workflow, user, context)
        key = SessionKey.resolve(
            type(self),
            requested_reach=session_reach,
            requested_value=session_key,
            scope=workflow,  # None for programmatic callers
            course_id=context.get("course_id"),
            location_id=context.get("location_id"),
        )
        self.session, _ = AIWorkflowSession.objects.get_or_create(
            user=user,
            profile=self.profile,
            session_key=str(key),
            defaults={  # descriptive only: where the session was created
                "scope": workflow,
                "course_id": context.get("course_id"),
                "location_id": context.get("location_id"),
            },
        )


class ThreadedLLMResponse(SessionBasedOrchestrator):
    default_session_reach = SessionReach.BLOCK


class FlashCardsOrchestrator(SessionBasedOrchestrator):
    default_session_reach = SessionReach.SCOPE


class ContentSuggestionsOrchestrator(SessionBasedOrchestrator):
    default_session_reach = SessionReach.COURSE
```

`ThreadedLLMResponse` and `EducatorAssistantOrchestrator` no longer separate sessions by scope inside the same block: two scopes using the same profile on the same block now share one session. No shipped profile configuration produces that case today. When separate conversations are wanted, the scopes should point to different profiles, since the profile is part of the identity.

### Location reaches the async task explicitly

The current location is passed to `_execute_orchestrator_async` in `params` instead of being read from `metadata['location_id']` or `session.location_id`. The `location_id` column records where the session was created and is not rewritten. The `metadata['location_id']` workaround is removed.

### Programmatic callers

Callers that run a workflow without a UI scope pass:

- `session_reach`: one of `single`, `block`, `course`. Default: `single`, so each call starts a new session unless the caller asks otherwise.
- `session_key`: accepted only with `single`, either to name the session or to resume one returned earlier.

The result includes `session_key` and `session_id` so the caller can resume a `single` session.

## Migration

1. Add `session_key` as nullable.
2. Backfill each row from its profile's `orchestrator_class`:
   - `ThreadedLLMResponse`, `EducatorAssistantOrchestrator` → `block:<location_id>`
   - `FlashCardsOrchestrator` → `scope:<scope_id>`
   - `ContentSuggestionsOrchestrator` → `course:<course_id>`
3. Resolve collisions on `(user, profile, session_key)` without deleting history. In each group, one row keeps the key: the oldest by `created_at` for `course` (the row `CourseSessionOrchestrator` returns today), the most recent by `updated_at` otherwise. The other rows become `single:legacy-<row uuid>`, so they stay in the database but are no longer resolved by default.
4. Make `session_key` NOT NULL, add the new constraint and drop `unique_together`.

## Consequences

**Positive**

- Uniqueness is enforced by the database on every backend, including under concurrent requests.
- The sharing policy of each session is readable from the key itself.
- Three orchestrator bases collapse into one, and the `metadata['location_id']` workaround disappears.
- Callers without a UI scope can choose their session reach.

**Negative**

- Course and location information is duplicated between the key and the descriptive columns. The key is the source of truth for identity; the columns are written once at creation.
- Two scopes with the same profile on the same block now share a session for `ThreadedLLMResponse` and `EducatorAssistantOrchestrator`. If separate conversations are needed, each scope should use its own profile.
- A `scope` whose coverage is widened (for example by clearing its `course_id`) widens the sharing of its sessions accordingly.

## Out of scope

- Whether a change to an inline profile configuration should start a new session.
- Configuring the reach in the profile JSON.
