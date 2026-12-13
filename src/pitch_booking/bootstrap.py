from dataclasses import dataclass
from decimal import Decimal

from pitch_booking.application.availability_service import AvailabilityService
from pitch_booking.application.event_publisher import EventPublisher
from pitch_booking.application.pitch_service import PitchService
from pitch_booking.application.ports import Clock, PaymentGateway
from pitch_booking.application.reservation_service import ReservationService
from pitch_booking.domain.factories import ReservationFactory, SlotFactory
from pitch_booking.domain.pricing import PriceCalculator
from pitch_booking.infrastructure.circuit_breaker_payment_gateway import (
    CircuitBreakerPaymentGateway,
)
from pitch_booking.infrastructure.clock import SystemClock
from pitch_booking.infrastructure.http_payment_gateway import (
    HttpPaymentGateway,
    payment_service_url,
)
from pitch_booking.infrastructure.in_memory_repositories import (
    InMemoryPitchRepository,
    InMemoryReservationRepository,
)
from pitch_booking.infrastructure.notifications import AuditLog, EmailNotifier
from pitch_booking.infrastructure.retrying_payment_gateway import RetryingPaymentGateway


def resilient_payment_gateway(base_url: str) -> PaymentGateway:
    return CircuitBreakerPaymentGateway(
        RetryingPaymentGateway(
            HttpPaymentGateway.for_url(base_url),
            budget_seconds=3.0,
            attempt_timeout_seconds=HttpPaymentGateway.ATTEMPT_TIMEOUT_SECONDS,
        )
    )


@dataclass
class Container:
    pitch_service: PitchService
    reservation_service: ReservationService
    availability_service: AvailabilityService
    email_notifier: EmailNotifier
    audit_log: AuditLog
    payment_gateway: PaymentGateway
    clock: Clock


def build_container(
    seed: bool = False,
    clock: Clock | None = None,
    payment_gateway: PaymentGateway | None = None,
) -> Container:
    clock = clock or SystemClock()
    payment_gateway = payment_gateway or resilient_payment_gateway(payment_service_url())
    pitches = InMemoryPitchRepository()
    reservations = InMemoryReservationRepository()
    calculator = PriceCalculator()

    email_notifier = EmailNotifier()
    audit_log = AuditLog()
    publisher = EventPublisher()
    publisher.subscribe(email_notifier)
    publisher.subscribe(audit_log)

    pitch_service = PitchService(pitches)
    container = Container(
        pitch_service=pitch_service,
        reservation_service=ReservationService(
            pitches,
            reservations,
            ReservationFactory(calculator),
            payment_gateway,
            publisher,
            clock,
        ),
        availability_service=AvailabilityService(
            pitches, reservations, SlotFactory(calculator), clock
        ),
        email_notifier=email_notifier,
        audit_log=audit_log,
        payment_gateway=payment_gateway,
        clock=clock,
    )
    if seed:
        pitch_service.register_pitch("Kadıköy Arena", owner_id=1, hourly_price=Decimal("1200"))
        pitch_service.register_pitch("Beşiktaş Halı Saha", owner_id=2, hourly_price=Decimal("1000"))
    return container
