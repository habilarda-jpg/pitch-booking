from collections.abc import Callable
from typing import Any

import jwt

from payment_service.application.ports import AuthenticatedUser, AuthenticationError, TokenVerifier
from payment_service.domain.user import UserId

SigningKeyResolver = Callable[[str], Any]

ASYMMETRIC_ALGORITHMS = ("RS256", "ES256", "EdDSA")


def jwks_signing_keys(jwks_url: str) -> SigningKeyResolver:
    client = jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=600, timeout=5)
    return lambda token: client.get_signing_key_from_jwt(token).key


class SupabaseTokenVerifier(TokenVerifier):
    AUDIENCE = "authenticated"

    def __init__(
        self,
        supabase_url: str,
        jwt_secret: str | None = None,
        signing_keys: SigningKeyResolver | None = None,
        leeway_seconds: int = 30,
    ) -> None:
        self._issuer = f"{supabase_url.rstrip('/')}/auth/v1"
        self._secret = jwt_secret
        self._signing_keys = signing_keys or jwks_signing_keys(
            f"{self._issuer}/.well-known/jwks.json"
        )
        self._leeway = leeway_seconds

    def verify(self, token: str) -> AuthenticatedUser:
        try:
            algorithm = jwt.get_unverified_header(token).get("alg", "")
            claims = jwt.decode(
                token,
                self._key_for(token, algorithm),
                algorithms=[algorithm],
                audience=self.AUDIENCE,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": ["exp", "sub", "aud", "iss"]},
            )
        except jwt.PyJWTError as exc:
            raise AuthenticationError("Invalid or expired token") from exc
        email = claims.get("email")
        if not email:
            raise AuthenticationError("Token carries no e-mail address")
        return AuthenticatedUser(UserId(str(claims["sub"])), str(email).lower())

    def _key_for(self, token: str, algorithm: str) -> Any:
        if algorithm == "HS256":
            if not self._secret:
                raise jwt.InvalidAlgorithmError("HS256 tokens need SUPABASE_JWT_SECRET")
            return self._secret
        if algorithm in ASYMMETRIC_ALGORITHMS:
            return self._signing_keys(token)
        raise jwt.InvalidAlgorithmError(f"Unsupported token algorithm {algorithm!r}")
