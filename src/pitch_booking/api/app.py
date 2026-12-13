from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from pitch_booking.api.controllers import (
    health_controller,
    me_controller,
    pitch_controller,
    reservation_controller,
)
from pitch_booking.bootstrap import Container, build_container
from pitch_booking.domain.errors import (
    DomainError,
    InsufficientBalanceError,
    InvalidStateTransitionError,
    NotFoundError,
    PaymentDeclinedError,
    PaymentUnavailableError,
    PermissionDeniedError,
    SlotUnavailableError,
)

STATUS_BY_ERROR: dict[type[DomainError], int] = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    SlotUnavailableError: status.HTTP_409_CONFLICT,
    InvalidStateTransitionError: status.HTTP_409_CONFLICT,
    PaymentDeclinedError: status.HTTP_402_PAYMENT_REQUIRED,
    InsufficientBalanceError: status.HTTP_402_PAYMENT_REQUIRED,
    PaymentUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
    PermissionDeniedError: status.HTTP_403_FORBIDDEN,
}


def create_app(container: Container | None = None) -> FastAPI:
    app = FastAPI(title="Pitch Booking API", version="0.1.0")
    app.state.container = container or build_container(seed=True)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(app.state.container.settings.allowed_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health_controller.router)
    app.include_router(pitch_controller.router)
    app.include_router(reservation_controller.router)
    app.include_router(me_controller.router)

    @app.exception_handler(DomainError)
    def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
        code = STATUS_BY_ERROR.get(type(exc), status.HTTP_400_BAD_REQUEST)
        content: dict[str, object] = {"detail": str(exc)}
        if isinstance(exc, InsufficientBalanceError):
            content |= {"code": exc.code, "balance": str(exc.balance), "required": str(exc.required)}
        return JSONResponse(status_code=code, content=content)

    return app


app = create_app()
