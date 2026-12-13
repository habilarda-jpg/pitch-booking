import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from pitch_booking.application.ports import AuthenticationError
from pitch_booking.bootstrap import ConfigurationError, Settings, build_container
from pitch_booking.infrastructure.dev_token_verifier import DevTokenVerifier, dev_user_id
from pitch_booking.infrastructure.supabase_token_verifier import SupabaseTokenVerifier

SUPABASE_URL = "https://example-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
SECRET = "test-only-secret-that-is-long-enough-for-hs256"
USER_ID = "8f14e45f-ceea-467a-9575-6f1c0e1a2b3c"


def claims(**overrides):
    now = int(time.time())
    return {
        "sub": USER_ID,
        "email": "Ali@Example.com",
        "aud": "authenticated",
        "iss": ISSUER,
        "role": "authenticated",
        "iat": now,
        "exp": now + 3600,
        **overrides,
    }


def hs256(**overrides) -> str:
    return jwt.encode(claims(**overrides), SECRET, algorithm="HS256")


@pytest.fixture
def verifier() -> SupabaseTokenVerifier:
    return SupabaseTokenVerifier(SUPABASE_URL, SECRET, signing_keys=lambda token: pytest.fail("no JWKS"))


def test_dev_verifier_accepts_dev_tokens_with_a_stable_user_id():
    user = DevTokenVerifier().verify("dev: Ali@Example.com ")
    assert user.email == "ali@example.com"
    assert user.user_id == dev_user_id("ali@example.com")
    assert DevTokenVerifier().verify("dev:ali@example.com").user_id == user.user_id
    assert DevTokenVerifier().verify("dev:veli@example.com").user_id != user.user_id


@pytest.mark.parametrize("token", ["", "ali@example.com", "dev:", "dev:not-an-email", "dev:a b@c.d", hs256()])
def test_dev_verifier_rejects_everything_else(token):
    with pytest.raises(AuthenticationError):
        DevTokenVerifier().verify(token)


def test_supabase_verifier_accepts_a_valid_hs256_token(verifier):
    user = verifier.verify(hs256())
    assert user.user_id == USER_ID
    assert user.email == "ali@example.com"


@pytest.mark.parametrize(
    "token",
    [
        hs256(exp=int(time.time()) - 120),
        hs256(aud="anon"),
        hs256(iss="https://other-project.supabase.co/auth/v1"),
        hs256(email=None),
        jwt.encode(claims(), "a-different-secret-that-is-also-long-enough", algorithm="HS256"),
        jwt.encode({k: v for k, v in claims().items() if k != "exp"}, SECRET, algorithm="HS256"),
        jwt.encode(claims(), None, algorithm="none"),
        "dev:ali@example.com",
        "not.a.jwt",
    ],
    ids=["expired", "audience", "issuer", "no-email", "bad-signature", "no-exp", "alg-none", "dev-token", "garbage"],
)
def test_supabase_verifier_rejects_invalid_tokens(verifier, token):
    with pytest.raises(AuthenticationError):
        verifier.verify(token)


def test_supabase_verifier_checks_asymmetric_tokens_against_the_signing_key():
    private_key = ec.generate_private_key(ec.SECP256R1())
    requested = []

    def signing_keys(token):
        requested.append(jwt.get_unverified_header(token)["kid"])
        return private_key.public_key()

    verifier = SupabaseTokenVerifier(SUPABASE_URL, signing_keys=signing_keys)
    token = jwt.encode(claims(), private_key, algorithm="ES256", headers={"kid": "key-1"})
    assert verifier.verify(token).user_id == USER_ID
    assert requested == ["key-1"]

    forged = jwt.encode(claims(), ec.generate_private_key(ec.SECP256R1()), algorithm="ES256", headers={"kid": "key-1"})
    with pytest.raises(AuthenticationError):
        verifier.verify(forged)
    with pytest.raises(AuthenticationError):
        verifier.verify(hs256())


def test_settings_default_to_local_development():
    settings = Settings.from_env({})
    assert settings.database_url is None
    assert not settings.uses_supabase_auth
    assert settings.allowed_origins == ("http://localhost:5173", "http://127.0.0.1:5173")
    assert settings.payment_service_url == "http://localhost:8001"


def test_settings_read_the_environment():
    settings = Settings.from_env(
        {
            "APP_ENV": "Production",
            "DATABASE_URL": "postgresql://db",
            "SUPABASE_URL": SUPABASE_URL,
            "SUPABASE_JWT_SECRET": SECRET,
            "ALLOWED_ORIGINS": "https://a.vercel.app/, https://b.example ,",
            "PAYMENT_SERVICE_URL": "https://pay.onrender.com",
            "INTERNAL_SERVICE_TOKEN": "s3cret",
        }
    )
    assert settings.is_production
    assert settings.allowed_origins == ("https://a.vercel.app", "https://b.example")
    assert settings.payment_service_url == "https://pay.onrender.com"
    settings.validate()


def test_dev_auth_is_used_without_supabase_and_supabase_auth_with_it():
    assert isinstance(build_container(settings=Settings()).token_verifier, DevTokenVerifier)
    supabase = build_container(settings=Settings(supabase_url=SUPABASE_URL, supabase_jwt_secret=SECRET))
    assert isinstance(supabase.token_verifier, SupabaseTokenVerifier)


@pytest.mark.parametrize(
    "environ",
    [
        {"APP_ENV": "production"},
        {"APP_ENV": "production", "DATABASE_URL": "postgresql://db"},
        {"APP_ENV": "production", "SUPABASE_URL": SUPABASE_URL},
        {"APP_ENV": "production", "DATABASE_URL": "postgresql://db", "SUPABASE_URL": SUPABASE_URL},
    ],
)
def test_production_refuses_in_memory_storage_or_dev_login(environ):
    with pytest.raises(ConfigurationError, match="local development only"):
        build_container(settings=Settings.from_env(environ))


def test_jwt_secret_without_supabase_url_is_a_configuration_error():
    with pytest.raises(ConfigurationError):
        Settings.from_env({"SUPABASE_JWT_SECRET": SECRET}).validate()
