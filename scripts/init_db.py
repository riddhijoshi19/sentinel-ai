"""Initialize LangGraph PostgreSQL checkpoint tables."""

import asyncio

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from sentinel_ai.core.config import get_settings


async def main() -> None:
    settings = get_settings()
    async with AsyncPostgresSaver.from_conn_string(settings.database_url) as saver:
        await saver.setup()
    print("LangGraph PostgreSQL checkpoint tables initialized.")


if __name__ == "__main__":
    asyncio.run(main())
