# Same server, two hosts

Claude Desktop can launch the local stdio server.

Claude custom connectors and ChatGPT custom MCP servers both call one HTTPS URL:

```text
https://your-tunnel-host.example/mcp
```

Start the server with that hostname allowed:

```bash
site-handover --http --port 8000 --public-host your-tunnel-host.example
```
