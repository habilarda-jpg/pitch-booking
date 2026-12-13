import time

import jwt
import pytest
from payment_support import auth, payment_client, payment_container

from payment_service.bootstrap import (
    DEV_INTERNAL_SERVICE_TOKEN,
    ConfigurationError,
    PaymentSettings,
    build_container,
)
from payment_service.infrastructure.dev_token_verifier import DevTokenVerifier, dev_user_id
from payment_service.infrastructure.supabase_token_verifier import SupabaseTokenVerifier
from pitch_booking.infrastructure.dev_token_verifier import dev_user_id as booking_dev_user_id

SUPABASE_URL = "https://example-project.supabase.co"
SECRET = "test-only-secret-that-is-long-enough-for-hs256"


def test_defaults_are_local_development():
    settings = PaymentSettings.from_env({})
    assert settings.database_url is None
    assert settings.supabase_url is None
    assert settings.internal_service_token == DEV_INTERNAL_SERVICE_TOKEN
    assert settings.allowed_origins == ("http://localhost:5173", "http://127.0.0.1:5173")


def test_settings_read_the_environment():
    settings = PaymentSettings.from_env(
        {
            "APP_ENV": "production",
            "PAYMENT_DATABASE_URL": "postgresql://p",
            "SUPABASE_URL": SUPABASE_URL,
            "INTERNAL_SERVICE_TOKEN": "s3cret",
            "ALLOWED_ORIGINS": "https://app.vercel.app/",
        }
    )
    assert settings.internal_service_token == "s3cret"
    assert settings.allowed_origins == ("https://app.vercel.app",)
    settings.validate()


@pytest.mark.parametrize(
    ("environ", "missing"),
    [
        ({"APP_ENV": "production", "SUPABASE_URL": SUPABASE_URL, "INTERNAL_SERVICE_TOKEN": "x"}, "PAYMENT_DATABASE_URL"),
        ({"APP_ENV": "production", "PAYMENT_DATABASE_URL": "postgresql://p", "INTERNAL_SERVICE_TOKEN": "x"}, "SUPABASE_URL"),
        ({"APP_ENV": "production", "PAYMENT_DATABASE_URL": "postgresql://p", "SUPABASE_URL": SUPABASE_URL}, "INTERNAL_SERVICE_TOKEN"),
    ],
)
def test_production_refuses_development_fallbacks(environ, missing):
    with pytest.raises(ConfigurationError, match=missing):
        build_container(settings=PaymentSettings.from_env(environ))


def test_dev_user_ids_match_the_booking_service():
    assert dev_user_id("ali@example.com") == booking_dev_user_id("ali@example.com")


def test_payment_service_verifies_supabase_tokens_itself():
    settings = PaymentSettings(supabase_url=SUPABASE_URL, supabase_jwt_secret=SECRET)
    container = payment_container(settings=settings)
    assert isinstance(container.token_verifier, SupabaseTokenVerifier)
    assert isinstance(payment_container().token_verifier, DevTokenVerifier)
    now = int(time.time())
    token = jwt.encode(
        {"sub": "8f14e45f-ceea-467a-9575-6f1c0e1a2b3c", "email": "a@b.com", "aud": "authenticated",
         "iss": f"{SUPABASE_URL}/auth/v1", "exp": now + 600},
        SECRET,
        algorithm="HS256",
    )
    client = payment_client(container)
    assert client.get("/v1/wallet", headers={"Authorization": f"Bearer {token}"}).json()["balance_kurus"] == 0
    assert client.get("/v1/wallet", headers=auth("a@b.com")).status_code == 401
