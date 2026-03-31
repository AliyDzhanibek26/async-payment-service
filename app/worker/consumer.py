import asyncio
import logging
import random
import uuid
from datetime import datetime, timezone

from faststream.rabbit import RabbitBroker, RabbitQueue
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.payment import Payment, PaymentStatus
from app.services.webhook_service import try_send_webhook

logger = logging.getLogger(__name__)

broker = RabbitBroker(settings.rabbitmq_url)

_payments_queue = RabbitQueue(
    name=settings.payments_queue,
    durable=True,
    arguments={
        # Сообщения без успешной обработки после 3 попыток уходят в DLQ
        "x-dead-letter-exchange": settings.payments_dlq_exchange,
        "x-message-ttl": 60_000,
    },
)


@broker.subscriber(_payments_queue)
async def handle_payment(body: dict) -> None:
    pid = uuid.UUID(body["payment_id"])
    logger.info("Processing payment: %s", pid)

    processing_time = random.uniform(
        settings.payment_processing_min_seconds,
        settings.payment_processing_max_seconds,
    )
    await asyncio.sleep(processing_time)

    success = random.random() < settings.payment_success_rate
    new_status = PaymentStatus.SUCCEEDED if success else PaymentStatus.FAILED
    processed_at = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as db:
        payment = await db.scalar(select(Payment).where(Payment.id == pid))
        if not payment:
            logger.warning("Payment not found: %s", pid)
            return

        payment.status = new_status
        payment.processed_at = processed_at
        await db.commit()

    await try_send_webhook(payment.webhook_url, pid, new_status, processed_at)
    logger.info("Payment processed: %s -> %s", pid, new_status)
