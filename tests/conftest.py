from datetime import datetime
from decimal import Decimal

import pytest
from fakes import FakePaymentGateway

from pitch_booking.bootstrap import Container, build_container
from pitch_booking.domain.pitch import Pitch
from pitch_booking.infrastructure.clock import FixedClock

MONDAY = datetime(2026, 11, 2)
SATURDAY = datetime(2026, 11, 7)


def at(day: datetime, hour: int) -> datetime:
    return day.replace(hour=hour)


NOW = datetime(2026, 11, 1, 12, 0)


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
    return container.pitch_service.register_pitch("Arena 1", owner_id=10, hourly_price=Decimal("1000"))
