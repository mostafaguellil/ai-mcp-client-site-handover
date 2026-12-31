# Client Site Handover MCP

MCP server for client network handovers. Claude and ChatGPT can look up the same sites, checklists, VLANs, and controller details from one source of truth.

This repository is meant to be shown as a working project. It contains no Claude passwords, no ChatGPT passwords, and no client secrets.

## How it works

Claude Desktop can launch the server locally. Claude and ChatGPT cloud connectors reach the same server through HTTPS. They sign in with this project's owner passphrase, then call the handover tools against one site dataset.

![Architecture of Claude, ChatGPT, OAuth, and the site handover MCP server](docs/architecture.png)

The Marais pop-up is the site used in the screenshots below. The server returns this topology, the VLANs, and the remaining checklist.

![Marais Pop-up network topology with UniFi gateway, switch, access points, and POS VLAN](docs/marais-topology.png)

![Claude using the Site Handover connector to prepare a Marais pop-up handover](docs/screenshots/claude-handover.png)

## Screenshots

Claude connected to the server, signed in with the project owner passphrase, and used the handover tools.

| Connector | Login |
| --- | --- |
| ![Site Handover custom connector in Claude, with read-only and write tools listed](docs/screenshots/claude-connector.png) | ![Project login page asking for the owner passphrase, not a Claude or ChatGPT password](docs/screenshots/oauth-login.png) |

![Site Handover listed as an active custom connector in Claude](docs/screenshots/claude-plugin-active.png)

The public hostname in these screenshots is a placeholder. The live tunnel URL, passphrase, and `.env` stay off GitHub.

## What it does

Ask either assistant:

- Which sites still need attention?
- Prepare the handover for the Marais pop-up.
- What ports does the Omada controller need?
- Record that the guest Wi-Fi drop was reproduced after 18:00.

The server answers from one dataset:

| Site id | Client | Site | Controller | Status |
| --- | --- | --- | --- | --- |
| `northline-marais` | Northline Retail | Marais Pop-up | UniFi | attention |
| `atelier-lumiere-lyon` | Atelier Lumiere | Lyon Showroom | Omada | ready |
| `harbor-clinic-nantes` | Harbor Clinic | Nantes Practice | FortiGate | blocked |

The public records are sanitized: topology, VLANs, devices, and checklists, with no passwords or Wi-Fi keys. Live client files stay on your machine through `SITE_HANDOVER_DATA`.

## Tools

| Tool | Purpose |
| --- | --- |
| `list_sites` | List sites, optionally by status |
| `search_sites` | Search by client, city, controller, or issue |
| `get_site` | Return one full site record |
| `get_handover_checklist` | Return remaining handover tasks |
| `list_required_ports` | Return the port reference for UniFi, Omada, or FortiGate |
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

Create the local owner passphrase used when Claude or ChatGPT connect over HTTPS:

```bash
site-handover init-secrets
```

Store that passphrase in a password manager. It is written only as a hash in `.env`, and `.env` is not committed.

## Run locally

Claude Desktop and other local hosts launch the server over stdio:

```bash
site-handover
```

The command waits for a host. That is expected. Your Claude login stays in Claude Desktop. This process never sees that password.

For Claude and ChatGPT connectors, run the same server over HTTP:

```bash
site-handover --http --port 8000
```

The MCP endpoint is `http://127.0.0.1:8000/mcp`. Unauthenticated requests are rejected.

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

Quit Claude Desktop completely and open it again. Then ask: `List the sites that are not ready.`

Do not put your Claude password, a ChatGPT password, or the owner passphrase in that config file.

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
4. Choose OAuth / Sign in now.
5. When the project login page opens, enter the owner passphrase from `init-secrets`. Do not enter your Claude password there.

ChatGPT, on the web:

1. Open [chatgpt.com/plugins](https://chatgpt.com/plugins).
2. Choose Add custom MCP server.
3. Paste the same HTTPS MCP URL.
4. Choose OAuth.
5. Sign in with the same owner passphrase, then mention the plugin in a chat with `@`.

ChatGPT custom MCP servers are documented for Business and Enterprise/Edu workspaces. If your personal account does not show **Add custom MCP server**, Claude can still use the server.

Your Claude login stays on Claude. Your ChatGPT login stays on ChatGPT. This server only checks its own owner passphrase and then issues tokens to the connected app.

## Notes

Saved notes go to `var/notes.json`. OAuth client registrations go to `var/oauth.json`. Both files are local and are not committed.

The port lists are the working reference for this project. Confirm the ports on the controller release you actually deploy.

## Safety

Read [SECURITY.md](SECURITY.md) before you publish a tunnel URL or add this repository to a portfolio. The public GitHub tree is safe to share. The passphrase, `.env`, and live client files are not.
