# AI MCP Client Site Handover

MCP server for fictional client network handovers. Claude and ChatGPT can look up the same sample sites, checklists, VLANs, and controller details.

All records in this repository are made up. Do not add real client passwords, public IPs, or production configs.

## What it does

Ask either assistant:

- Which sites still need attention?
- Prepare the handover for the Marais pop-up.
- What ports does the Omada controller need?
- Record that the guest Wi-Fi drop was reproduced after 18:00.

The server answers from one local dataset:

| Site id | Client | Site | Controller | Status |
| --- | --- | --- | --- | --- |
| `northline-marais` | Northline Retail | Marais Pop-up | UniFi | attention |
| `atelier-lumiere-lyon` | Atelier Lumiere | Lyon Showroom | Omada | ready |
| `harbor-clinic-nantes` | Harbor Clinic | Nantes Practice | FortiGate | blocked |

## Tools

| Tool | Purpose |
| --- | --- |
| `list_sites` | List sites, optionally by status |
| `search_sites` | Search by client, city, controller, or issue |
| `get_site` | Return one full site record |
| `get_handover_checklist` | Return remaining handover tasks |
| `list_required_ports` | Return the lab port reference for UniFi, Omada, or FortiGate |
| `add_site_note` | Save a note on a site |

The server also exposes:

- resource `sites://index`
- resource template `site://{site_id}`
- prompts `handover_brief` and `visit_checklist`

## Setup

Python 3.11 or newer is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Run the tests:

```bash
pytest
```

## Run locally

Claude Desktop and other local hosts launch the server over stdio:

```bash
site-handover
```

The command waits for a host. That is expected.

For Claude and ChatGPT connectors, run the same server over HTTP:

```bash
site-handover --http --port 8000
```

The MCP endpoint is `http://127.0.0.1:8000/mcp`.

## Connect Claude Desktop

Edit `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "client-site-handover": {
      "command": "/absolute/path/to/ai-mcp-client-site-handover/.venv/bin/site-handover"
    }
  }
}
```

Quit Claude Desktop completely and open it again. Then ask: `List the fictional sites that are not ready.`

## Connect Claude and ChatGPT to the same HTTP server

Both cloud connectors need a public HTTPS URL. They cannot call `127.0.0.1`.

1. Start the server with the public hostname of your tunnel or reverse proxy:

```bash
site-handover --http --host 127.0.0.1 --port 8000 --public-host your-tunnel-host.example
```

2. Publish that local port through an HTTPS tunnel.
3. Use `https://your-tunnel-host.example/mcp` in both apps.

Claude:

1. Open Connectors.
2. Choose Add custom connector.
3. Paste the HTTPS MCP URL.
4. Use no sign-in for this fictional lab server.

ChatGPT, on the web:

1. Open [chatgpt.com/plugins](https://chatgpt.com/plugins).
2. Choose Add custom MCP server.
3. Paste the same HTTPS MCP URL.
4. Install the plugin, then mention it in a chat with `@`.

ChatGPT custom MCP servers are documented for Business and Enterprise/Edu workspaces. If your personal account does not show **Add custom MCP server**, Claude can still use the server.

## Notes

Saved notes go to `var/notes.json`. That file is local and is not committed.

The port lists are a lab reference for this project. Confirm the ports on the controller release you actually deploy.

## Safety

This lab server has no login. Keep it on your machine, or behind a temporary tunnel, and only with the fictional dataset.
