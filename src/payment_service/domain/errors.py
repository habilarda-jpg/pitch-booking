class PaymentError(Exception):
    code = "PAYMENT_ERROR"


class CardDeclinedError(PaymentError):
    code = "DECLINED"


class InvalidCardError(PaymentError):
    code = "INVALID_CARD"


class CardNotFoundError(PaymentError):
    code = "CARD_NOT_FOUND"


class InvalidAmountError(PaymentError):
    code = "INVALID_AMOUNT"


class IdempotencyConflictError(PaymentError):
    code = "IDEMPOTENCY_CONFLICT"


class NothingToRefundError(PaymentError):
    code = "NOTHING_TO_REFUND"


class EntryNotFoundError(PaymentError):
    code = "NOT_FOUND"


class InsufficientBalanceError(PaymentError):
    code = "INSUFFICIENT_BALANCE"

    def __init__(self, balance_kurus: int, required_kurus: int) -> None:
        super().__init__(
            f"Insufficient balance: the wallet holds {balance_kurus} kuruş "
            f"but {required_kurus} kuruş are required"
        )
        self.balance_kurus = balance_kurus
        self.required_kurus = required_kurus
