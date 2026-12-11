# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

MCP (Model Context Protocol) server that bridges Claude Desktop with a self-hosted farmOS 3.x instance via its JSON:API. Exposes farmOS logs and assets as MCP tools and prompt templates.

## Commands

```bash
# Install dependencies (editable)
pip install -e .
# or
uv pip install -e .

# Run the MCP server
python server.py
# or via entry point
farmos-mcp

# Run with MCP Inspector (for development/debugging)
mcp dev server.py
```

No automated tests or linting are configured.

## Architecture

**Entry point:** `server.py` — initializes FastMCP and conditionally registers tools based on `FARMOS_READ_ONLY` env var. Write tools (`create_*`, `update_*`) are only registered when `FARMOS_READ_ONLY=false`. Every tool is registered through `_add()`, which wraps it so a `{"error": ...}` result is raised as a `ToolError` (the client sees `isError`).

**MCP SDK version:** pinned to `mcp<2`. SDK 2.x renamed `FastMCP` to `MCPServer` and rewrote the server API; migrating is a separate task.

**HTTP client:** `farmos_client.py` — singleton `FarmOSClient` wrapping httpx with OAuth2 (password grant or client credentials). Tokens are fetched lazily and refreshed automatically on 401 responses. Access via `get_client()`. Besides `get`/`post`/`patch`/`delete` it has `get_root()` (the `/api` document) and `download()` (file bytes).

**Tools:** `tools/*.py` — each tool function is a plain synchronous function registered in `server.py`. All return JSON strings, not Python objects.

**Comments and files:** `tools/attachments.py` — `add_extras()` adds `comments` (from `comment--*` resources, bundles discovered from `/api` root links, filtered by `entity_id.id`) and `files` (from the `file` and `image` relationships) to `get_log` and `get_asset` results. `download_file` saves a file to `downloads/` (or `FARMOS_DOWNLOAD_DIR`) and returns PDF text when `pypdf` is installed.

**Type discovery:** `tools/discovery.py` reads the asset and log bundles from the `/api` root links (cached), so custom types such as `asset--bee_colony` are included and uninstalled types are not queried. `ASSET_TYPES` and `LOG_TYPES` are only fallbacks.

**Comments:** on this instance the API exposes no `comment--*` resources, so `get_log`/`get_asset` report `comment_count` from the entity's comment field plus a warning, but cannot return the comment text.

**Asset type lookup:** linking a log or asset to another asset needs its bundle (`asset--land` etc.). `tools.assets.lookup_asset_type()` resolves and caches it; every normalised asset also fills the cache.

**Data normalization pattern:** Every tool module has `_normalize_*()` helpers that flatten farmOS JSON:API responses (which include `attributes` and `relationships` nesting) into flat dicts. `_refs()` extracts relationship references, and `_resolve_names()` enriches them from the `included` sideload array.

## Configuration

Copy `.env.example` to `.env`. Required variables:

```
FARMOS_URL=https://your-farmos-instance
FARMOS_CLIENT_ID=farm
FARMOS_CLIENT_SECRET=your_secret

# Password grant (optional, simpler for personal use)
FARMOS_USERNAME=admin
FARMOS_PASSWORD=your_password

# Set to false to enable write tools
FARMOS_READ_ONLY=true
```

For Claude Desktop, add the server under `mcpServers` in `claude_desktop_config.json` using `python3 /path/to/server.py` or the `farmos-mcp` entry point, and pass env vars there instead of relying on `.env`.

## farmOS API Notes

- farmOS uses JSON:API; all endpoints follow `/api/{entity_type}/{bundle}` (e.g., `/api/log/activity`)
- Filtering uses JSON:API filter syntax passed as query params. To match either of two relationships use a filter group with `conjunction=OR` and `memberOf` (see `_build_asset_params` in `tools/logs.py`).
- Log timestamps are stored as Unix timestamps, and filter values are compared against the stored value, so date filters must send Unix integers, not ISO strings. Tool inputs take ISO 8601.
- `update_log` with `quantities` deletes the log's previous quantities after linking the new ones, so no unlinked quantities are left behind.
- The `/api` root document carries farm metadata in `meta.farm` (name, url, version, system_of_measurement) and the current user in `meta.links.me`.
- Asset types: `animal`, `compost`, `equipment`, `group`, `land`, `material`, `plant`, `product`, `sensor`, `structure`, `water`
- Log types: `activity`, `harvest`, `input`, `lab_test`, `maintenance`, `medical`, `observation`, `seeding`, `transplanting` (`purchase` and `sale` need the optional Ledger module)
- farmOS 4.x (not yet supported here) replaces the asset `status` field with an `archived` boolean, adds `archived` to plans, and moves the API and OAuth2 into optional modules.

## Security

The repository is public. Never commit credentials: they belong in `.env` or the Claude Desktop config. `.env`, `.claude/` and `downloads/` are git-ignored. Do not write secrets into shell commands that get saved to `.claude/settings.local.json`.
