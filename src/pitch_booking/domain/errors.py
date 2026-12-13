from decimal import Decimal


class DomainError(Exception):
    pass


class NotFoundError(DomainError):
    pass


class InvalidReservationError(DomainError):
    pass


class SlotUnavailableError(DomainError):
    pass


class InvalidStateTransitionError(DomainError):
    pass


class PaymentDeclinedError(DomainError):
    pass


class PermissionDeniedError(DomainError):
    pass


class PaymentUnavailableError(DomainError):
    pass


class InsufficientBalanceError(DomainError):
    code = "INSUFFICIENT_BALANCE"

    def __init__(self, balance: Decimal, required: Decimal) -> None:
        super().__init__(
            f"Insufficient balance: your wallet holds {balance} TL but this booking costs {required} TL"
        )
        self.balance = balance
        self.required = required
