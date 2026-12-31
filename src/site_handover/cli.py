import argparse
import sys

from mcp.server.transport_security import TransportSecuritySettings

from site_handover.secrets import (
    default_oauth_state_path,
    generate_owner_password,
    hash_password,
    load_local_env,
    owner_password_hash,
    project_root,
    write_env_file,
)
from site_handover.server import create_http_server, mcp


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the client site handover MCP server.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        choices=["init-secrets"],
        help="Create a local owner passphrase for Claude and ChatGPT connections.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace an existing local .env when used with init-secrets.",
    )
    parser.add_argument(
        "--http",
        action="store_true",
        help="Serve Streamable HTTP on /mcp instead of stdio.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind address.")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port.")
    parser.add_argument(
        "--public-host",
        help="Public hostname allowed through DNS-rebinding protection, for a tunnel or reverse proxy.",
    )
    args = parser.parse_args()
    load_local_env()

    if args.command == "init-secrets":
        _init_secrets(force=args.force)
        return

    if not args.http:
        mcp.run()
        return

    password_hash = owner_password_hash()
    if not password_hash:
        print(
            "HTTP mode needs a local owner passphrase. Run: site-handover init-secrets",
            file=sys.stderr,
        )
        raise SystemExit(1)

    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        print(
            "Refusing to bind HTTP on a public interface. Keep --host 127.0.0.1 and publish it through HTTPS.",
            file=sys.stderr,
        )
        raise SystemExit(1)

    issuer_url, resource_url = _public_urls(args.host, args.port, args.public_host)
    server, _provider = create_http_server(
        password_hash=password_hash,
        issuer_url=issuer_url,
        resource_url=resource_url,
        state_path=default_oauth_state_path(),
    )

    security = None
    if args.public_host:
        security = TransportSecuritySettings(
            allowed_hosts=[
                args.public_host,
                f"{args.public_host}:*",
                "127.0.0.1",
                "127.0.0.1:*",
                "localhost",
                "localhost:*",
            ],
            allowed_origins=[],
        )

    server.run(
        transport="streamable-http",
        host=args.host,
        port=args.port,
        stateless_http=True,
        transport_security=security,
    )


def _init_secrets(*, force: bool) -> None:
    env_path = project_root() / ".env"
    if env_path.exists() and not force:
        print(f"{env_path} already exists. Re-run with --force to replace the owner passphrase.")
        raise SystemExit(1)
    password = generate_owner_password()
    write_env_file(env_path, hash_password(password))
    print("Created a local owner passphrase for Claude and ChatGPT connections.")
    print("Store it in a password manager. It is shown only once:")
    print(password)
    print("Do not paste this passphrase, or your Claude/ChatGPT password, into the repository.")


def _public_urls(host: str, port: int, public_host: str | None) -> tuple[str, str]:
    if public_host:
        origin = f"https://{public_host.removeprefix('https://').removeprefix('http://').rstrip('/')}"
    else:
        origin = f"http://{host}:{port}"
    return origin, f"{origin}/mcp"


if __name__ == "__main__":
    main()
