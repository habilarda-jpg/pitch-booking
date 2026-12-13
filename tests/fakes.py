from dataclasses import dataclass
from decimal import Decimal

from pitch_booking.application.ports import PaymentGateway
from pitch_booking.domain.errors import PaymentDeclinedError


@dataclass(frozen=True)
class Charge:
    amount: Decimal
    card_number: str
    reference: str
    payment_id: str


class FakePaymentGateway(PaymentGateway):
    DECLINED_SUFFIX = "0002"

    def __init__(self) -> None:
        self.charges: list[Charge] = []

    def charge(self, amount: Decimal, card_number: str, reference: str) -> str:
        card = card_number.replace(" ", "")
        if not (card.isdigit() and len(card) == 16) or card.endswith(self.DECLINED_SUFFIX):
            raise PaymentDeclinedError("Payment declined: Insufficient funds")
        payment_id = f"PAY-{1000 + len(self.charges)}"
        self.charges.append(Charge(amount, card, reference, payment_id))
        return payment_id
