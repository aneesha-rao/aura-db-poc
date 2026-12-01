# AuraDB

AuraDB is a Python proof-of-concept for querying and exploring a Neo4j Aura database. It includes direct Neo4j scripts, natural-language-to-Cypher and GraphRAG-style workflows, and a custom Neo4j MCP server that can be used from MCP-compatible clients.

The project is Windows-oriented and is currently designed for a local Neo4j Aura instance, but most of the scripts can also be used with another Neo4j deployment when the connection settings are changed.

## Features

- Connect to Neo4j Aura with the official `neo4j` Python driver.
- Inspect server metadata, database schema, labels, relationship types, properties, indexes, constraints, and data counts.
- Ask natural-language questions about the graph.
- Generate and execute read-only Cypher queries with automatic repair after Neo4j errors.
- Optionally route questions to GraphRAG semantic search using Neo4j GenAI functions and a vector index.
- Reuse the Neo4j Aura console Gemini endpoint as a temporary, keyless Cypher backend.
- Expose graph schema and read-only Cypher operations through a custom FastMCP stdio server.
- Discover MCP tools and run them through a Python MCP client.

## Repository layout

| Path | Purpose |
| --- | --- |
| `server.py` | Custom FastMCP stdio server for Neo4j. Exposes `get_graph_schema` and `read_cypher`. |
| `neo4j_aura_poc.py` | Direct Aura connectivity and metadata/schema demonstration. Runs metadata, schema, and sample relationship queries. |
| `neo4j_aura_nl_query.py` | Natural-language query CLI with Cypher, semantic search, and auto modes; also supports interactive questions. |
| `neo4j_mcp_client.py` | MCP client example that starts an external `neo4j-mcp-server`, lists tools, and runs a read query. |
| `list_mcp_tools.py` | MCP client that connects to the local `server.py`, initializes the session, and lists available tools. |
| `requirements.txt` | Python dependencies: MCP, Neo4j, and python-dotenv. |
| `.mcp.json` | VS Code MCP configuration for starting `server.py` through the project virtual environment. |
| `.gitignore` | Excludes environment and virtual-environment files plus known local logs and key files. |
| `.env` | Local Neo4j configuration; should remain private and must not be committed. |
| `cypher_queries.txt` | Examples of Neo4j AI text completion, supplier queries, and GraphRAG/Cypher concepts. |
| `natural_language__to__query.txt` | Example Neo4j Console request/response for natural-language-to-Cypher. |
| `Neo4j-b1eb2199-Created-2026-11-29.txt` | Local Aura instance creation details and credentials; treat as sensitive. |
| `ai_keys.txt` | Local API credential examples or values; treat as sensitive and do not commit or share it. |

## Requirements

- Windows, macOS, or Linux
- Python 3.10 or newer is recommended
- A Neo4j Aura or Neo4j database
- Network access to the configured database
- An optional LLM provider or Neo4j console session for natural-language features
- Optional: VS Code or another MCP-compatible host

## Installation

Open PowerShell in the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks virtual-environment activation, use Command Prompt:

```bat
venv\Scripts\activate.bat
```

Or invoke the virtual environment's Python explicitly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Configuration

Create or update `.env` in the repository root:

```dotenv
NEO4J_URI=neo4j+s://xxxxxxxx.databases.neo4j.io
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=replace-with-your-password
NEO4J_DATABASE=neo4j
```

For a named Aura database, use the database name shown in the Aura console. If omitted by a script that uses a default, the scripts use `neo4j`.

Load behavior:

- `server.py` loads `.env` relative to the repository/server file.
- The standalone scripts call `python-dotenv` or read environment variables directly.
- MCP configuration values and LLM settings can also be supplied through the process environment.

### LLM backend options

For natural-language query routing and summary generation, set `LLM_BACKEND=aura` and provide:

```dotenv
LLM_BACKEND=aura
LLM_PROVIDER=openai
LLM_API_KEY=replace-with-a-provider-key
LLM_MODEL=gpt-4o-mini
EMBED_MODEL=text-embedding-3-small
# EMBEDDING dimensions are optional; they are read from the vector index when available.
EMBED_DIMENSIONS=
AI_EXTRA_CONFIG={}
```

`LLM_API_KEY` may also be supplied as `OPENAI_API_KEY`.

The provider and models must be supported by the target Neo4j instance and by its GenAI configuration.

### Neo4j console backend

The console backend is temporary and intended for local PoC use:

```dotenv
LLM_BACKEND=console
CONSOLE_PROJECT_ID=your-aura-project-id
CONSOLE_TOKEN=your-bearer-token
CONSOLE_MODEL=gemini-3.5-flash
# CONSOLE_COOKIE=optional-cookie-string
CONSOLE_TOKEN_FILE=.console_token
```

The console backend can generate Cypher, but it cannot generate embeddings or run semantic vector-search mode. Console bearer tokens expire quickly. The recommended workflow is to copy a fresh bearer token into `.console_token`; `neo4j_aura_nl_query.py` rereads that file for each request.

For corporate TLS interception, configure one of:

```dotenv
CONSOLE_CA_BUNDLE=C:\path\to\proxy-root-ca.pem
# SSL_CERT_FILE=C:\path\to\proxy-root-ca.pem
# CONSOLE_INSECURE=1
```

Installing `truststore` allows the script to use the operating-system certificate store. `CONSOLE_INSECURE=1` disables certificate verification and should only be used for short-lived local diagnostics.

### Security warning

Do not commit `.env`, API keys, bearer tokens, cookies, Aura passwords, or credential export files. Existing local files may contain real credentials. Revoke and rotate every exposed credential, remove credential values from Git history where applicable, and store replacement secrets only in ignored local files or a secret manager.

## Running the project

### Direct Aura PoC

```powershell
.\.venv\Scripts\python.exe neo4j_aura_poc.py
```

This verifies connectivity and prints:

- Neo4j server components
- Databases
- Settings and procedures available to the current account
- Labels and relationship types
- Property keys
- Indexes and constraints
- Node counts by label
- Relationship counts by type
- A sample node-to-node relationship pattern

Some metadata queries are restricted in Aura and are reported as skipped rather than terminating the script.

### Natural-language interactive mode

```powershell
.\.venv\Scripts\python.exe neo4j_aura_nl_query.py
```

Ask a question directly:

```powershell
.\.venv\Scripts\python.exe neo4j_aura_nl_query.py "Which supplier has the highest risk score?"
```

Choose a mode explicitly:

```powershell
.\.venv\Scripts\python.exe neo4j_aura_nl_query.py --mode cypher "How many batches did each supplier supply?"
.\.venv\Scripts\python.exe neo4j_aura_nl_query.py --mode semantic "Problems with moisture in storage"
.\.venv\Scripts\python.exe neo4j_aura_nl_query.py --mode auto "Show suppliers and their documents"
```

Useful flags:

```text
-m, --mode {auto,cypher,semantic}
--no-answer    Skip the final plain-English summary.
--show-schema  Print the discovered live schema and vector index, then exit.
```

Example interactive questions:

```text
Which suppliers have a risk score above 60?
How many batches did each supplier supply?
Show documents about moisture problems and who supplied them.
Which requirements are verified by test cases?
```

### Natural-language query behavior

1. The script verifies Neo4j connectivity.
2. It discovers labels, properties, relationships, and vector indexes.
3. In `auto` mode, an LLM routes exact/structural questions to Cypher and document/topic questions to semantic search.
4. Cypher mode sends the live schema and question to the configured LLM.
5. The result is cleaned, checked against a read-only allowlist, and executed.
6. Neo4j errors trigger up to two repair attempts.
7. Result rows are printed and summarized in plain English.

Cypher safety validation blocks mutation keywords and selected administration procedures. It is a development safeguard, not a replacement for database authorization or network isolation.

### Semantic GraphRAG mode

Semantic mode requires:

- `LLM_BACKEND=aura`
- A valid LLM API key
- Neo4j GenAI embedding support
- A Neo4j `VECTOR` index
- Existing embeddings in the indexed node property

The current implementation looks for the first vector index and then traverses:

```text
Document <-[:HAS_DOCUMENT]- Supplier -[:SUPPLIED_FOR]-> Batch
```

The embedding model and dimensions must be compatible with the values that were used to build the existing vector index.

### MCP server

Start the custom server directly:

```powershell
.\.venv\Scripts\python.exe server.py
```

It communicates over stdio and exposes these tools:

| Tool | Arguments | Behavior |
| --- | --- | --- |
| `get_graph_schema` | None | Runs `CALL db.labels()` and `CALL db.relationshipTypes()`; returns a JSON object containing both lists. |
| `read_cypher` | `query: string` | Opens a read-only Neo4j session and executes the Cypher query. Returns JSON records with Python values serialized safely. |

The server requires `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, and `NEO4J_DATABASE`.

### VS Code MCP configuration

The repository includes `.mcp.json` and is configured to start:

```text
.venv\Scripts\python.exe
server.py
```

Reload VS Code or the MCP configuration after changing `.mcp.json`. The server should then appear in MCP-compatible clients and expose `get_graph_schema` and `read_cypher`.

### MCP client examples

List tools from the custom local server:

```powershell
.\.venv\Scripts\python.exe list_mcp_tools.py
```

The external Neo4j MCP client example starts `neo4j-mcp-server` using `python -m neo4j_mcp_server`, lists its tools, and executes a node-count query:

```powershell
.\.venv\Scripts\python.exe neo4j_mcp_client.py
```

It maps the repository's `NEO4J_*` variables to the external server's `NEO4J_MCP_*` environment names.

## Development and validation

Compile all project Python files:

```powershell
.\.venv\Scripts\python.exe -m compileall -q server.py neo4j_aura_poc.py neo4j_aura_nl_query.py neo4j_mcp_client.py list_mcp_tools.py
```

Check the live connection and schema:

```powershell
.\.venv\Scripts\python.exe neo4j_aura_nl_query.py --show-schema
```

For MCP syntax:

```powershell
.\.venv\Scripts\python.exe list_mcp_tools.py
```

There is currently no automated test suite or packaging configuration. New behavior should include focused tests if test infrastructure is introduced.

## Troubleshooting

### Neo4j connection fails

- Confirm `NEO4J_URI` begins with `neo4j+s://` for Aura.
- Confirm the Aura instance is running and has completed provisioning.
- Verify username, password, and database values.
- Check firewall, VPN, and corporate proxy settings.
- Confirm the Neo4j Python driver can resolve the Aura hostname.

### `NEO4J_*` environment variable is missing

Create `.env` in the repository root or export the variables in PowerShell:

```powershell
$env:NEO4J_URI = "neo4j+s://xxxxxxxx.databases.neo4j.io"
$env:NEO4J_USERNAME = "neo4j"
$env:NEO4J_PASSWORD = "replace-with-your-password"
$env:NEO4J_DATABASE = "neo4j"
```

### MCP server does not appear

- Confirm the `.venv` Python executable exists.
- Confirm dependencies are installed with `python -m pip install -r requirements.txt`.
- Reload the MCP configuration or VS Code.
- Run `.\.venv\Scripts\python.exe server.py` directly to expose startup errors.

### MCP client reports a missing `neo4j-mcp-server` module

Install the package that provides the `neo4j_mcp_server` module into the active environment or update `neo4j_mcp_client.py` to use the desired server package and command.

### `ai.text.*` functions are unavailable

- Confirm the feature is enabled on the target Aura instance.
- Confirm the selected provider and model are valid.
- Confirm the account has permission to execute procedures/functions.
- Confirm API key/provider configuration is correct.

### Vector search has no index

Run `neo4j_aura_nl_query.py --show-schema` to inspect the discovered vector index. Semantic mode requires an existing Neo4j `VECTOR` index and embeddings with dimensions compatible with `EMBED_MODEL` or `EMBED_DIMENSIONS`.

### Console API returns `401` or `403`

Copy a fresh bearer token from the Neo4j Console network activity into `.console_token` and verify `CONSOLE_PROJECT_ID`. Do not log or share bearer tokens.

### Console API reports a TLS certificate error

Install `truststore`, set `CONSOLE_CA_BUNDLE` to the corporate proxy's root CA PEM, or set `CONSOLE_INSECURE=1` only as a temporary diagnostic.

## Architecture notes

The project has three layers:

1. **Neo4j driver layer:** Direct Python/Neo4j access in `neo4j_aura_poc.py`, `neo4j_aura_nl_query.py`, and `server.py`.
2. **AI/query layer:** Natural-language routing, schema introspection, read-only Cypher validation and repair, and optional vector GraphRAG in `neo4j_aura_nl_query.py`.
3. **MCP integration layer:** FastMCP stdio tools in `server.py`, VS Code configuration in `.mcp.json`, and Python MCP clients.

The custom server is intentionally read-oriented: schema discovery and `read_cypher` use Neo4j read access. The natural-language script separately validates generated Cypher with a denylist and executes it through Neo4j's read routing.
