import asyncio
import os

import httpx


async def generate_traffic():
    async with httpx.AsyncClient(
        base_url=os.getenv("PAYMENT_SERVICE_URL", "http://127.0.0.1:8001"),
        timeout=5.0,
    ) as client:
        for request_number in range(300):
            try:
                response = await client.post("/payments")

                print(
                    request_number + 1,
                    response.status_code,
                )

            except httpx.HTTPError as error:
                print(type(error).__name__)

            await asyncio.sleep(0.2)


if __name__ == "__main__":
    asyncio.run(generate_traffic())
