# OAuth2-protected LLM (local)

> **Temporary:** this folder is only here so reviewers can test the OAuth provider support.
> Drop the commit that adds it before merging.

Ollama running behind a small OAuth2 gateway that uses the `client_credentials` grant. It joins Tutor's `tutor_dev_default` network.

```sh
docker compose up -d
docker compose exec ollama ollama pull qwen2.5:0.5b
```

- Token: `POST http://oauth-llm:8000/oauth/token` (on the host: `localhost:8800`), client `openedx` / `s3cret`, token TTL 300s
- LLM: `http://oauth-llm:8000/v1/*`. Requests without a valid bearer token get a 401.
- `docker logs -f oauth-llm-gateway-oauth-llm-1` shows each token issued, accepted or rejected.

To test it from the UI, add the provider to Tutor:

```yaml
AI_EXTENSIONS:
  oauth_llm:
    MODEL: openai/qwen2.5:0.5b
    API_BASE: http://oauth-llm:8000/v1
    OAUTH_TOKEN_URL: http://oauth-llm:8000/oauth/token
    OAUTH_CLIENT_ID: openedx
    OAUTH_CLIENT_SECRET: s3cret
```

Then point a profile at `"provider": "oauth_llm"`.
