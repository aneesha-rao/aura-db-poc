
import asyncio
import os

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv()

async def main():

    server_params = StdioServerParameters(
        command=os.environ.get("NEO4J_MCP_SERVER_COMMAND", "python"),
        args=["server.py"],
        env=os.environ.copy()
    )

    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as session:

            await session.initialize()

            # Discover all available tools
            response = await session.list_tools()

            print("\n===== AVAILABLE MCP TOOLS =====")

            for tool in response.tools:

                print(f"\nTool Name: {tool.name}")
                print(f"Description: {tool.description}")
                print("Input Schema:")
                print(tool.inputSchema)

if __name__ == "__main__":
    asyncio.run(main())
