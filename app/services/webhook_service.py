import logging
import uuid
from datetime import datetime

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings

logger = logging.getLogger(__name__)


def _build_payload(payment_id: uuid.UUID, status: str, processed_at: datetime) -> dict:
    return {
        "payment_id": str(payment_id),
        "status": status,
        "processed_at": processed_at.isoformat(),
    }


@retry(
    stop=stop_after_attempt(settings.webhook_max_retries),
    wait=wait_exponential(
        multiplier=settings.webhook_retry_base_delay, min=1, max=30
    ),
    reraise=True,
)
async def send_webhook(url: str, payment_id: uuid.UUID, status: str, processed_at: datetime) -> None:
    payload = _build_payload(payment_id, status, processed_at)
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(url, json=payload)
        response.raise_for_status()
    logger.info("Webhook delivered: payment_id=%s status=%s", payment_id, status)


async def try_send_webhook(
    url: str | None, payment_id: uuid.UUID, status: str, processed_at: datetime
) -> None:
    if not url:
        return
    try:
        await send_webhook(url, payment_id, status, processed_at)
    except Exception:
        logger.exception("Webhook failed after retries: payment_id=%s url=%s", payment_id, url)
