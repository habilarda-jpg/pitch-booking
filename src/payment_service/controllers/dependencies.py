import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from payment_service.application.ports import AuthenticatedUser, AuthenticationError
from payment_service.bootstrap import PaymentContainer

bearer_scheme = HTTPBearer(auto_error=False)


def get_container(request: Request) -> PaymentContainer:
    return request.app.state.container


ContainerDep = Annotated[PaymentContainer, Depends(get_container)]


def unauthorized(detail: str, scheme: str = "Bearer") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": scheme}
    )


def current_user(
    c: ContainerDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> AuthenticatedUser:
    if credentials is None:
        raise unauthorized("Please sign in to continue")
    try:
        return c.token_verifier.verify(credentials.credentials)
    except AuthenticationError as exc:
        raise unauthorized("Your session has expired, please sign in again") from exc


def internal_caller(
    c: ContainerDep,
    internal_token: Annotated[str | None, Header(alias="X-Internal-Token")] = None,
) -> None:
    expected = c.settings.internal_service_token.encode()
    if internal_token is None or not hmac.compare_digest(internal_token.encode(), expected):
        raise unauthorized("This endpoint is for the Booking service only", scheme="X-Internal-Token")


def inject_faults(c: ContainerDep) -> None:
    c.faults.apply()


CurrentUser = Annotated[AuthenticatedUser, Depends(current_user)]
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=100)]
