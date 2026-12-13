class PaymentError(Exception):
    code = "PAYMENT_ERROR"


class CardDeclinedError(PaymentError):
    code = "DECLINED"


class IdempotencyConflictError(PaymentError):
    code = "IDEMPOTENCY_CONFLICT"


class PaymentNotFoundError(PaymentError):
    code = "NOT_FOUND"
