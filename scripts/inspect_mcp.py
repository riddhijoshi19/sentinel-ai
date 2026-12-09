from pydantic import AnyUrl
import asyncio

from mcp import ClientSession
from mcp.client.streamable_http import (
    streamable_http_client,
)

async def main() -> None:
    async with streamable_http_client(
        "http://127.0.0.1:8002/mcp"
    ) as (read, write, _):

        async with ClientSession(
            read,
            write,
        ) as session:

            initialization = await session.initialize()

            print("\nSERVER INFORMATION")
            print(initialization.model_dump_json(indent=2))

            tools = await session.list_tools()

            print("\nAVAILABLE TOOLS")

            for tool in tools.tools:
                print(tool.model_dump_json(indent=2))

            result = await session.call_tool(
                "get_payment_error_rate",
                arguments={},
            )

            print("\nTOOL RESULT")
            print(result.model_dump_json(indent=2))

            resources = await session.list_resources()

            print("\nAVAILABLE RESOURCES")
            print(resources.model_dump_json(indent=2))

            prompts = await session.list_prompts()

            print("\nAVAILABLE PROMPTS")
            print(prompts.model_dump_json(indent=2))

            metadata = await session.read_resource(
                AnyUrl("sentinel://services/payment-service")
            )

            print("\nSERVICE METADATA")
            print(metadata.model_dump_json(indent=2))

            prompt = await session.get_prompt(
                "investigate_payment_incident",
                arguments={
                    "description": (
                        "Payment requests are failing."
                    )
                },
            )

            print("\nINVESTIGATION PROMPT")
            print(prompt.model_dump_json(indent=2))


if __name__ == "__main__":
    asyncio.run(main())