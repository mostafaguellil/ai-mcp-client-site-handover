# Same server, two hosts

Claude Desktop can launch the local stdio server. Your Claude login stays in the Claude app.

Claude custom connectors and ChatGPT custom MCP servers both call one HTTPS URL:

```text
https://your-tunnel-host.example/mcp
```

Start the server with that hostname allowed:

```bash
site-handover init-secrets
site-handover --http --port 8000 --public-host your-tunnel-host.example
```

Both apps then use OAuth. On the project login page, enter the owner passphrase. Do not enter a Claude or ChatGPT password.
