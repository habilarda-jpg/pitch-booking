import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pitch_booking.api.app import create_app
from pitch_booking.bootstrap import build_container

ROOT = Path(__file__).resolve().parent.parent
BLUEPRINT = (ROOT / "render.yaml").read_text(encoding="utf-8")
SECRETS = ("DATABASE_URL", "PAYMENT_DATABASE_URL", "SUPABASE_URL", "SUPABASE_JWT_SECRET", "ALLOWED_ORIGINS", "PAYMENT_SERVICE_URL", "INTERNAL_SERVICE_TOKEN")


def services() -> dict[str, str]:
    blocks = re.split(r"\n  - type: web\n", BLUEPRINT.split("services:", 1)[1])
    return {re.search(r"name: (\S+)", b).group(1): b for b in blocks if "name:" in b}


def test_blueprint_declares_two_free_python_services_with_health_checks():
    found = services()
    assert set(found) == {"pitch-booking-api", "pitch-payment-service"}
    for block in found.values():
        assert "runtime: python" in block
        assert "plan: free" in block
        assert "healthCheckPath: /health" in block
        assert "uv sync --frozen --no-dev" in block
        assert re.search(r"key: APP_ENV\n\s+value: production", block)
    assert "pitch_booking.api.app:app" in found["pitch-booking-api"]
    assert "payment_service.app:app" in found["pitch-payment-service"]


@pytest.mark.parametrize("secret", SECRETS)
def test_every_secret_is_entered_in_the_dashboard_not_committed(secret):
    assert re.search(rf"key: {secret}\n\s+sync: false", BLUEPRINT)


def test_vercel_builds_the_vite_app_into_dist():
    config = json.loads((ROOT / "frontend" / "vercel.json").read_text(encoding="utf-8"))
    assert config["framework"] == "vite"
    assert config["outputDirectory"] == "dist"


def test_env_examples_hold_no_values_for_secrets():
    for path in (ROOT / ".env.example", ROOT / "frontend" / ".env.example"):
        for line in path.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if any(word in name for word in ("SECRET", "KEY", "DATABASE_URL")):
                assert value == "", name


def test_booking_api_health_endpoint():
    assert TestClient(create_app(build_container(seed=True))).get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("secret", ["SUPABASE_URL", "ALLOWED_ORIGINS", "INTERNAL_SERVICE_TOKEN"])
def test_both_services_get_auth_cors_and_service_token(secret):
    for block in services().values():
        assert re.search(rf"key: {secret}\n\s+sync: false", block)
