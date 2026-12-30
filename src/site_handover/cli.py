import argparse

from mcp.server.transport_security import TransportSecuritySettings

from site_handover.server import mcp


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the fictional client site handover MCP server.",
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

    if not args.http:
        mcp.run()
        return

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

    mcp.run(
        transport="streamable-http",
        host=args.host,
        port=args.port,
        stateless_http=True,
        transport_security=security,
    )


if __name__ == "__main__":
    main()
