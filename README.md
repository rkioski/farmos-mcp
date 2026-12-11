# farmOS MCP Server

An [MCP](https://modelcontextprotocol.io) server that runs on your local computer and connects [Claude Desktop](https://claude.ai/download) to your [farmOS](https://farmos.org) instance over the network. Your farmOS can be hosted anywhere — this server runs on the same machine as Claude Desktop and talks to it via its API. Chat with Claude about your farm using live data. Tested with farmOS 3.x.

## Tools

| Tool | Description |
|---|---|
| `get_logs` | List and filter logs by type, status, date range, or asset (matches the asset whether it is linked as an asset or a location) |
| `get_log` | Fetch a single log by UUID, including its comments and attached files |
| `get_assets` | List and filter assets by type, status, or name |
| `get_asset` | Fetch a single asset by UUID, including its comments and attached files |
| `download_file` | Download a file attached to a log or asset (returns PDF text if `pypdf` is installed) |
| `get_quantities` | List quantities (measurements and inventory adjustments) |
| `get_terms` | List taxonomy terms (units, log categories, plant types, ...) |
| `get_plans` / `get_plan` | List plans or fetch one by UUID |
| `get_users` | List user accounts |
| `get_farm_info` | Farm name, farmOS version, units system and the connected user |
| `create_log` / `update_log` | *(write mode only)* Create or update a log |
| `create_asset` / `update_asset` | *(write mode only)* Create or update an asset |
| `create_term` / `update_term` | *(write mode only)* Create or update a taxonomy term |
| `create_plan` / `update_plan` | *(write mode only)* Create or update a plan |

When `update_log` is given `quantities`, it replaces all of the log's quantities and deletes the old ones, so pass every quantity the log should keep.

Failures are returned as MCP tool errors (`isError`), so the client can tell a failed call from an empty result.

## Prerequisites

On your **local machine** (where Claude Desktop is installed):
- Python 3.10+ — download from [python.org](https://www.python.org/downloads/) if not already installed

On your **farmOS server**:
- A running farmOS 3.x instance
- An OAuth2 client configured in farmOS

## farmOS OAuth2 client setup

1. In your farmOS instance go to **Admin → Config → Simple OAuth → Clients**
2. Add a new client
3. Choose **Confidential** (client credentials flow) or **Public** (password grant is fine for personal use)
4. Note the **Client ID** and **Client Secret**

## Installation

Run the following on your **local machine** in a terminal:

```bash
git clone https://github.com/rkioski/farmos-mcp
cd farmos-mcp
pip install -e .
```

To also get the text of PDF attachments from `download_file`, install the optional extra:

```bash
pip install -e '.[pdf]'
```

The server requires the MCP Python SDK 1.x (`mcp<2`). Version 2 of the SDK renamed `FastMCP` and changed the server API; this project has not been migrated yet.

Or with [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/rkioski/farmos-mcp
cd farmos-mcp
uv pip install -e .
```

## Configuration

Copy `.env.example` to `.env`:

- **macOS/Linux:** `cp .env.example .env`
- **Windows:** `copy .env.example .env`

Then open `.env` in a text editor and fill in your values.

### Password grant (recommended for personal use)

```env
FARMOS_URL=https://myfarm.example.com
FARMOS_CLIENT_ID=farm
FARMOS_CLIENT_SECRET=          # leave empty for Public clients
FARMOS_USERNAME=admin
FARMOS_PASSWORD=yourpassword
FARMOS_READ_ONLY=true
```

### Client credentials flow

Leave `FARMOS_USERNAME` and `FARMOS_PASSWORD` unset (or empty). The client must have the `farm_manager` or `farm_worker` scope enabled in farmOS.

```env
FARMOS_URL=https://myfarm.example.com
FARMOS_CLIENT_ID=myclient
FARMOS_CLIENT_SECRET=mysecret
FARMOS_READ_ONLY=true
```

## Claude Desktop setup

Edit `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) or `%APPDATA%\Claude\claude_desktop_config.json` (Windows):

```json
{
  "mcpServers": {
    "farmos": {
      "command": "python3",
      "args": ["/absolute/path/to/farmos-mcp/server.py"],
      "env": {
        "FARMOS_URL": "https://myfarm.example.com",
        "FARMOS_CLIENT_ID": "farm",
        "FARMOS_CLIENT_SECRET": "",
        "FARMOS_USERNAME": "admin",
        "FARMOS_PASSWORD": "yourpassword",
        "FARMOS_READ_ONLY": "true"
      }
    }
  }
}
```

Replace `/absolute/path/to/farmos-mcp/server.py` with the actual path to where you cloned the repository. On Windows use `python` instead of `python3`.

> **Tip:** If you use a `.env` file, you can omit the `env` block from the Claude config — the server loads `.env` automatically on startup.

If you installed with `uv`, replace `"command": "python3"` with `"command": "uv"` and `"args": ["run", "--project", "/absolute/path/to/farmos-mcp", "farmos-mcp"]`.

**After saving the config, restart Claude Desktop.**

## Enabling write mode

Set `FARMOS_READ_ONLY=false` in your `.env` file or in the `env` block of your Claude Desktop config to enable the `create_*` and `update_*` tools. Use with care — Claude will be able to write to your farmOS.

## Keeping credentials private

Put credentials only in `.env` or in the `env` block of your Claude Desktop config. `.env` is ignored by git. So is `.claude/`, because coding agents can save commands that include credentials in `.claude/settings.local.json`. Do not paste passwords or client secrets into commands an agent is allowed to re-run.

Files fetched with `download_file` are saved in `downloads/` (or `FARMOS_DOWNLOAD_DIR`), which is also ignored by git.

## AI agent instructions

Claude's ability to query your farmOS data depends on how it interprets your requests. Filtering logs by `asset_id` matches logs that reference the asset either as an asset or as a location, but a custom instruction file still helps Claude find the right records.

You can improve results significantly by giving Claude a custom instruction file. Create or have the ai agent generate a markdown file describing your farm's structure and preferred query patterns — such as which log types exist on your instance, your field names and UUIDs, and instructions to fetch all log types and filter manually rather than relying on API-level filters. 

Add the file to Claude Desktop via **Settings → Profile → Custom instructions** or by referencing it in a Project.

## Example prompts

- *"What did I do on the farm last week?"*
- *"Show me all pending observations for the south field"*
- *"List my active plant assets"*
- *"Did I apply any inputs to bed 3 this season?"*
- *"Create an observation log: saw aphids on tomatoes in the greenhouse"* *(write mode)*
