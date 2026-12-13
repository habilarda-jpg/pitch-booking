from datetime import UTC, datetime

from fastapi.testclient import TestClient

from payment_service.app import create_app
from payment_service.bootstrap import (
    DEV_INTERNAL_SERVICE_TOKEN,
    PaymentContainer,
    PaymentSettings,
    build_container,
)
from payment_service.infrastructure.clock import FixedClock
from payment_service.infrastructure.fault_injection import FaultInjector, FaultSettings

GOOD_CARD = "4242 4242 4242 4242"
DECLINED_CARD = "4000 0000 0000 0002"
PAYMENT_NOW = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
INTERNAL = {"X-Internal-Token": DEV_INTERNAL_SERVICE_TOKEN}


def payment_container(faults: FaultInjector | None = None, **kwargs) -> PaymentContainer:
    return build_container(
        settings=kwargs.pop("settings", PaymentSettings()),
        faults=faults or FaultInjector(FaultSettings()),
        clock=FixedClock(PAYMENT_NOW),
        **kwargs,
    )


def payment_client(container: PaymentContainer) -> TestClient:
    return TestClient(create_app(container))


def auth(email: str) -> dict[str, str]:
    return {"Authorization": f"Bearer dev:{email}"}


def add_card(client, email="ali@example.com", number=GOOD_CARD, **overrides):
    body = {"card_number": number, "holder_name": "Ali Yılmaz", "expiry_month": 12, "expiry_year": 2030, **overrides}
    return client.post("/v1/cards", json=body, headers=auth(email))


def top_up(client, card_id, amount_kurus, key="top-up-1", email="ali@example.com"):
    return client.post(
        "/v1/wallet/top-ups",
        json={"card_id": card_id, "amount_kurus": amount_kurus},
        headers={**auth(email), "Idempotency-Key": key},
    )


def internal(client, path, user_id, amount_kurus, reference="reservation-1", key=None):
    return client.post(
        path,
        json={"user_id": user_id, "amount_kurus": amount_kurus, "reference": reference},
        headers={**INTERNAL, "Idempotency-Key": key or reference},
    )
