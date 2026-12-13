from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from pitch_booking.application.ports import PaymentGateway
from pitch_booking.domain.errors import InsufficientBalanceError
from pitch_booking.domain.user import UserId


@dataclass(frozen=True)
class Charge:
    amount: Decimal
    user_id: UserId
    reference: str
    payment_id: str


class FakePaymentGateway(PaymentGateway):
    def __init__(self, starting_balance: Decimal = Decimal("10000")) -> None:
        self.balances: dict[str, Decimal] = defaultdict(lambda: starting_balance)
        self.charges: list[Charge] = []
        self.refunds: list[Charge] = []

    def set_balance(self, user_id: UserId, amount: Decimal) -> None:
        self.balances[user_id] = amount

    def pay(self, user_id: UserId, amount: Decimal, reference: str) -> str:
        if self.balances[user_id] < amount:
            raise InsufficientBalanceError(self.balances[user_id], amount)
        self.balances[user_id] -= amount
        payment_id = f"TXN-{1000 + len(self.charges) + len(self.refunds)}"
        self.charges.append(Charge(amount, user_id, reference, payment_id))
        return payment_id

    def refund(self, user_id: UserId, amount: Decimal, reference: str) -> str:
        self.balances[user_id] += amount
        refund_id = f"TXN-{1000 + len(self.charges) + len(self.refunds)}"
        self.refunds.append(Charge(amount, user_id, reference, refund_id))
        return refund_id
