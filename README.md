# Payment Processing Service

Асинхронный микросервис обработки платежей на FastAPI + RabbitMQ + PostgreSQL.

## Стек

- **FastAPI** + **Pydantic v2** — REST API
- **SQLAlchemy 2.0** (async) + **asyncpg** — работа с БД
- **PostgreSQL 16** — хранилище
- **RabbitMQ 3.13** + **FastStream** — брокер сообщений
- **Alembic** — миграции
- **httpx** + **tenacity** — отправка webhook с retry
- **Docker** + **docker-compose** — оркестрация

## Архитектура

```
POST /payments
    │
    ▼
[API] ──── транзакция ────► [payments] + [outbox_events]
                                              │
                                    [Outbox Publisher]
                                              │
                                              ▼
                                        [RabbitMQ]
                                      payments.new
                                              │
                                        [Consumer]
                                              │
                                    эмуляция 2-5 сек
                                    90% success / 10% fail
                                              │
                                   обновление статуса в БД
                                              │
                                        webhook POST
                                              │
                               ┌──────────────┴──────────────┐
                           success                        fail (retry x3)
                                                               │
                                                          [DLQ queue]
                                                    payments.dead → статус failed
```

## Запуск

### 1. Склонировать и настроить окружение

```bash
git clone <repo-url>
cd payment-service

cp .env.example .env
# Отредактируйте .env — минимум поменяйте API_KEY
```

### 2. Запустить через Docker Compose

```bash
docker compose up --build
```

Порядок запуска управляется `depends_on` + `healthcheck`:
1. `postgres` и `rabbitmq` стартуют первыми
2. `migrations` применяет миграции (`alembic upgrade head`)
3. `api` и `consumer` запускаются после успешных миграций

### 3. Проверить работоспособность

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

Swagger UI: http://localhost:8000/docs

RabbitMQ Management: http://localhost:15672 (guest / guest)

## API

### Аутентификация

Все запросы требуют заголовок `X-API-Key`.

### POST /api/v1/payments — Создание платежа

**Заголовки:**
```
X-API-Key: your-api-key
Idempotency-Key: <уникальный ключ запроса>
Content-Type: application/json
```

**Тело запроса:**
```json
{
  "amount": "1500.00",
  "currency": "RUB",
  "description": "Оплата заказа #42",
  "metadata": {"order_id": "42", "user_id": "123"},
  "webhook_url": "https://example.com/webhooks/payment"
}
```

**Ответ `202 Accepted`:**
```json
{
  "payment_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "pending",
  "created_at": "2025-01-01T12:00:00Z"
}
```

### GET /api/v1/payments/{payment_id} — Статус платежа

**Заголовки:**
```
X-API-Key: your-api-key
```

**Ответ `200 OK`:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "amount": "1500.00",
  "currency": "RUB",
  "description": "Оплата заказа #42",
  "metadata": {"order_id": "42"},
  "status": "succeeded",
  "idempotency_key": "order-42-attempt-1",
  "webhook_url": "https://example.com/webhooks/payment",
  "created_at": "2025-01-01T12:00:00Z",
  "processed_at": "2025-01-01T12:00:04Z"
}
```

## Пример curl

```bash
# Создать платёж
curl -X POST http://localhost:8000/api/v1/payments \
  -H "X-API-Key: change-me-in-production" \
  -H "Idempotency-Key: test-key-001" \
  -H "Content-Type: application/json" \
  -d '{
    "amount": "100.00",
    "currency": "USD",
    "description": "Test payment",
    "webhook_url": "https://webhook.site/your-id"
  }'

# Получить статус
curl http://localhost:8000/api/v1/payments/<payment_id> \
  -H "X-API-Key: change-me-in-production"
```

## Webhook

После обработки платежа сервис делает `POST` на `webhook_url`:

```json
{
  "payment_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "succeeded",
  "processed_at": "2025-01-01T12:00:04Z"
}
```

При ошибке доставки — 3 попытки с экспоненциальной задержкой (2 → 4 → 8 сек).

## Переменные окружения

| Переменная | Описание | По умолчанию |
|---|---|---|
| `API_KEY` | Статический ключ аутентификации | — |
| `DATABASE_URL` | Строка подключения к PostgreSQL | — |
| `RABBITMQ_URL` | URL подключения к RabbitMQ | — |
| `PAYMENT_SUCCESS_RATE` | Вероятность успешной обработки | `0.9` |
| `WEBHOOK_MAX_RETRIES` | Кол-во попыток отправки webhook | `3` |

## Миграции

```bash
# Применить
alembic upgrade head

# Откатить
alembic downgrade -1

# Сгенерировать новую
alembic revision --autogenerate -m "описание"
```
