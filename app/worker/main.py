import asyncio
import logging

from app.worker.consumer import broker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


async def main() -> None:
    async with broker:
        await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
