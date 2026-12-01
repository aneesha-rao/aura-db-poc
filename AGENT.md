# AGENT.md

## Purpose

This repository is a Neo4j Aura Python proof-of-concept. It contains direct database utilities, natural-language-to-Cypher and GraphRAG workflows, and a custom FastMCP server.

When working in this repository, preserve the proof-of-concept's simple direct structure unless the user explicitly requests a larger architectural change.

## Repository map

- `server.py`: FastMCP stdio server and Neo4j read-only tool implementations.
- `neo4j_aura_poc.py`: Aura connectivity and metadata/schema demonstration.
- `neo4j_aura_nl_query.py`: Natural-language query CLI, schema discovery, Cypher repair, routing, summarization, console backend, and semantic vector search.
- `neo4j_mcp_client.py`: MCP client for an external/package-based Neo4j MCP server.
- `list_mcp_tools.py`: MCP client for the custom `server.py`.
- `.mcp.json`: MCP stdio configuration for VS Code or compatible hosts.
- `requirements.txt`: Runtime Python dependencies.
- `.env`: Local Neo4j credentials. Never commit or expose it.
- `cypher_queries.txt`: Local Cypher and Neo4j AI examples.
- `natural_language__to__query.txt`: Local console and NL-to-Cypher experiment output.
- `Neo4j-b1eb2199-Created-2026-11-29.txt`: Local Aura details and credentials.
- `ai_keys.txt`: Local API credentials.

Do not treat files containing credential values as source examples. Redact or omit credential values in code, logs, documentation, diffs, responses, and test fixtures.

## Environment

- Primary environment: Windows PowerShell.
- Use a virtual environment at `.venv` when available.
- Use `.\.venv\Scripts\python.exe` for repository commands instead of relying on global Python.
- There are also local `venv/` and `.venv/` directories; prefer `.venv` because `.mcp.json` uses it.
- Required runtime packages are `mcp[cli]`, `neo4j`, and `python-dotenv`.
- Neo4j configuration is read from `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, and `NEO4J_DATABASE`.
- Natural-language LLM configuration is read from variables beginning with `LLM_`, `OPENAI_API_KEY`, `EMBED_`, `AI_EXTRA_CONFIG`, `CONSOLE_`, and `CONSOLE_INSECURE`.

## Working conventions

1. Inspect the relevant script and configuration before editing.
2. Make the smallest complete change that addresses the request.
3. Preserve existing CLI behavior and output formatting unless behavior is explicitly changing.
4. Keep direct Neo4j driver logic and MCP tool logic separate unless reuse clearly improves correctness.
5. Use `python-dotenv` for local `.env` loading, and allow process environment variables to override or replace local values when appropriate.
6. Never hard-code passwords, API keys, tokens, cookies, project IDs, or Aura instance credentials.
7. Do not print secrets or full token/cookie values in diagnostics.
8. Do not add generated virtual-environment, cache, log, `.env`, or credential files to version control.
9. Keep Windows paths and PowerShell commands accurate when updating documentation or MCP configuration.
10. Batch coherent edits and validate after the edit.

## Neo4j conventions

- Use the official `neo4j` Python driver.
- Use `GraphDatabase.driver(URI, auth=(USERNAME, PASSWORD))`.
- Prefer `execute_query` or read sessions for read-only scripts.
- Pass parameters through Neo4j parameters rather than string interpolation.
- Use `database_=DATABASE` or `session(database=DATABASE)` consistently.
- Use `RoutingControl.READ` or `READ_ACCESS` for read-oriented operations.
- Prefer `CALL db.labels()`, `CALL db.relationshipTypes()`, `SHOW INDEXES`, and live schema discovery over a hard-coded schema.
- Avoid mutation operations in MCP tools and generated natural-language query paths.
- Never bypass read-only validation solely to make an example query shorter.
- Continue to report Aura-restricted procedures as skipped or recoverable errors instead of aborting whole demonstrations.
- Serialize Neo4j records as JSON with `default=str` or an explicit conversion for unsupported values.

## Cypher safety requirements

`neo4j_aura_nl_query.py` contains a `FORBIDDEN` denylist and `validate_cypher()`. Keep those safeguards for user-facing generated Cypher.

If Cypher validation or repair changes are required:

- Preserve read-only intent.
- Reject CREATE, MERGE, DELETE, DETACH, SET, REMOVE, DROP, FOREACH, LOAD CSV, grants, revocation, administration, termination, and blocked APOC mutation/import/export calls.
- Preserve parameterization in runtime queries.
- Use clear validation errors.
- Preserve the two-repair-attempt behavior unless explicitly requested otherwise.
- Require a Cypher query beginning with a known read-oriented clause or `WITH`/`UNWIND`/`CALL` as existing validation expects.
- Do not weaken validation for a test or convenience script.

Database permissions should remain the final authorization boundary.

## MCP conventions

`server.py` uses `FastMCP("Custom Neo4j MCP Server")`.

- MCP tools must have clear docstrings and typed public parameters.
- Return JSON strings for stable MCP output.
- Keep tools read-only unless the project explicitly adds a mutation tool.
- Use the Neo4j read access mode in `read_cypher`.
- Keep `.mcp.json` paths repository-specific but use `.venv\Scripts\python.exe` consistently.
- MCP stdio must not print unrelated protocol-breaking content to stdout.
- MCP client examples should initialize the session before listing or calling tools.
- Tool names in MCP clients must match FastMCP registration exactly.

## Natural-language query conventions

`neo4j_aura_nl_query.py` has these modes:

- `cypher`: live-schema text-to-Cypher, execution, repair, and optional summary.
- `semantic`: vector index lookup and graph traversal from Document to Supplier and Batch.
- `auto`: route structural/exact questions to Cypher and topic/document questions to semantic search.

Preserve these boundaries:

- Live database schema, not a hard-coded schema, should be used for Cypher generation.
- Hide `_KeepAlive` and `embedding`/`lastPing` schema details.
- Add result limits to avoid excessive output.
- Summaries must use only the returned graph data.
- `console` backend supports Cypher and summaries only, not vector embeddings or semantic routing.
- `aura` backend can use both `ai.text.completion()` and `ai.text.embed()`.
- Vector dimensions must remain compatible with the existing vector index and embedding model.
- Refreshable console bearer tokens must be read from `.console_token` or environment variables.

## Error-handling conventions

- Surface actionable errors with a small, specific hint.
- Distinguish missing configuration, Neo4j errors, MCP startup errors, LLM/provider errors, TLS errors, and vector-index errors.
- Preserve the existing pattern of reporting restricted Aura metadata queries as skipped.
- Catch only the relevant exception group in each part of the program.
- Do not silently fall back to sample or success-shaped data.
- Do not disable TLS verification except as an explicit local diagnostic option.
- If a dependency or package is missing, identify the package and validation command rather than masking the failure.

## Configuration guidance

Minimum Neo4j `.env`:

```dotenv
NEO4J_URI=neo4j+s://xxxxxxxx.databases.neo4j.io
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=replace-with-your-password
NEO4J_DATABASE=neo4j
```

Aura LLM `.env`:

```dotenv
LLM_BACKEND=aura
LLM_API_KEY=replace-with-a-provider-key
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
EMBED_MODEL=text-embedding-3-small
EMBED_DIMENSIONS=
AI_EXTRA_CONFIG={}
```

Console `.env`:

```dotenv
LLM_BACKEND=console
CONSOLE_PROJECT_ID=replace-with-project-id
CONSOLE_TOKEN=replace-with-bearer-token
CONSOLE_MODEL=gemini-3.5-flash
CONSOLE_TOKEN_FILE=.console_token
```

Before committing, confirm `.env`, key files, logs, bearer tokens, virtual environments, caches, and generated credentials are ignored or absent.

## Testing and validation

There is no existing automated test suite, lint configuration, or packaging/build configuration. Use the smallest relevant runtime checks.

Install dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Compile scripts:

```powershell
.\.venv\Scripts\python.exe -m compileall -q server.py neo4j_aura_poc.py neo4j_aura_nl_query.py neo4j_mcp_client.py list_mcp_tools.py
```

Verify Neo4j connectivity and schema discovery:

```powershell
.\.venv\Scripts\python.exe neo4j_aura_nl_query.py --show-schema
```

Verify direct Aura access:

```powershell
.\.venv\Scripts\python.exe neo4j_aura_poc.py
```

Verify MCP discovery:

```powershell
.\.venv\Scripts\python.exe list_mcp_tools.py
```

For code changes, add focused tests if test infrastructure is later introduced. Tests should cover:

- Cypher validation and mutation rejection.
- Cypher self-repair behavior.
- Schema discovery hiding internal labels and properties.
- Vector-index discovery.
- MCP tool registration and read-only session access.
- Environment loading and missing-configuration behavior.
- Console response parsing and TLS error handling.

Do not use real credentials in tests. Mock Neo4j sessions, MCP transports, LLM calls, and HTTP responses.

## Security checklist

Before any final response or commit:

- [ ] No passwords, API keys, bearer tokens, cookies, or private URLs are printed.
- [ ] `.env` and credential export files remain ignored and uncommitted.
- [ ] Any credential already exposed in `ai_keys.txt`, `Neo4j-b1eb2199-Created-2026-11-29.txt`, or Git history is identified to the user for rotation.
- [ ] MCP tools remain read-only.
- [ ] Generated Cypher remains read-only.
- [ ] TLS verification is not disabled by default.
- [ ] Test fixtures contain placeholders only.
- [ ] Logs do not contain full request bodies or authorization headers.

## Change planning

For a new feature:

1. Identify the affected script or MCP surface.
2. Check configuration and environment dependencies.
3. Determine whether Neo4j, MCP, LLM, or documentation behavior changes.
4. Implement the smallest coherent change.
5. Run compile and the most targeted live check available.
6. Report what could not be verified without credentials or an accessible Neo4j instance.
