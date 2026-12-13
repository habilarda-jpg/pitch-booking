import re
import uuid

from payment_service.application.ports import AuthenticatedUser, AuthenticationError, TokenVerifier
from payment_service.domain.user import UserId

DEV_TOKEN_PREFIX = "dev:"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def dev_user_id(email: str) -> UserId:
    return UserId(str(uuid.uuid5(uuid.NAMESPACE_URL, f"pitch-booking-dev:{email.strip().lower()}")))


class DevTokenVerifier(TokenVerifier):
    def verify(self, token: str) -> AuthenticatedUser:
        if not token.startswith(DEV_TOKEN_PREFIX):
            raise AuthenticationError("Invalid token")
        email = token.removeprefix(DEV_TOKEN_PREFIX).strip().lower()
        if not EMAIL_PATTERN.match(email):
            raise AuthenticationError("Invalid token")
        return AuthenticatedUser(dev_user_id(email), email)
