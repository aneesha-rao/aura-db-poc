
import os
import json

from pathlib import Path
from dotenv import load_dotenv

from neo4j import GraphDatabase
from neo4j import READ_ACCESS

from mcp.server.fastmcp import FastMCP


# Load .env from this project's directory
load_dotenv(Path(__file__).resolve().parent / ".env")

# Read configuration exclusively from environment
URI = os.environ["NEO4J_URI"]
USERNAME = os.environ["NEO4J_USERNAME"]
PASSWORD = os.environ["NEO4J_PASSWORD"]
DATABASE = os.environ["NEO4J_DATABASE"]


# Create Neo4j driver
driver = GraphDatabase.driver(
    URI,
    auth=(USERNAME, PASSWORD)
)


# Create MCP server
mcp = FastMCP("Custom Neo4j MCP Server")


@mcp.tool()
def get_graph_schema() -> str:
    """Get all node labels and relationship types in Neo4j."""

    with driver.session(database=DATABASE) as session:

        labels = session.run(
            "CALL db.labels()"
        ).value()

        relationships = session.run(
            "CALL db.relationshipTypes()"
        ).value()

        schema = {
            "node_labels": labels,
            "relationship_types": relationships
        }

        return json.dumps(schema, indent=2)


@mcp.tool()
def read_cypher(query: str) -> str:
    """Execute a read-only Cypher query against Neo4j."""

    with driver.session(
        database=DATABASE,
        default_access_mode=READ_ACCESS
    ) as session:

        records = session.execute_read(
            lambda tx: [
                record.data()
                for record in tx.run(query)
            ]
        )

        return json.dumps(
            records,
            indent=2,
            default=str
        )


if __name__ == "__main__":
    mcp.run()
