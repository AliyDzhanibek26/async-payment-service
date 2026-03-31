import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, HttpUrl, field_validator

from app.models.payment import Currency, PaymentStatus


class PaymentCreate(BaseModel):
    amount: Decimal = Field(..., gt=0, decimal_places=2, description="Сумма платежа")
    currency: Currency
    description: str | None = Field(None, max_length=500)
    metadata: dict | None = None
    webhook_url: HttpUrl | None = None

    @field_validator("amount")
    @classmethod
    def amount_precision(cls, v: Decimal) -> Decimal:
        # Нормализуем до 2 знаков, чтобы не хранить 100.0000000001
        return v.quantize(Decimal("0.01"))


class PaymentResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    amount: Decimal
    currency: str
    description: str | None
    metadata: dict | None = Field(None, alias="metadata_")
    status: PaymentStatus
    idempotency_key: str
    webhook_url: str | None
    created_at: datetime
    processed_at: datetime | None


class PaymentCreateResponse(BaseModel):
    payment_id: uuid.UUID
    status: PaymentStatus
    created_at: datetime
