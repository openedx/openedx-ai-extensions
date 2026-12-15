# 0014 - Workflow API signatures for the `ai_extensions.v1` XBlock service

## Status

Proposed. Depends on ADR 0013 (explicit session key) and must be merged after it.

## Context

The XBlock library now lets an installed package offer a runtime service through the `xblock.service.v1` entry-point group ([openedx/XBlock#927](https://github.com/openedx/XBlock/pull/927), XBlock ADR 0001 "Service entry points"). Its rules shape this API:

- The provider is instantiated as `provider_class(xblock=block)`, once per `service()` call. It is bound to the block that requested it.
- The service name must end in its major API version (`.v<N>`). A plugin service is a public API consumed by XBlocks its provider does not control, so a backwards-incompatible change requires registering a new name.
- Blocks declare the service with `@XBlock.needs` or `@XBlock.wants`. A wanted service that is not installed resolves to `None`.

ADR 0013 makes a session independent of `AIWorkflowScope`: its identity is `(user, profile, session_key)`, and callers without a UI scope choose a `session_reach` (`single`, `block`, `course`) and optionally a `session_key` for `single`.

This ADR decides the shape of the API that `openedx-ai-extensions` offers to XBlocks under the name `ai_extensions.v1`. It explains the decisions behind the signatures; it does not specify every parameter.

## Decision

### Three methods: two entry points and one lookup

The service offers two signatures that run a workflow and differ only in where the profile comes from, plus one method to find the profiles that can be run by reference:

```python
service = self.runtime.service(self, "ai_extensions.v1")

# By reference: run a profile stored in the database.
service.run_profile("flashcards-default", input=..., action="run", session_reach="block")

# Inline: run a profile defined by the caller, for example stored in an XBlock field.
service.run_config(config, input=..., action="run", session_reach="single", session_key=...)
```

Both accept the same remaining parameters, run through the same internal path, and return the same result.

```python
# Discovery: the stored profiles, to learn the slug that run_profile takes.
service.get_profiles()
# [{"slug": "flashcards-default", "description": "...", "config": {...}}, ...]
```

### Discovering profiles

`run_profile` takes a slug, and an XBlock author has no other way to know which slugs exist. `get_profiles()` returns every stored profile as a list of `{"slug", "description", "config"}`, ordered by slug.

- **No sensitive keys.** `config` is the effective configuration with every key of the project's sensitive-key list removed at any depth (the same list and the same function the inline profiles use before they are stored), so provider credentials never reach an XBlock. The keys are removed, not masked, so the shape does not hint at which credentials exist.
- **Inline profiles are not listed.** They are identified by their content, created per call, and meant to be referenced through the block that defined them, not by slug.
- **Read-only and unfiltered by block.** The method takes no parameters and creates nothing. It returns the same list to every block, like the profile admin list for any staff user; it is not scoped to a course.

**`action`** names the orchestrator method to call, defaulting to `"run"`, exactly as the REST API does today through `AIWorkflowScope.execute`. The available actions depend on the profile's `orchestrator_class` (`run`, `run_async`, `get_run_status`, `clear_session`, ...). The v1 contract covers the dispatch mechanism, not the list of actions of each orchestrator.

### Context comes from the bound block

Since the provider is bound to the requesting block, the service derives `course_id` and `location_id` from the block's usage key, and the user from the runtime's `user` service. Callers do not pass them, so they cannot request the `block` or `course` reach of another block or course.

### No scope

`AIWorkflowScope` is a UI concept: it decides which profile is shown where. The service never takes or returns one. Sessions created through it have `scope=None`, and the `scope` reach stays unavailable to callers, as ADR 0013 already states.

### Inline profiles are stored

ADR 0013 needs a stored profile for the session identity: a session with `profile=NULL` would escape the unique constraint on MySQL. An inline configuration is therefore persisted as an `AIWorkflowProfile`, identified by its content.

The inline configuration has the shape of an effective profile, the same as the templates in `workflows/profiles/base/`:

```json
{
  "orchestrator_class": "ThreadedLLMResponse",
  "processor_config": {
    "LLMProcessor": {"function": "...", "provider": "default", "api_key": "..."}
  },
  "actuator_config": {},
  "schema_version": "1.0"
}
```

`actuator_config` holds UI components, which an XBlock never uses through this API. It defaults to empty; when sent it is accepted and stored as is.

On each call:

1. **Strip secrets.** Every key in the project's sensitive-key list (today `api_key`, `apikey`, `secret`, `password`, `token`, at any depth) is removed from a copy of the configuration.
2. **Normalize.** Missing `actuator_config` and `schema_version` are filled with their defaults, and keys are sorted.
3. **Hash and `get_or_create`** a profile with slug `inline-<hash>`, using an empty base template `profiles/base/inline.json` and the full normalized configuration as `content_patch`. The effective configuration rebuilt from the row is exactly what was sent, minus secrets, and the model does not change.
4. **Run with the configuration as received, secrets included,** even when step 3 returned an existing row. The stored profile only provides the session identity; it never replaces the caller's credentials.

Two configurations that differ only in their secrets map to the same profile and therefore to the same sessions.

Inline profiles are flagged as such, read-only in the admin (editing one would change its content without changing its hash), and cannot be assigned to an `AIWorkflowScope`. They are validated with the same schema as admin-created profiles. Defining one requires no new permission: whoever can edit the XBlock defines its profile, and installing the XBlock is the trust decision, as in the XBlock ADR.

### Secrets never leave the call

Because secrets are never stored:

- **Async runs:** `action="run_async"` with an inline configuration that carried secrets is rejected before enqueueing. Secrets are not passed through Celery, so they never reach the broker or task logs. Without inline secrets, async runs use the stored profile and the server's provider credentials.
- **Reads outside a call** (history in the admin or UI, `get_remote_thread`) use the stored profile and the server's credentials for its `provider`. Local history always works; if no server credentials exist, only the remote thread is unavailable. A later call that sends the secrets again resumes the session normally.

### Async through actions

The service adds no async-specific methods. A caller starts a run with `action="run_async"` and polls it with `action="get_run_status"`, passing the `session_key` returned by the first call. For `block` and `course` the key can be recomputed, so passing it is optional; for `single` it is required.

### Result envelope

Every call returns:

```python
{"result": <whatever the action returned>, "session_key": "...", "session_id": "..."}
```

The action's return value is wrapped, not merged: actions return different shapes, not always dicts, and merging could overwrite their keys.

Streaming is not part of v1. When an action returns a generator, the service consumes it and returns the complete response, since XBlock handlers work request/response. Streaming can be added later as an optional parameter without breaking v1.

### Errors are part of the contract

The service raises its own exception hierarchy under one base class (for example `AIExtensionsError`):

- profile not found (unknown slug),
- invalid configuration (schema errors, async with inline secrets),
- unsupported action for the profile's orchestrator,
- invalid session reach or key (the validations of ADR 0013),
- LLM failure, wrapping the provider error.

XBlocks never see LiteLLM exception types, so they do not depend on LiteLLM. A service that is not installed is handled by `@XBlock.wants`, which resolves to `None`.

### What v1 covers

The three methods, the session parameters of the two run signatures, `action`, the result envelope and the exception hierarchy form the `ai_extensions.v1` contract. Adding an optional parameter is backwards compatible. Removing or changing a parameter, the envelope or the hierarchy requires registering `ai_extensions.v2`.

## Consequences

**Positive**

- XBlocks get one stable, versioned entry point and degrade gracefully when the plugin is not installed.
- Stored and inline profiles share one execution path and one session model.
- Inline profiles keep the database uniqueness guarantee of ADR 0013 and every session reach.
- Caller credentials are used but never stored, queued or logged.

**Negative**

- Inline profiles accumulate rows: every distinct configuration creates one, and nothing removes them.
- Inline configurations with secrets can only run synchronously.
- History reads outside a call depend on server credentials for the remote thread.
- `get_profiles()` exposes the configuration of every stored profile to any XBlock that wants the service, minus credentials. Prompts, models and options of stored profiles become visible to course authors' code.
- Orchestrator method names become part of what XBlocks call; renaming an action breaks callers even though the v1 contract itself does not change.

## Out of scope

- REST endpoints.
- Streaming responses to XBlocks.
- Cleanup of unused inline profiles.
- The list of actions each orchestrator supports.
- Memoizing the service provider per runtime (left open by the XBlock ADR).
- The full definition of each signature.
