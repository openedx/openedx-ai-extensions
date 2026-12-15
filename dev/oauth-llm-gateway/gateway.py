"""
Tiny OAuth2-protected LLM gateway for local testing.

POST /oauth/token  -> client_credentials grant, returns a short-lived bearer token.
ANY  /v1/...       -> requires that bearer token, then proxies to UPSTREAM (OpenAI-compatible, e.g. Ollama).
"""
import json
import os
import secrets
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

CLIENT_ID = os.environ.get("CLIENT_ID", "openedx")
CLIENT_SECRET = os.environ.get("CLIENT_SECRET", "s3cret")
TOKEN_TTL = int(os.environ.get("TOKEN_TTL", "300"))
UPSTREAM = os.environ.get("UPSTREAM", "http://ollama:11434").rstrip("/")
UPSTREAM_API_KEY = os.environ.get("UPSTREAM_API_KEY", "")
TOKENS = {}  # token -> expires_at


class Handler(BaseHTTPRequestHandler):
    """HTTP/1.0 handler: the connection closes after each response, so streaming needs no chunking."""

    def _json(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def do_POST(self):  # noqa: N802
        if self.path == "/oauth/token":
            form = {k: v[0] for k, v in parse_qs(self._body().decode()).items()}
            if form.get("grant_type") != "client_credentials":
                return self._json(400, {"error": "unsupported_grant_type"})
            if (form.get("client_id"), form.get("client_secret")) != (CLIENT_ID, CLIENT_SECRET):
                return self._json(401, {"error": "invalid_client"})
            token = secrets.token_urlsafe(24)
            TOKENS[token] = time.time() + TOKEN_TTL
            print(f"issued token {token[:6]}... scope={form.get('scope')}", flush=True)
            return self._json(200, {"access_token": token, "token_type": "Bearer", "expires_in": TOKEN_TTL})
        return self._proxy()

    def do_GET(self):  # noqa: N802
        return self._proxy()

    def do_DELETE(self):  # noqa: N802
        return self._proxy()

    def _proxy(self):
        if not self.path.startswith("/v1/"):
            return self._json(404, {"error": "not_found"})
        token = self.headers.get("Authorization", "").removeprefix("Bearer ")
        if TOKENS.get(token, 0) < time.time():
            print(f"rejected {self.command} {self.path}", flush=True)
            return self._json(401, {"error": {"message": "invalid or expired token", "type": "invalid_request_error"}})
        print(f"accepted {self.command} {self.path} token {token[:6]}...", flush=True)

        body = self._body() if self.command == "POST" else None
        headers = {"Content-Type": self.headers.get("Content-Type", "application/json")}
        if UPSTREAM_API_KEY:
            headers["Authorization"] = f"Bearer {UPSTREAM_API_KEY}"
        req = urllib.request.Request(UPSTREAM + self.path, data=body, headers=headers, method=self.command)
        try:
            resp = urllib.request.urlopen(req, timeout=300)
        except urllib.error.HTTPError as err:
            resp = err
        self.send_response(resp.status)
        self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
        self.end_headers()
        while chunk := resp.read1(8192):
            self.wfile.write(chunk)
            self.wfile.flush()


if __name__ == "__main__":
    print(f"gateway on :8000 -> {UPSTREAM}", flush=True)
    ThreadingHTTPServer(("", 8000), Handler).serve_forever()
