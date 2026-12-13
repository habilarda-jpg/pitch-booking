import os
from collections.abc import Mapping

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from payment_service.application.payment_processor import PaymentProcessor
from payment_service.application.ports import PaymentStore
from payment_service.controllers import health_controller, payment_controller
from payment_service.domain.bank import FakeBank
from payment_service.domain.errors import (
    CardDeclinedError,
    IdempotencyConflictError,
    PaymentError,
    PaymentNotFoundError,
)
from payment_service.infrastructure.fault_injection import (
    FaultInjector,
    FaultSettings,
    InjectedFaultError,
)
from payment_service.infrastructure.in_memory_store import InMemoryPaymentStore
from payment_service.infrastructure.postgres_store import PostgresPaymentStore

STATUS_BY_ERROR: dict[type[PaymentError], int] = {
    CardDeclinedError: status.HTTP_402_PAYMENT_REQUIRED,
    IdempotencyConflictError: status.HTTP_409_CONFLICT,
    PaymentNotFoundError: status.HTTP_404_NOT_FOUND,
}


class ConfigurationError(RuntimeError):
    pass


def store_from_env(environ: Mapping[str, str] = os.environ) -> PaymentStore:
    url = environ.get("PAYMENT_DATABASE_URL", "").strip()
    if url:
        return PostgresPaymentStore(url)
    if environ.get("APP_ENV", "").strip().lower() == "production":
        raise ConfigurationError(
            "APP_ENV=production requires PAYMENT_DATABASE_URL: the in-memory payment store "
            "is for local development only"
        )
    return InMemoryPaymentStore()


def create_app(store: PaymentStore | None = None, faults: FaultInjector | None = None) -> FastAPI:
    app = FastAPI(title="Payment Service", version="1.0.0")
    app.state.store = store or store_from_env()
    app.state.processor = PaymentProcessor(app.state.store, FakeBank())
    app.state.faults = faults or FaultInjector(FaultSettings.from_env())
    app.include_router(health_controller.router)
    app.include_router(payment_controller.router)

    @app.exception_handler(PaymentError)
    def handle_payment_error(request: Request, exc: PaymentError) -> JSONResponse:
        code = STATUS_BY_ERROR.get(type(exc), status.HTTP_400_BAD_REQUEST)
        return JSONResponse(status_code=code, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(InjectedFaultError)
    def handle_injected_fault(request: Request, exc: InjectedFaultError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": str(exc), "code": "UNAVAILABLE"},
        )

    return app


app = create_app()
