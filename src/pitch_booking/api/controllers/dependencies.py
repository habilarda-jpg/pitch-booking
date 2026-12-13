from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from pitch_booking.application.ports import AuthenticatedUser, AuthenticationError
from pitch_booking.bootstrap import Container

bearer_scheme = HTTPBearer(auto_error=False)


def get_container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]


def unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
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


CurrentUser = Annotated[AuthenticatedUser, Depends(current_user)]
