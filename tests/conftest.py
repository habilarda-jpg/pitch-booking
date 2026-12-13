import os
from datetime import datetime
from decimal import Decimal

import pytest
from fakes import FakePaymentGateway

from pitch_booking.application.ports import AuthenticatedUser
from pitch_booking.bootstrap import Container, build_container
from pitch_booking.domain.pitch import Pitch
from pitch_booking.infrastructure.clock import FixedClock
from pitch_booking.infrastructure.dev_token_verifier import dev_user_id

DEPLOYMENT_VARIABLES = (
    "APP_ENV",
    "DATABASE_URL",
    "PAYMENT_DATABASE_URL",
    "SUPABASE_URL",
    "SUPABASE_JWT_SECRET",
    "ALLOWED_ORIGINS",
    "PAYMENT_SERVICE_URL",
)
for _name in DEPLOYMENT_VARIABLES:
    os.environ.pop(_name, None)

MONDAY = datetime(2026, 11, 2)
SATURDAY = datetime(2026, 11, 7)


def at(day: datetime, hour: int) -> datetime:
    return day.replace(hour=hour)


NOW = datetime(2026, 11, 1, 12, 0)


def user(email: str) -> AuthenticatedUser:
    return AuthenticatedUser(dev_user_id(email), email)


def bearer(email: str) -> dict[str, str]:
    return {"Authorization": f"Bearer dev:{email}"}


ALI = user("ali@example.com")
VELI = user("veli@example.com")
OWNER = user("owner@example.com")


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def gateway() -> FakePaymentGateway:
    return FakePaymentGateway()


@pytest.fixture
def container(clock: FixedClock, gateway: FakePaymentGateway) -> Container:
    return build_container(clock=clock, payment_gateway=gateway)


@pytest.fixture
def pitch(container: Container) -> Pitch:
    return container.pitch_service.register_pitch(
        "Arena 1", owner_id=OWNER.user_id, hourly_price=Decimal("1000")
    )
