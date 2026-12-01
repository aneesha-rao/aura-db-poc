#!/usr/bin/env python3
"""
Neo4j Aura PoC
--------------
1. Connects to an Aura instance
2. Runs a set of metadata / config / schema queries
3. Runs a simple node-relationship-node MATCH and prints the result

Setup:
    pip install neo4j python-dotenv

Credentials (env vars or a .env file next to this script):
    NEO4J_URI=neo4j+s://xxxxxxxx.databases.neo4j.io
    NEO4J_USERNAME=neo4j
    NEO4J_PASSWORD=your-password
    NEO4J_DATABASE=neo4j        # optional, defaults to "neo4j"
"""

import os
import sys

from neo4j import GraphDatabase
from neo4j.exceptions import Neo4jError

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv is optional

URI = os.getenv("NEO4J_URI")
USER = os.getenv("NEO4J_USERNAME", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD")
DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")

# (title, cypher) -- each runs independently; Aura restricts some admin
# commands, so failures are reported but do not stop the script.
METADATA_QUERIES = [
    ("Server components (name / version / edition)",
     "CALL dbms.components() YIELD name, versions, edition "
     "RETURN name, versions, edition"),

    ("Databases",
     "SHOW DATABASES YIELD name, type, currentStatus, default "
     "RETURN name, type, currentStatus, default"),

    ("Config / settings (SHOW SETTINGS) - may be restricted on Aura",
     "SHOW SETTINGS YIELD name, value, description "
     "RETURN name, value LIMIT 25"),

    ("Config (dbms.listConfig) - may be restricted on Aura",
     "CALL dbms.listConfig() YIELD name, value RETURN name, value LIMIT 25"),

    ("Available procedures",
     "SHOW PROCEDURES YIELD name, mode "
     "RETURN name, mode ORDER BY name LIMIT 25"),

    ("Available functions",
     "SHOW FUNCTIONS YIELD name, category "
     "RETURN name, category ORDER BY name LIMIT 25"),

    ("Labels",
     "CALL db.labels() YIELD label RETURN label"),

    ("Relationship types",
     "CALL db.relationshipTypes() YIELD relationshipType "
     "RETURN relationshipType"),

    ("Property keys",
     "CALL db.propertyKeys() YIELD propertyKey RETURN propertyKey"),

    ("Indexes",
     "SHOW INDEXES YIELD name, type, labelsOrTypes, properties, state "
     "RETURN name, type, labelsOrTypes, properties, state"),

    ("Constraints",
     "SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties "
     "RETURN name, type, labelsOrTypes, properties"),

    ("Node count by label",
     "MATCH (n) RETURN labels(n) AS labels, count(*) AS count "
     "ORDER BY count DESC"),

    ("Relationship count by type",
     "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS count "
     "ORDER BY count DESC"),
]

RELATIONSHIP_QUERY = (
    "Sample (a)-[r]->(b) pattern",
    "MATCH (a)-[r]->(b) "
    "RETURN labels(a) AS from_labels, properties(a) AS from_props, "
    "       type(r) AS rel_type, properties(r) AS rel_props, "
    "       labels(b) AS to_labels, properties(b) AS to_props "
    "LIMIT 10",
)


def run_query(driver, title, cypher):
    print(f"\n=== {title} ===")
    print(f"Cypher: {cypher}\n")
    try:
        records, summary, keys = driver.execute_query(
            cypher, database_=DATABASE
        )
    except Neo4jError as e:
        print(f"  [skipped] {e.code}: {e.message}")
        return
    except Exception as e:  # noqa: BLE001
        print(f"  [error] {type(e).__name__}: {e}")
        return

    if not records:
        print("  (no rows)")
        return

    print("  " + " | ".join(keys))
    print("  " + "-" * 60)
    for rec in records:
        print("  " + " | ".join(str(rec[k]) for k in keys))
    print(f"\n  {len(records)} row(s) in "
          f"{summary.result_available_after} ms")


def main():
    if not URI or not PASSWORD:
        sys.exit("Set NEO4J_URI and NEO4J_PASSWORD (env vars or .env file).")

    with GraphDatabase.driver(URI, auth=(USER, PASSWORD)) as driver:
        driver.verify_connectivity()
        print(f"Connected to {URI} (database: {DATABASE})")

        print("\n" + "#" * 70)
        print("# PART 1: Metadata / config / schema")
        print("#" * 70)
        for title, cypher in METADATA_QUERIES:
            run_query(driver, title, cypher)

        print("\n" + "#" * 70)
        print("# PART 2: Simple node-relationship match")
        print("#" * 70)
        run_query(driver, *RELATIONSHIP_QUERY)


if __name__ == "__main__":
    main()
