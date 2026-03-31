import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.outbox import OutboxEvent
from app.models.payment import Payment, PaymentStatus
from app.schemas.payment import PaymentCreate


async def create_payment(
    db: AsyncSession,
    data: PaymentCreate,
    idempotency_key: str,
) -> tuple[Payment, bool]:
    """
    Создаёт платёж и outbox-событие в одной транзакции.
    Возвращает (payment, created) — created=False если ключ уже существует.
    """
    existing = await db.scalar(
        select(Payment).where(Payment.idempotency_key == idempotency_key)
    )
    if existing:
        return existing, False

    payment = Payment(
        amount=data.amount,
        currency=data.currency.value,
        description=data.description,
        metadata_=data.metadata,
        webhook_url=str(data.webhook_url) if data.webhook_url else None,
        idempotency_key=idempotency_key,
        status=PaymentStatus.PENDING,
    )
    db.add(payment)

    try:
        await db.flush()
    except IntegrityError:
        # Гонка при параллельных запросах с одинаковым ключом
        await db.rollback()
        existing = await db.scalar(
            select(Payment).where(Payment.idempotency_key == idempotency_key)
        )
        return existing, False

    outbox_event = OutboxEvent(
        event_type="payment.created",
        payload={"payment_id": str(payment.id)},
    )
    db.add(outbox_event)

    return payment, True


async def get_payment(db: AsyncSession, payment_id: uuid.UUID) -> Payment | None:
    return await db.scalar(select(Payment).where(Payment.id == payment_id))
