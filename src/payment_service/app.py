from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from payment_service.bootstrap import PaymentContainer, build_container
from payment_service.controllers import (
    card_controller,
    health_controller,
    payment_controller,
    wallet_controller,
)
from payment_service.domain.errors import (
    CardDeclinedError,
    CardNotFoundError,
    EntryNotFoundError,
    IdempotencyConflictError,
    InsufficientBalanceError,
    InvalidAmountError,
    InvalidCardError,
    NothingToRefundError,
    PaymentError,
)
from payment_service.infrastructure.fault_injection import InjectedFaultError

STATUS_BY_ERROR: dict[type[PaymentError], int] = {
    CardDeclinedError: status.HTTP_402_PAYMENT_REQUIRED,
    InsufficientBalanceError: status.HTTP_402_PAYMENT_REQUIRED,
    InvalidCardError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    InvalidAmountError: status.HTTP_422_UNPROCESSABLE_CONTENT,
    CardNotFoundError: status.HTTP_404_NOT_FOUND,
    EntryNotFoundError: status.HTTP_404_NOT_FOUND,
    IdempotencyConflictError: status.HTTP_409_CONFLICT,
    NothingToRefundError: status.HTTP_409_CONFLICT,
}

PRIVATE_ERROR_FIELDS = ("input", "ctx", "url")


def create_app(container: PaymentContainer | None = None) -> FastAPI:
    app = FastAPI(title="Payment Service", version="2.0.0")
    app.state.container = container or build_container()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(app.state.container.settings.allowed_origins),
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )
    app.include_router(health_controller.router)
    app.include_router(card_controller.router)
    app.include_router(wallet_controller.router)
    app.include_router(payment_controller.router)

    @app.exception_handler(PaymentError)
    def handle_payment_error(request: Request, exc: PaymentError) -> JSONResponse:
        code = STATUS_BY_ERROR.get(type(exc), status.HTTP_400_BAD_REQUEST)
        content: dict[str, object] = {"detail": str(exc), "code": exc.code}
        if isinstance(exc, InsufficientBalanceError):
            content |= {"balance_kurus": exc.balance_kurus, "required_kurus": exc.required_kurus}
        return JSONResponse(status_code=code, content=content)

    @app.exception_handler(InjectedFaultError)
    def handle_injected_fault(request: Request, exc: InjectedFaultError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": str(exc), "code": "UNAVAILABLE"},
        )

    @app.exception_handler(RequestValidationError)
    def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {k: v for k, v in error.items() if k not in PRIVATE_ERROR_FIELDS} for error in exc.errors()
        ]
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": errors})

    return app


app = create_app()
