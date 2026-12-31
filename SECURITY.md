# Security

This project is safe to show in a portfolio when the public repository stays free of secrets and the HTTP server stays authenticated.

## What never belongs in GitHub

- Claude or ChatGPT passwords, cookies, or session tokens
- The owner passphrase or `SITE_HANDOVER_OWNER_PASSWORD_HASH`
- `.env`, `var/oauth.json`, `var/notes.json`
- Real client passwords, Wi-Fi keys, public IPs, or production configs

`.gitignore` already excludes those local files.

## How Claude and ChatGPT sign in

Sign in to Claude and ChatGPT in those products, with your own accounts. This server never asks for those passwords and never stores them.

Claude Desktop can launch the local stdio server. That process stays on your machine and uses the Claude app you already opened.

Claude custom connectors and ChatGPT custom MCP servers call the HTTPS `/mcp` URL. Those requests must complete OAuth against this server:

1. Claude or ChatGPT discovers the authorization server.
2. The browser opens this project's login page.
3. You enter the local owner passphrase created by `site-handover init-secrets`.
4. The app receives a short-lived access token and a refresh token.

The login page is not a Claude or ChatGPT login. If a page asks for your Claude or ChatGPT password, close it.

## HTTP rules

- HTTP refuses to start until `init-secrets` has written `.env`.
- `/mcp` returns `401` without a valid bearer token.
- The server binds to `127.0.0.1` unless you change that on purpose. Publish it with an HTTPS tunnel, not by opening the port to the internet.
- Redirect URIs are limited to Claude, ChatGPT, and local ChatGPT/Codex or Claude Code callbacks.
- Failed passphrase attempts are rate-limited.

## Public site records

The records in this repository are sanitized working data for the project: topology, VLANs, checklists, and open issues. They contain no passwords or Wi-Fi keys. Keep live client records in a local file and point `SITE_HANDOVER_DATA` at that file.
