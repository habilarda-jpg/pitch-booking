from decimal import Decimal

import pytest
from fakes import FakePaymentGateway
from fastapi.testclient import TestClient

from conftest import bearer
from pitch_booking.api.app import create_app
from pitch_booking.bootstrap import Settings, build_container
from pitch_booking.infrastructure.dev_token_verifier import dev_user_id

ALI = bearer("ali@example.com")
VELI = bearer("veli@example.com")
KADIKOY_OWNER = bearer("kadikoy.owner@example.com")
BODY = {"pitch_id": 1, "start": "2026-11-02T20:00:00"}


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(build_container(seed=True, payment_gateway=FakePaymentGateway())))


def book(client, headers=ALI, **overrides):
    return client.post("/reservations", json={**BODY, **overrides}, headers=headers)


def test_full_booking_flow(client):
    pitches = client.get("/pitches").json()
    assert len(pitches) == 2
    assert "owner_id" not in pitches[0]
    pitch_id = pitches[0]["id"]

    slots = client.get(f"/pitches/{pitch_id}/slots", params={"day": "2026-11-02"}).json()
    assert all(s["available"] for s in slots)

    created = book(client, pitch_id=pitch_id)
    assert created.status_code == 201
    reservation = created.json()
    assert reservation["status"] == "PENDING"
    assert reservation["customer_email"] == "ali@example.com"
    assert float(reservation["price"]) == 1560.0

    paid = client.post(
        f"/reservations/{reservation['id']}/pay", headers=ALI
    )
    assert paid.json()["status"] == "CONFIRMED"

    slots = client.get(f"/pitches/{pitch_id}/slots", params={"day": "2026-11-02"}).json()
    assert [s["available"] for s in slots if s["start"].endswith("20:00:00")] == [False]

    cancelled = client.post(f"/reservations/{reservation['id']}/cancel", headers=ALI)
    assert cancelled.json()["status"] == "CANCELLED"


def test_domain_errors_map_to_http_status_codes(client):
    first = book(client).json()
    assert book(client).status_code == 409
    assert client.get("/reservations/999", headers=ALI).status_code == 404
    assert client.post(f"/reservations/{first['id']}/pay", headers=ALI).status_code == 200
    assert client.patch("/pitches/1/price", json={"hourly_price": "10"}, headers=ALI).status_code == 403
    assert book(client, start="2026-11-02T05:00:00").status_code == 400


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/pitches", {"name": "X", "hourly_price": "100"}),
        ("patch", "/pitches/1/price", {"hourly_price": "10"}),
        ("post", "/reservations", BODY),
        ("get", "/reservations/1", None),
        ("post", "/reservations/1/pay", None),
        ("post", "/reservations/1/cancel", None),
        ("get", "/me/reservations", None),
        ("get", "/me/pitches", None),
    ],
)
@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer not-a-token"}, {"Authorization": "Basic YTpi"}, {"Authorization": "Bearer dev:nope"}],
)
def test_protected_endpoints_require_a_valid_token(client, method, path, body, headers):
    response = client.request(method, path, json=body, headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_public_endpoints_need_no_token(client):
    assert client.get("/pitches").status_code == 200
    assert client.get("/pitches/1/slots", params={"day": "2026-11-02"}).status_code == 200
    assert client.get("/health").json() == {"status": "ok"}


def test_insufficient_balance_is_402_and_the_reservation_stays_pending():
    gateway = FakePaymentGateway(starting_balance=Decimal("1000"))
    client = TestClient(create_app(build_container(seed=True, payment_gateway=gateway)))
    reservation = book(client).json()
    response = client.post(f"/reservations/{reservation['id']}/pay", headers=ALI)
    assert response.status_code == 402
    assert response.json() == {
        "detail": "Insufficient balance: your wallet holds 1000 TL but this booking costs 1560.00 TL",
        "code": "INSUFFICIENT_BALANCE",
        "balance": "1000",
        "required": "1560.00",
    }
    assert client.get(f"/reservations/{reservation['id']}", headers=ALI).json()["status"] == "PENDING"
    gateway.set_balance(dev_user_id("ali@example.com"), Decimal("2000"))
    paid = client.post(f"/reservations/{reservation['id']}/pay", headers=ALI)
    assert paid.json()["status"] == "CONFIRMED"


def test_cancelling_a_paid_reservation_refunds_the_wallet():
    gateway = FakePaymentGateway(starting_balance=Decimal("2000"))
    client = TestClient(create_app(build_container(seed=True, payment_gateway=gateway)))
    reservation = book(client).json()
    client.post(f"/reservations/{reservation['id']}/pay", headers=ALI)
    cancelled = client.post(f"/reservations/{reservation['id']}/cancel", headers=ALI)
    assert cancelled.json()["status"] == "CANCELLED"
    assert [(r.amount, r.reference) for r in gateway.refunds] == [(Decimal("1560.00"), f"reservation-{reservation['id']}")]
    assert list(gateway.balances.values()) == [Decimal("2000.00")]


def test_customer_comes_from_the_token_not_the_body(client):
    created = book(client, customer_email="someone.else@example.com").json()
    assert created["customer_email"] == "ali@example.com"


def test_reservations_of_another_user_are_not_found(client):
    reservation = book(client).json()
    url = f"/reservations/{reservation['id']}"
    assert client.get(url, headers=VELI).status_code == 404
    assert client.post(f"{url}/pay", headers=VELI).status_code == 404
    assert client.post(f"{url}/cancel", headers=VELI).status_code == 404
    assert client.get(url, headers=ALI).json()["status"] == "PENDING"


def test_me_reservations_lists_only_my_reservations(client):
    mine = book(client).json()
    book(client, headers=VELI, start="2026-11-02T21:00:00")
    listed = client.get("/me/reservations", headers=ALI).json()
    assert [r["id"] for r in listed] == [mine["id"]]
    assert client.get("/me/reservations", headers=bearer("new@example.com")).json() == []


def test_owner_creates_pitch_and_changes_price(client):
    created = client.post("/pitches", json={"name": "Yeni Saha", "hourly_price": "800"}, headers=ALI)
    assert created.status_code == 201
    pitch_id = created.json()["id"]
    assert [p["id"] for p in client.get("/me/pitches", headers=ALI).json()] == [pitch_id]
    assert client.get("/me/pitches", headers=VELI).json() == []

    updated = client.patch(f"/pitches/{pitch_id}/price", json={"hourly_price": "900"}, headers=ALI)
    assert float(updated.json()["hourly_price"]) == 900.0
    forbidden = client.patch(f"/pitches/{pitch_id}/price", json={"hourly_price": "1"}, headers=VELI)
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"] == "Only the pitch owner can change its price"


def test_owner_id_in_the_body_is_ignored(client):
    created = client.post(
        "/pitches", json={"name": "Saha", "owner_id": "someone", "hourly_price": "800"}, headers=ALI
    ).json()
    assert client.patch(f"/pitches/{created['id']}/price", json={"hourly_price": "900"}, headers=ALI).status_code == 200


def test_seeded_pitches_belong_to_the_demo_owners(client):
    assert client.patch("/pitches/1/price", json={"hourly_price": "1300"}, headers=KADIKOY_OWNER).status_code == 200
    assert [p["name"] for p in client.get("/me/pitches", headers=KADIKOY_OWNER).json()] == ["Kadıköy Arena"]


def test_cors_allows_vite_dev_server(client):
    response = client.options(
        "/pitches",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
    )
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    other = client.get("/pitches", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_cors_origins_come_from_settings():
    settings = Settings(allowed_origins=("https://pitch-booking.vercel.app",))
    app = create_app(build_container(seed=True, payment_gateway=FakePaymentGateway(), settings=settings))
    client = TestClient(app)
    allowed = client.get("/pitches", headers={"Origin": "https://pitch-booking.vercel.app"})
    assert allowed.headers["access-control-allow-origin"] == "https://pitch-booking.vercel.app"
    local = client.get("/pitches", headers={"Origin": "http://localhost:5173"})
    assert "access-control-allow-origin" not in local.headers
    preflight = client.options(
        "/reservations",
        headers={
            "Origin": "https://pitch-booking.vercel.app",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert preflight.status_code == 200
