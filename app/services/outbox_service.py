import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.outbox import OutboxEvent
from app.worker.consumer import broker

logger = logging.getLogger(__name__)

_POLL_INTERVAL = 1.0
_BATCH_SIZE = 100


async def publish_pending_events(db: AsyncSession) -> int:
    events = (
        await db.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.published.is_(False))
            .order_by(OutboxEvent.created_at)
            .limit(_BATCH_SIZE)
            .with_for_update(skip_locked=True)
        )
    ).all()

    if not events:
        return 0

    published = 0
    for event in events:
        try:
            await broker.publish(
                event.payload,
                queue=settings.payments_queue,
            )
            event.published = True
            event.published_at = datetime.now(timezone.utc)
            published += 1
        except Exception as exc:
            event.retry_count += 1
            event.error = str(exc)
            logger.exception("Failed to publish outbox event %s", event.id)

    await db.commit()
    return published


async def run_outbox_publisher() -> None:
    logger.info("Outbox publisher started")
    while True:
        try:
            async with AsyncSessionLocal() as db:
                count = await publish_pending_events(db)
                if count:
                    logger.info("Published %d outbox events", count)
        except Exception:
            logger.exception("Outbox publisher error")
        await asyncio.sleep(_POLL_INTERVAL)
