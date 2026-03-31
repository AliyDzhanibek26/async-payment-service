import asyncio
import logging
import random
import uuid
from datetime import datetime, timezone

from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange, RabbitQueue
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.payment import Payment, PaymentStatus
from app.services.webhook_service import try_send_webhook

logger = logging.getLogger(__name__)

broker = RabbitBroker(settings.rabbitmq_url)

_dlq_exchange = RabbitExchange(
    name=settings.payments_dlq_exchange,
    type=ExchangeType.DIRECT,
    durable=True,
)

_dlq_queue = RabbitQueue(
    name=settings.payments_dlq,
    durable=True,
    bind_arguments={"x-dead-letter-exchange": settings.payments_dlq_exchange},
)

_payments_exchange = RabbitExchange(
    name=settings.payments_exchange,
    type=ExchangeType.DIRECT,
    durable=True,
)

_payments_queue = RabbitQueue(
    name=settings.payments_queue,
    durable=True,
    arguments={
        # После 3 неудачных попыток RabbitMQ перекладывает сообщение в DLQ
        "x-dead-letter-exchange": settings.payments_dlq_exchange,
        "x-message-ttl": 60_000,
        "x-delivery-limit": settings.webhook_max_retries,
    },
)

_RETRY_DELAYS = [2.0, 4.0, 8.0]  # Экспоненциальная задержка перед повторной попыткой


@broker.subscriber(_payments_queue, _payments_exchange)
async def handle_payment(body: dict) -> None:
    pid = uuid.UUID(body["payment_id"])
    delivery_count = body.get("_delivery_count", 0)
    logger.info("Processing payment %s (attempt %d)", pid, delivery_count + 1)

    if delivery_count > 0 and delivery_count <= len(_RETRY_DELAYS):
        await asyncio.sleep(_RETRY_DELAYS[delivery_count - 1])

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


@broker.subscriber(_dlq_queue, _dlq_exchange)
async def handle_dead_letter(body: dict) -> None:
    pid = body.get("payment_id", "unknown")
    logger.error(
        "Payment permanently failed after %d attempts: payment_id=%s",
        settings.webhook_max_retries,
        pid,
    )

    async with AsyncSessionLocal() as db:
        try:
            payment = await db.scalar(
                select(Payment).where(Payment.id == uuid.UUID(pid))
            )
            if payment and payment.status == PaymentStatus.PENDING:
                payment.status = PaymentStatus.FAILED
                payment.processed_at = datetime.now(timezone.utc)
                await db.commit()
        except Exception:
            logger.exception("Failed to mark DLQ payment as failed: %s", pid)
