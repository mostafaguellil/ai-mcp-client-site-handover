import base64
import hashlib
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from starlette.testclient import TestClient

from site_handover.auth import is_allowed_redirect_uri
from site_handover.secrets import hash_password, verify_password
from site_handover.server import create_http_server


def test_password_hash_round_trip() -> None:
    stored = hash_password("correct-horse")
    assert verify_password("correct-horse", stored) is True
    assert verify_password("wrong-horse", stored) is False


def test_redirect_allowlist() -> None:
    assert is_allowed_redirect_uri("https://claude.ai/api/mcp/auth_callback") is True
    assert is_allowed_redirect_uri("https://chatgpt.com/connector_platform_oauth_redirect") is True
    assert is_allowed_redirect_uri("https://chatgpt.com/connector/oauth/abc123") is True
    assert is_allowed_redirect_uri("http://127.0.0.1:3118/callback") is True
    assert is_allowed_redirect_uri("http://127.0.0.1/callback/XuuuHAzzHOni") is True
    assert is_allowed_redirect_uri("http://localhost:1455/callback/abc123") is True
    assert is_allowed_redirect_uri("https://evil.example/callback") is False
    assert is_allowed_redirect_uri("https://chatgpt.com/connector/oauth/abc/extra") is False
    assert is_allowed_redirect_uri("http://127.0.0.1/callback/abc/extra") is False
    assert is_allowed_redirect_uri("http://evil.example/callback") is False


def _pkce_pair() -> tuple[str, str]:
    verifier = "a" * 64
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def test_http_mcp_requires_oauth(tmp_path: Path) -> None:
    password = "owner-passphrase"
    server, _provider = create_http_server(
        password_hash=hash_password(password),
        issuer_url="http://127.0.0.1:8000",
        resource_url="http://127.0.0.1:8000/mcp",
        state_path=tmp_path / "oauth.json",
    )
    app = server.streamable_http_app(stateless_http=True, host="127.0.0.1")
    with TestClient(app) as client:
        denied = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        assert denied.status_code == 401

        metadata = client.get("/.well-known/oauth-authorization-server")
        assert metadata.status_code == 200
        payload = metadata.json()
        assert payload["code_challenge_methods_supported"] == ["S256"]
        assert payload["registration_endpoint"].endswith("/register")

        resource = client.get("/.well-known/oauth-protected-resource/mcp")
        assert resource.status_code == 200
        assert resource.json()["resource"] == "http://127.0.0.1:8000/mcp"

        registered = client.post(
            "/register",
            json={
                "redirect_uris": ["https://claude.ai/api/mcp/auth_callback"],
                "token_endpoint_auth_method": "none",
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "client_name": "Claude",
            },
        )
        assert registered.status_code == 201
        client_id = registered.json()["client_id"]

        rejected = client.post(
            "/register",
            json={
                "redirect_uris": ["https://evil.example/callback"],
                "token_endpoint_auth_method": "none",
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
            },
        )
        assert rejected.status_code == 400

        verifier, challenge = _pkce_pair()
        authorize = client.get(
            "/authorize",
            params={
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "xyz",
                "scope": "handover",
                "resource": "http://127.0.0.1:8000/mcp",
            },
            follow_redirects=False,
        )
        assert authorize.status_code == 302
        login_url = authorize.headers["location"]
        pending = parse_qs(urlparse(login_url).query)["pending"][0]

        login_page = client.get("/login", params={"pending": pending})
        assert login_page.status_code == 200
        assert "Do not enter your Claude or ChatGPT password." in login_page.text

        failed = client.post("/login", data={"pending": pending, "password": "nope"})
        assert failed.status_code == 200
        assert "not correct" in failed.text

        allowed = client.post(
            "/login",
            data={"pending": pending, "password": password},
            follow_redirects=False,
        )
        assert allowed.status_code == 302
        redirected = urlparse(allowed.headers["location"])
        assert redirected.netloc == "claude.ai"
        code = parse_qs(redirected.query)["code"][0]

        token = client.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
                "client_id": client_id,
                "code_verifier": verifier,
                "resource": "http://127.0.0.1:8000/mcp",
            },
        )
        assert token.status_code == 200
        access_token = token.json()["access_token"]

        authorized = client.post(
            "/mcp",
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
            json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
        )
        assert authorized.status_code != 401
