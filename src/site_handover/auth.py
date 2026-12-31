import html
import json
import secrets
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from mcp.server import MCPServer
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from site_handover.secrets import verify_password

HANDOVER_SCOPE = "handover"
OFFLINE_SCOPE = "offline_access"
ACCESS_TOKEN_TTL_SECONDS = 3600
REFRESH_TOKEN_TTL_SECONDS = 60 * 60 * 24 * 30
AUTH_CODE_TTL_SECONDS = 300
PENDING_LOGIN_TTL_SECONDS = 600
MAX_LOGIN_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 15 * 60

ALLOWED_REDIRECT_URIS = frozenset(
    {
        "https://claude.ai/api/mcp/auth_callback",
        "https://chatgpt.com/connector_platform_oauth_redirect",
    }
)


def is_allowed_redirect_uri(uri: str) -> bool:
    if uri in ALLOWED_REDIRECT_URIS:
        return True
    parsed = urlparse(uri)
    if parsed.scheme == "https" and parsed.hostname == "chatgpt.com" and not parsed.query and not parsed.fragment:
        parts = [part for part in parsed.path.split("/") if part]
        return len(parts) == 3 and parts[0] == "connector" and parts[1] == "oauth" and bool(parts[2])
    if parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"} and not parsed.query and not parsed.fragment:
        parts = [part for part in parsed.path.split("/") if part]
        if parts == ["callback"] or (len(parts) == 2 and parts[0] == "callback" and parts[1]):
            return parsed.port is None or parsed.port > 0
    return False


def _html_page(title: str, body: str, status_code: int = 200) -> HTMLResponse:
    content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex,nofollow">
  <title>{html.escape(title)}</title>
  <style>
    :root {{ color-scheme: light; }}
    body {{
      margin: 0;
      padding: 1rem;
      font-family: "Avenir Next", "Segoe UI", sans-serif;
      background: #f4f1ea;
      color: #1d1a16;
    }}
    main {{
      max-width: 28rem;
      margin: 8vh auto;
      padding: 2rem;
      background: #fff;
      border: 1px solid #ddd4c5;
      box-shadow: 0 16px 40px rgba(40, 32, 20, 0.08);
    }}
    h1 {{ font-size: 1.4rem; margin: 0 0 0.75rem; }}
    p {{ line-height: 1.5; }}
    label {{ display: block; font-weight: 600; margin: 1.25rem 0 0.4rem; }}
    input[type="password"] {{
      width: 100%;
      box-sizing: border-box;
      padding: 0.7rem 0.75rem;
      border: 1px solid #b9ae9c;
      font: inherit;
    }}
    button {{
      margin-top: 1.25rem;
      width: 100%;
      padding: 0.75rem;
      border: 0;
      background: #1d1a16;
      color: #fff;
      font: inherit;
      cursor: pointer;
    }}
    .note {{ color: #5c564c; font-size: 0.95rem; }}
    .error {{ color: #8a1f11; }}
  </style>
</head>
<body>
  <main>
    {body}
  </main>
</body>
</html>
"""
    return HTMLResponse(
        content,
        status_code=status_code,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


class OwnerOAuthProvider(OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]):
    def __init__(
        self,
        *,
        password_hash: str,
        issuer_url: str,
        resource_url: str,
        state_path: Path,
    ) -> None:
        self._password_hash = password_hash
        self._issuer_url = issuer_url.rstrip("/")
        self._resource_url = resource_url
        self._state_path = state_path
        self._lock = threading.Lock()
        self._clients: dict[str, OAuthClientInformationFull] = {}
        self._auth_codes: dict[str, AuthorizationCode] = {}
        self._access_tokens: dict[str, AccessToken] = {}
        self._refresh_tokens: dict[str, RefreshToken] = {}
        self._access_refresh: dict[str, str] = {}
        self._pending: dict[str, dict[str, Any]] = {}
        self._login_attempts: dict[str, list[float]] = {}
        self._load_state()

    def attach_routes(self, mcp: MCPServer) -> None:
        @mcp.custom_route("/login", methods=["GET"])
        async def login_page(request: Request) -> Response:
            return self.render_login(request)

        @mcp.custom_route("/login", methods=["POST"])
        async def login_submit(request: Request) -> Response:
            return await self.submit_login(request)

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        return self._clients.get(client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        if not client_info.client_id:
            raise RegistrationError("invalid_client_metadata", "No client_id provided.")
        redirect_uris = [str(uri) for uri in client_info.redirect_uris or []]
        if not redirect_uris:
            raise RegistrationError("invalid_redirect_uri", "At least one redirect URI is required.")
        for uri in redirect_uris:
            if not is_allowed_redirect_uri(uri):
                raise RegistrationError(
                    "invalid_redirect_uri",
                    "Redirect URI is not allowed for this server.",
                )
        if client_info.scope is None:
            client_info.scope = f"{HANDOVER_SCOPE} {OFFLINE_SCOPE}"
        with self._lock:
            self._clients[client_info.client_id] = client_info
            self._save_state()

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        redirect_uri = str(params.redirect_uri)
        if not is_allowed_redirect_uri(redirect_uri):
            raise AuthorizeError("invalid_request", "Redirect URI is not allowed for this server.")
        resource = params.resource or self._resource_url
        if resource.rstrip("/") != self._resource_url.rstrip("/"):
            raise AuthorizeError("invalid_target", "Token resource does not match this MCP server.")
        pending_id = secrets.token_urlsafe(32)
        scopes = params.scopes or [HANDOVER_SCOPE]
        if HANDOVER_SCOPE not in scopes:
            scopes = [HANDOVER_SCOPE, *[scope for scope in scopes if scope != HANDOVER_SCOPE]]
        with self._lock:
            self._purge_expired()
            self._pending[pending_id] = {
                "client_id": client.client_id,
                "client_name": client.client_name or "MCP client",
                "redirect_uri": redirect_uri,
                "redirect_uri_provided_explicitly": params.redirect_uri_provided_explicitly,
                "code_challenge": params.code_challenge,
                "state": params.state,
                "scopes": scopes,
                "resource": self._resource_url,
                "expires_at": time.time() + PENDING_LOGIN_TTL_SECONDS,
            }
        return f"{self._issuer_url}/login?pending={pending_id}"

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        code = self._auth_codes.get(authorization_code)
        if code is None or code.client_id != client.client_id:
            return None
        return code

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        with self._lock:
            stored = self._auth_codes.pop(authorization_code.code, None)
            if stored is None or stored.client_id != client.client_id:
                raise TokenError("invalid_grant", "Authorization code is invalid.")
            return self._issue_tokens(
                client_id=client.client_id or stored.client_id,
                scopes=stored.scopes,
                resource=stored.resource or self._resource_url,
                subject=stored.subject or "owner",
            )

    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str) -> RefreshToken | None:
        token = self._refresh_tokens.get(refresh_token)
        if token is None or token.client_id != client.client_id:
            return None
        if token.expires_at and token.expires_at < time.time():
            with self._lock:
                self._refresh_tokens.pop(refresh_token, None)
                self._save_state()
            return None
        return token

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        with self._lock:
            stored = self._refresh_tokens.pop(refresh_token.token, None)
            if stored is None or stored.client_id != client.client_id:
                raise TokenError("invalid_grant", "Refresh token is invalid.")
            granted = scopes or stored.scopes
            if not set(granted).issubset(set(stored.scopes)):
                raise TokenError("invalid_scope", "Refresh token cannot grant extra scopes.")
            self._revoke_access_tokens_for_refresh(stored.token)
            issued = self._issue_tokens(
                client_id=stored.client_id,
                scopes=granted,
                resource=stored.resource or self._resource_url,
                subject=stored.subject or "owner",
            )
            self._save_state()
            return issued

    async def load_access_token(self, token: str) -> AccessToken | None:
        access = self._access_tokens.get(token)
        if access is None:
            return None
        if access.expires_at and access.expires_at < time.time():
            self._access_tokens.pop(token, None)
            return None
        return access

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        with self._lock:
            if isinstance(token, AccessToken):
                self._access_tokens.pop(token.token, None)
                self._access_refresh.pop(token.token, None)
            else:
                self._refresh_tokens.pop(token.token, None)
                self._revoke_access_tokens_for_refresh(token.token)
            self._save_state()

    def render_login(self, request: Request, error: str | None = None) -> Response:
        return self.render_login_for(request.query_params.get("pending", ""), error=error)

    def render_login_for(self, pending_id: str, error: str | None = None) -> Response:
        pending = self._pending.get(pending_id)
        if pending is None or pending["expires_at"] < time.time():
            return _html_page(
                "Sign-in expired",
                "<h1>Sign-in expired</h1><p>Start the Claude or ChatGPT connection again.</p>",
                status_code=400,
            )
        client_name = html.escape(str(pending["client_name"]))
        redirect_host = html.escape(urlparse(str(pending["redirect_uri"])).hostname or "the connecting app")
        error_html = f'<p class="error">{html.escape(error)}</p>' if error else ""
        body = f"""
    <h1>Connect to site handover</h1>
    <p><strong>{client_name}</strong> wants access to this server and will return to <strong>{redirect_host}</strong></p>
    <p class="note">Use the owner passphrase for this project. Do not enter your Claude or ChatGPT password.</p>
    {error_html}
    <form method="post" action="/login">
      <input type="hidden" name="pending" value="{html.escape(pending_id)}">
      <label for="password">Owner passphrase</label>
      <input id="password" name="password" type="password" autocomplete="current-password" required>
      <button type="submit">Allow access</button>
    </form>
"""
        return _html_page("Connect to site handover", body)

    async def submit_login(self, request: Request) -> Response:
        form = await request.form()
        pending_id = form.get("pending")
        password = form.get("password")
        if not isinstance(pending_id, str) or not isinstance(password, str):
            return _html_page("Sign-in failed", "<h1>Sign-in failed</h1><p>Missing sign-in details.</p>", 400)

        client_ip = request.client.host if request.client else "unknown"
        if self._too_many_attempts(client_ip):
            return _html_page(
                "Too many attempts",
                "<h1>Too many attempts</h1><p>Wait 15 minutes, then start the connection again.</p>",
                429,
            )

        pending = self._pending.get(pending_id)
        if pending is None or pending["expires_at"] < time.time():
            return _html_page(
                "Sign-in expired",
                "<h1>Sign-in expired</h1><p>Start the Claude or ChatGPT connection again.</p>",
                400,
            )

        if not verify_password(password, self._password_hash):
            self._record_attempt(client_ip)
            return self.render_login_for(pending_id, error="That passphrase is not correct.")

        with self._lock:
            self._pending.pop(pending_id, None)
            code_value = secrets.token_urlsafe(32)
            self._auth_codes[code_value] = AuthorizationCode(
                code=code_value,
                client_id=str(pending["client_id"]),
                redirect_uri=AnyUrl(str(pending["redirect_uri"])),
                redirect_uri_provided_explicitly=bool(pending["redirect_uri_provided_explicitly"]),
                expires_at=time.time() + AUTH_CODE_TTL_SECONDS,
                scopes=list(pending["scopes"]),
                code_challenge=str(pending["code_challenge"]),
                resource=str(pending["resource"]),
                subject="owner",
            )
        redirect = construct_redirect_uri(
            str(pending["redirect_uri"]),
            code=code_value,
            state=pending["state"],
            iss=self._issuer_url + "/",
        )
        return RedirectResponse(redirect, status_code=302, headers={"Cache-Control": "no-store"})

    def _issue_tokens(self, *, client_id: str, scopes: list[str], resource: str, subject: str) -> OAuthToken:
        access_value = secrets.token_urlsafe(32)
        refresh_value = secrets.token_urlsafe(32)
        now = int(time.time())
        access = AccessToken(
            token=access_value,
            client_id=client_id,
            scopes=scopes,
            expires_at=now + ACCESS_TOKEN_TTL_SECONDS,
            resource=resource,
            subject=subject,
        )
        refresh = RefreshToken(
            token=refresh_value,
            client_id=client_id,
            scopes=scopes,
            expires_at=now + REFRESH_TOKEN_TTL_SECONDS,
            resource=resource,
            subject=subject,
        )
        self._access_tokens[access_value] = access
        self._refresh_tokens[refresh_value] = refresh
        self._access_refresh[access_value] = refresh_value
        self._save_state()
        return OAuthToken(
            access_token=access_value,
            token_type="Bearer",
            expires_in=ACCESS_TOKEN_TTL_SECONDS,
            refresh_token=refresh_value,
            scope=" ".join(scopes),
        )

    def _revoke_access_tokens_for_refresh(self, refresh_token: str) -> None:
        stale = [token for token, linked in self._access_refresh.items() if linked == refresh_token]
        for token in stale:
            self._access_tokens.pop(token, None)
            self._access_refresh.pop(token, None)

    def _too_many_attempts(self, client_ip: str) -> bool:
        now = time.time()
        attempts = [stamp for stamp in self._login_attempts.get(client_ip, []) if now - stamp < LOGIN_WINDOW_SECONDS]
        self._login_attempts[client_ip] = attempts
        return len(attempts) >= MAX_LOGIN_ATTEMPTS

    def _record_attempt(self, client_ip: str) -> None:
        self._login_attempts.setdefault(client_ip, []).append(time.time())

    def _purge_expired(self) -> None:
        now = time.time()
        self._pending = {key: value for key, value in self._pending.items() if value["expires_at"] >= now}
        self._auth_codes = {key: value for key, value in self._auth_codes.items() if value.expires_at >= now}

    def _load_state(self) -> None:
        if not self._state_path.exists():
            return
        payload = json.loads(self._state_path.read_text(encoding="utf-8"))
        self._clients = {
            client_id: OAuthClientInformationFull.model_validate(client)
            for client_id, client in payload.get("clients", {}).items()
        }
        self._refresh_tokens = {
            token: RefreshToken.model_validate(item) for token, item in payload.get("refresh_tokens", {}).items()
        }

    def _save_state(self) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "clients": {client_id: client.model_dump(mode="json") for client_id, client in self._clients.items()},
            "refresh_tokens": {token: item.model_dump(mode="json") for token, item in self._refresh_tokens.items()},
        }
        tmp_path = self._state_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        tmp_path.chmod(0o600)
        tmp_path.replace(self._state_path)
        self._state_path.chmod(0o600)
