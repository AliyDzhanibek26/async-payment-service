from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Сервер
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_debug: bool = False

    # Аутентификация — статический API-ключ согласно ТЗ
    api_key: str

    # База данных
    database_url: str

    # RabbitMQ
    rabbitmq_url: str

    # Имена очередей и exchange-ов
    payments_queue: str = "payments.new"
    payments_dlq: str = "payments.dead"
    payments_exchange: str = "payments"
    payments_dlq_exchange: str = "payments.dead"

    # Параметры обработки платежей
    payment_processing_min_seconds: float = 2.0
    payment_processing_max_seconds: float = 5.0
    payment_success_rate: float = 0.9  # 90% успех согласно ТЗ

    # Retry-параметры для webhook
    webhook_max_retries: int = 3
    webhook_retry_base_delay: float = 1.0  # базовая задержка в секундах (экспоненциальная)


# Синглтон — создаётся один раз при импорте модуля
settings = Settings()
