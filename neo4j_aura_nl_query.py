#!/usr/bin/env python3
"""
Neo4j Aura AI PoC - ask in plain English, get a graph DB answer
----------------------------------------------------------------
Uses Neo4j's built-in GenAI functions (ai.text.completion / ai.text.embed,
which your explore.log shows are available on this Aura instance), so the
LLM calls run INSIDE the database - no extra Python LLM library needed.

Two LLM backends (LLM_BACKEND)
  console   TEMPORARY: reuses the Gemini endpoint the Aura console's own
            "natural language to query" feature calls. Needs no LLM key, only your
            logged-in console session token (expires in ~15 min). Cypher mode only.
  aura      ai.text.* functions inside Aura with your own provider key. Supports all modes.
  (default: console if no LLM_API_KEY is set, otherwise aura)

Three modes
  cypher    Text2Cypher: LLM writes a read-only Cypher query from your question
            using the live schema, it is validated, run, and self-repaired on error.
  semantic  Vector search over Document.embedding (index document_vector_idx),
            then graph traversal to Supplier / Batch  (a small GraphRAG).
  auto      (default) LLM routes the question to cypher or semantic.

Finally, the rows are summarised back into one plain-English answer.

Setup:
    pip install neo4j python-dotenv

Credentials (env vars or a .env file next to this script):
    NEO4J_URI=neo4j+s://xxxxxxxx.databases.neo4j.io
    NEO4J_USERNAME=neo4j
    NEO4J_PASSWORD=your-password
    NEO4J_DATABASE=neo4j

    LLM_API_KEY=sk-...                      # (or OPENAI_API_KEY)
    LLM_PROVIDER=openai                     # optional, default openai
    LLM_MODEL=gpt-4o-mini                   # optional
    EMBED_MODEL=text-embedding-3-small      # MUST match the model used to build
                                            # the existing Document.embedding values
    EMBED_DIMENSIONS=                       # optional; auto-read from the vector index
    # --- console backend (no LLM key needed) ---
    LLM_BACKEND=console
    CONSOLE_PROJECT_ID=...                  # the "project-id" header from your DevTools curl
    CONSOLE_TOKEN=...                       # Bearer token from DevTools (or put it in a
                                            # file named .console_token - re-read every call)
    CONSOLE_MODEL=gemini-3.5-flash          # optional
    CONSOLE_COOKIE=                         # optional, only if requests get rejected
    # TLS behind a corporate proxy / SSL inspection (pick ONE):
    #   pip install truststore               -> auto-uses the Windows/macOS cert store
    CONSOLE_CA_BUNDLE=C:\\path\\to\\corp-root-ca.pem   # or point at your proxy's root CA
    CONSOLE_INSECURE=1                      # last resort: disables cert verification

    AI_EXTRA_CONFIG={}                      # optional JSON merged into provider config
                                            # (e.g. Azure / Vertex settings)

Usage:
    python neo4j_aura_nl_query.py                          # interactive loop
    python neo4j_aura_nl_query.py "which supplier has the highest risk score?"
    python neo4j_aura_nl_query.py -m semantic "problems with moisture in storage"
    python neo4j_aura_nl_query.py --show-schema
"""

import argparse
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request

from neo4j import GraphDatabase, RoutingControl
from neo4j.exceptions import Neo4jError

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
URI = os.getenv("NEO4J_URI")
USER = os.getenv("NEO4J_USERNAME", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD")
DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")

PROVIDER = os.getenv("LLM_PROVIDER", "openai")
API_KEY = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
EMBED_MODEL = os.getenv("EMBED_MODEL", "text-embedding-3-small")
EMBED_DIMENSIONS = os.getenv("EMBED_DIMENSIONS")
EXTRA_CONFIG = json.loads(os.getenv("AI_EXTRA_CONFIG", "{}") or "{}")

CONSOLE_PROJECT_ID = os.getenv("CONSOLE_PROJECT_ID")
CONSOLE_MODEL = os.getenv("CONSOLE_MODEL", "gemini-3.5-flash")
CONSOLE_COOKIE = os.getenv("CONSOLE_COOKIE")
BACKEND = os.getenv("LLM_BACKEND") or ("aura" if API_KEY else "console")

HIDDEN_LABELS = {"_KeepAlive"}          # internal / noise labels
HIDDEN_PROPS = {"embedding", "lastPing"}  # never show the LLM huge/irrelevant props
MAX_REPAIRS = 2
MAX_ROWS_FOR_SUMMARY = 30

# Blocks anything that is not a plain read query.
FORBIDDEN = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|FOREACH|LOAD\s+CSV|"
    r"GRANT|DENY|REVOKE|ALTER|START|STOP|TERMINATE)\b"
    r"|apoc\.(create|merge|periodic|cypher|trigger|refactor|do|load|export|import)"
    r"|\bdbms\.|\bai\.",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def read(driver, cypher, **params):
    """Run a READ query, return list of dict rows."""
    records, _, _ = driver.execute_query(
        cypher, parameters_=params, database_=DATABASE,
        routing_=RoutingControl.READ,
    )
    return [r.data() for r in records]


def llm_config(model):
    cfg = {"token": API_KEY, "model": model}
    cfg.update(EXTRA_CONFIG)
    return cfg


def complete(driver, prompt):
    """LLM completion executed inside Aura via ai.text.completion()."""
    rows = read(
        driver,
        "RETURN ai.text.completion($prompt, $provider, $config) AS out",
        prompt=prompt, provider=PROVIDER, config=llm_config(LLM_MODEL),
    )
    return str(rows[0]["out"]).strip()


def console_ssl_context():
    """TLS context that copes with corporate SSL-inspection proxies."""
    bundle = os.getenv("CONSOLE_CA_BUNDLE") or os.getenv("SSL_CERT_FILE")
    if bundle:
        return ssl.create_default_context(cafile=bundle)
    try:
        import truststore  # uses the OS certificate store (has your corp root CA)
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        pass
    if os.getenv("CONSOLE_INSECURE", "").lower() in {"1", "true", "yes"}:
        print("  [warning] TLS verification disabled (CONSOLE_INSECURE) - "
              "your bearer token is sent without verifying the server.")
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    return ssl.create_default_context()


def console_token():
    """Re-read each call so a refreshed token can be dropped in without a restart."""
    path = os.getenv("CONSOLE_TOKEN_FILE", ".console_token")
    tok = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            tok = f.read().strip()
    tok = (tok or os.getenv("CONSOLE_TOKEN", "")).strip()
    if tok.lower().startswith("bearer "):
        tok = tok[7:].strip()
    return tok


def console_generate(system, user, field="query"):
    """Call the Aura console's Gemini endpoint; returns the string in `field`."""
    token = console_token()
    if not token or not CONSOLE_PROJECT_ID:
        raise RuntimeError("Console backend needs CONSOLE_PROJECT_ID and a token "
                           "(CONSOLE_TOKEN env var or a .console_token file).")
    url = ("https://console.neo4j.io/api/vertexai/v1beta/locations/global/models/"
           f"{CONSOLE_MODEL}:generateContent")
    body = {
        "systemInstruction": {"role": "system", "parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": {
                "type": "object",
                "properties": {field: {"type": "string"}},
                "required": [field],
            },
        },
    }
    headers = {
        "accept": "application/json",
        "authorization": f"Bearer {token}",
        "content-type": "application/json; charset=utf-8",
        "origin": "https://console.neo4j.io",
        "referer": f"https://console.neo4j.io/projects/{CONSOLE_PROJECT_ID}/studio/query",
        "project-id": CONSOLE_PROJECT_ID,
        "x-referring-client": "cypher-generation-package",
        "user-agent": "Mozilla/5.0 (neo4j-aura-poc)",
    }
    if CONSOLE_COOKIE:
        headers["cookie"] = CONSOLE_COOKIE
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60,
                                    context=console_ssl_context()) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise RuntimeError(
                f"Console token rejected (HTTP {e.code}) - it expires after ~15 min. "
                "Open the Aura Query tool, copy a fresh Bearer token from DevTools "
                "(Network tab), save it to .console_token and ask again.") from None
        raise RuntimeError(f"Console API HTTP {e.code}: "
                           f"{e.read()[:300].decode('utf-8', 'replace')}") from None
    except urllib.error.URLError as e:
        hint = ""
        if "CERTIFICATE_VERIFY_FAILED" in str(e.reason):
            hint = (" | Likely a corporate SSL-inspection proxy. Fix: `pip install "
                    "truststore`, or set CONSOLE_CA_BUNDLE to your proxy's root CA .pem.")
        raise RuntimeError(f"Console API unreachable: {e.reason}{hint}") from None

    try:
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts)
        return str(json.loads(text)[field]).strip()
    except (KeyError, IndexError, ValueError) as e:
        raise RuntimeError(f"Unexpected console API response: {str(data)[:300]}") from e


def show_table(rows, max_rows=25):
    if not rows:
        print("  (no rows)")
        return
    keys = list(rows[0].keys())
    print("  " + " | ".join(keys))
    print("  " + "-" * 70)
    for r in rows[:max_rows]:
        print("  " + " | ".join(str(r[k]) for k in keys))
    if len(rows) > max_rows:
        print(f"  ... {len(rows) - max_rows} more row(s)")
    print(f"\n  {len(rows)} row(s)")


# --------------------------------------------------------------------------
# Schema introspection (so the LLM knows YOUR graph, nothing hard-coded)
# --------------------------------------------------------------------------
def build_schema_text(driver):
    labels = [r["label"] for r in read(driver, "CALL db.labels() YIELD label RETURN label")
              if r["label"] not in HIDDEN_LABELS]

    lines = ["Node labels and properties:"]
    for lab in labels:
        props = [r["k"] for r in read(
            driver,
            f"MATCH (n:`{lab}`) WITH n LIMIT 100 UNWIND keys(n) AS k "
            "RETURN DISTINCT k AS k")
            if r["k"] not in HIDDEN_PROPS]
        parts = []
        for p in props:
            vals = read(driver,
                        f"MATCH (n:`{lab}`) WHERE n.`{p}` IS NOT NULL "
                        f"RETURN DISTINCT n.`{p}` AS v LIMIT 9")
            # Low-cardinality string props -> show the allowed values (helps filters)
            if 0 < len(vals) <= 8 and all(isinstance(x["v"], str) for x in vals):
                allowed = ", ".join(repr(x["v"]) for x in vals)
                parts.append(f"{p} (one of: {allowed})")
            else:
                parts.append(p)
        lines.append(f"  (:{lab}) {{ {', '.join(parts)} }}")

    lines.append("\nRelationships:")
    rels = read(driver,
                "MATCH (a)-[r]->(b) "
                "RETURN DISTINCT labels(a)[0] AS a, type(r) AS t, labels(b)[0] AS b")
    for r in rels:
        if r["a"] in HIDDEN_LABELS or r["b"] in HIDDEN_LABELS:
            continue
        lines.append(f"  (:{r['a']})-[:{r['t']}]->(:{r['b']})")
    return "\n".join(lines)


def find_vector_index(driver):
    rows = read(driver,
                "SHOW INDEXES YIELD name, type, labelsOrTypes, properties, options "
                "WHERE type = 'VECTOR' "
                "RETURN name, labelsOrTypes, properties, options")
    if not rows:
        return None
    r = rows[0]
    dims = (r.get("options") or {}).get("indexConfig", {}).get("vector.dimensions")
    return {"name": r["name"], "label": r["labelsOrTypes"][0],
            "prop": r["properties"][0], "dims": dims}


# --------------------------------------------------------------------------
# Mode 1: Text2Cypher
# --------------------------------------------------------------------------
def clean_cypher(text):
    text = re.sub(r"^```(?:cypher)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
    return text.strip().rstrip(";").strip()


def validate_cypher(cypher):
    if FORBIDDEN.search(cypher):
        raise ValueError("Generated query is not read-only / uses a blocked feature.")
    if not re.match(r"^(MATCH|OPTIONAL|WITH|UNWIND|RETURN|CALL)\b", cypher, re.I):
        raise ValueError("Generated text does not look like a Cypher query.")


CYPHER_RULES = """You are a Neo4j Cypher query generator. Convert the user request into ONE
read-only Cypher 5 query for the provided schema.

Rules:
- Use ONLY the labels, relationship types and properties in the schema.
- Output the raw Cypher only: no explanation, no comments, no markdown, no semicolon.
- Read-only: never use CREATE/MERGE/DELETE/SET/REMOVE/CALL.
- Use single quotes for string literals.
- Return readable columns with aliases (e.g. s.name AS supplier), not whole nodes.
- Use DISTINCT where a pattern can repeat rows. Add LIMIT 25 unless the request is an aggregate.
- Match free-text filters case-insensitively with toLower(...) CONTAINS ... unless the value is a listed enum."""


def text2cypher(driver, question, schema):
    user_msg = f"Database schema:\n{schema}\n\nUser request: {question}"

    def generate(user_text):
        if BACKEND == "console":
            return console_generate(CYPHER_RULES, user_text, "query")
        return complete(driver, f"{CYPHER_RULES}\n\n{user_text}\nCypher:")

    last_err, cypher, current = None, "", user_msg
    for attempt in range(MAX_REPAIRS + 1):
        cypher = clean_cypher(generate(current))
        print(f"\n  Generated Cypher (attempt {attempt + 1}):\n    "
              + cypher.replace("\n", "\n    "))
        try:
            validate_cypher(cypher)
            rows = read(driver, cypher)
            return cypher, rows
        except (ValueError, Neo4jError) as e:
            last_err = getattr(e, "message", None) or str(e)
            print(f"  [repairing] {last_err.splitlines()[0]}")
            current = (f"{user_msg}\n\nYour previous attempt:\n{cypher}\n"
                       f"failed with:\n{last_err}\nReturn a corrected Cypher query only.")
    raise RuntimeError(f"Could not produce a working query. Last error: {last_err}")


# --------------------------------------------------------------------------
# Mode 2: Semantic search + graph traversal (GraphRAG)
# --------------------------------------------------------------------------
def semantic_search(driver, question, vindex, k=5):
    if not vindex:
        raise RuntimeError("No VECTOR index found in this database.")
    embed_cfg = {"token": API_KEY, "model": EMBED_MODEL}
    dims = EMBED_DIMENSIONS or vindex["dims"]
    if dims and EMBED_MODEL.startswith("text-embedding-3"):
        embed_cfg["dimensions"] = int(dims)
    embed_cfg.update(EXTRA_CONFIG)

    cypher = f"""
    WITH ai.text.embed($q, $provider, $cfg) AS qv
    CALL db.index.vector.queryNodes($idx, $k, qv) YIELD node, score
    OPTIONAL MATCH (s:Supplier)-[:HAS_DOCUMENT]->(node)
    OPTIONAL MATCH (s)-[:SUPPLIED_FOR]->(b:Batch)
    RETURN node.docId AS docId, node.category AS category, node.text AS text,
           collect(DISTINCT s.name) AS suppliers,
           collect(DISTINCT b.batchId) AS batches,
           round(score, 3) AS score
    ORDER BY score DESC
    """
    rows = read(driver, cypher, q=question, provider=PROVIDER, cfg=embed_cfg,
                idx=vindex["name"], k=k)
    shown = ("ai.text.embed(question) -> db.index.vector.queryNodes('"
             f"{vindex['name']}', {k}) -> (Supplier)-[:HAS_DOCUMENT]->(Document), "
             "(Supplier)-[:SUPPLIED_FOR]->(Batch)")
    return shown, rows


# --------------------------------------------------------------------------
# Router + final answer
# --------------------------------------------------------------------------
def route(driver, question):
    if BACKEND == "console":
        return "cypher"  # console endpoint only generates Cypher (no embeddings)
    prompt = f"""Classify the question for a supplier-quality graph database.
Answer with exactly one word:
CYPHER   - exact lookups, filters, counts, rankings, relationships between named things
SEMANTIC - fuzzy/topic questions about what documents SAY (issues, incidents, causes, similar problems)

Question: {question}
Answer:"""
    out = complete(driver, prompt).upper()
    return "semantic" if "SEMANTIC" in out else "cypher"


def summarise(driver, question, rows):
    if not rows:
        return "No matching data was found in the graph."
    data = json.dumps(rows[:MAX_ROWS_FOR_SUMMARY], default=str)[:6000]
    instructions = ("Answer the question in 1-3 plain sentences using ONLY this graph "
                    "query result. If the result does not answer it, say so.")
    body = f"Question: {question}\nResult (JSON): {data}"
    if BACKEND == "console":
        return console_generate(instructions, body, "answer")
    return complete(driver, f"{instructions}\n\n{body}\nAnswer:")


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------
def ask(driver, question, mode, schema, vindex, explain=True):
    print("\n" + "=" * 72)
    print(f"Q: {question}")
    print("=" * 72)
    chosen = route(driver, question) if mode == "auto" else mode
    print(f"  Mode: {chosen}" + ("  (auto-routed)" if mode == "auto" else ""))

    try:
        if chosen == "cypher":
            _, rows = text2cypher(driver, question, schema)
        else:
            if BACKEND == "console":
                print("\n  [skipped] semantic mode needs embeddings (LLM_BACKEND=aura "
                      "with an API key); the console endpoint only generates Cypher.")
                return
            how, rows = semantic_search(driver, question, vindex)
            print(f"\n  Pipeline: {how}")
    except Neo4jError as e:
        print(f"\n  [neo4j error] {e.code}: {e.message}")
        if "ai." in e.message or "Unknown function" in e.message:
            print("  Hint: check LLM_API_KEY / LLM_PROVIDER / model names, and that "
                  "GenAI functions are enabled on this Aura instance.")
        return
    except Exception as e:  # noqa: BLE001
        print(f"\n  [error] {type(e).__name__}: {e}")
        return

    print("\n  Result:")
    show_table(rows)

    if explain:
        try:
            print("\n  Answer: " + summarise(driver, question, rows))
        except (Neo4jError, RuntimeError) as e:
            print(f"\n  [summary skipped] {getattr(e, 'message', None) or e}")


def main():
    ap = argparse.ArgumentParser(description="Natural-language questions over Neo4j Aura")
    ap.add_argument("question", nargs="?", help="omit for interactive mode")
    ap.add_argument("-m", "--mode", choices=["auto", "cypher", "semantic"], default="auto")
    ap.add_argument("--no-answer", action="store_true", help="skip the plain-English summary")
    ap.add_argument("--show-schema", action="store_true", help="print the schema given to the LLM")
    args = ap.parse_args()

    if not URI or not PASSWORD:
        sys.exit("Set NEO4J_URI and NEO4J_PASSWORD (env vars or .env file).")
    if BACKEND == "aura" and not API_KEY and not args.show_schema:
        sys.exit("Set LLM_API_KEY (or OPENAI_API_KEY), or use LLM_BACKEND=console.")
    if BACKEND == "console" and not args.show_schema and (not console_token() or not CONSOLE_PROJECT_ID):
        sys.exit("Console backend: set CONSOLE_PROJECT_ID and CONSOLE_TOKEN "
                 "(or create a .console_token file).")

    with GraphDatabase.driver(URI, auth=(USER, PASSWORD)) as driver:
        driver.verify_connectivity()
        print(f"Connected to {URI} (database: {DATABASE})")

        schema = build_schema_text(driver)
        vindex = find_vector_index(driver)
        if args.show_schema:
            print("\n" + schema)
            print(f"\nVector index: {vindex}")
            return

        if BACKEND == "console":
            print(f"LLM: Aura console endpoint ({CONSOLE_MODEL}) | Cypher mode only")
        else:
            print(f"LLM: {PROVIDER}/{LLM_MODEL} | embeddings: {EMBED_MODEL} | vector index: "
                  f"{vindex['name'] if vindex else 'none'}")

        if args.question:
            ask(driver, args.question, args.mode, schema, vindex, not args.no_answer)
            return

        print("\nAsk a question (blank line or 'exit' to quit). Examples:")
        print("  - Which suppliers have a risk score above 60?")
        print("  - How many batches did each supplier supply?")
        print("  - Show documents about moisture problems and who supplied them")
        while True:
            try:
                q = input("\n? ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not q or q.lower() in {"exit", "quit"}:
                break
            ask(driver, q, args.mode, schema, vindex, not args.no_answer)


if __name__ == "__main__":
    main()
