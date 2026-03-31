import uuid

from fastapi import APIRouter, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DBSession, RequireApiKey
from app.schemas.payment import PaymentCreate, PaymentCreateResponse, PaymentResponse
from app.services.payment_service import create_payment, get_payment

router = APIRouter()


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=PaymentCreateResponse,
    dependencies=[RequireApiKey],
)
async def create_payment_endpoint(
    body: PaymentCreate,
    db: AsyncSession = DBSession,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
) -> PaymentCreateResponse:
    payment, _ = await create_payment(db, body, idempotency_key)
    return PaymentCreateResponse(
        payment_id=payment.id,
        status=payment.status,
        created_at=payment.created_at,
    )


@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
    dependencies=[RequireApiKey],
)
async def get_payment_endpoint(
    payment_id: uuid.UUID,
    db: AsyncSession = DBSession,
) -> PaymentResponse:
    payment = await get_payment(db, payment_id)
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return PaymentResponse.model_validate(payment)
