import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.services.outbox_service import run_outbox_publisher
from app.worker.consumer import broker


@asynccontextmanager
async def lifespan(app: FastAPI):
    await broker.connect()
    publisher_task = asyncio.create_task(run_outbox_publisher())
    yield
    publisher_task.cancel()
    await broker.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Payment Processing Service",
        description="Асинхронный микросервис обработки платежей",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    from app.api.v1 import router as api_v1_router
    app.include_router(api_v1_router, prefix="/api/v1")

    @app.get("/health", tags=["health"])
    async def health_check():
        return {"status": "ok"}

    return app


app = create_app()
