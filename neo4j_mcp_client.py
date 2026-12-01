
import asyncio
import os

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():

    # Configure the Neo4j MCP server
    server_params = StdioServerParameters(
        command="python",
        args=["-m", "neo4j_mcp_server"],
        env={
            **os.environ,
            "NEO4J_MCP_URI": os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
            "NEO4J_MCP_USERNAME": os.environ.get("NEO4J_USERNAME", "neo4j"),
            "NEO4J_MCP_PASSWORD": os.environ.get("NEO4J_PASSWORD", "your_password"),
            "NEO4J_MCP_DATABASE": os.environ.get("NEO4J_DATABASE", "neo4j"),
            "NEO4J_MCP_READ_ONLY": os.environ.get("NEO4J_MCP_READ_ONLY", "true"),
            "NEO4J_MCP_TELEMETRY": os.environ.get("NEO4J_MCP_TELEMETRY", "false")
        }
    )

    # Start MCP server and establish connection
    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as session:

            # Initialize MCP connection
            await session.initialize()

            print("Connected to Neo4j MCP Server!")

            # Discover available tools
            tools = await session.list_tools()

            print("\nAvailable MCP Tools:")

            for tool in tools.tools:
                print(f"- {tool.name}: {tool.description}")

            # Execute a Cypher query using MCP
            result = await session.call_tool(
                "read-cypher",
                arguments={
                    "query": "MATCH (n) RETURN labels(n) AS labels, count(*) AS count"
                }
            )

            print("\nQuery Result:")
            print(result)


if __name__ == "__main__":
    asyncio.run(main())
