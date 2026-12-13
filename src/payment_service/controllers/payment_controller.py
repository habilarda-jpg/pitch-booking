from fastapi import APIRouter, Depends, Response, status

from payment_service.controllers.dependencies import (
    ContainerDep,
    IdempotencyKey,
    inject_faults,
    internal_caller,
)
from payment_service.views.payment_views import (
    ErrorView,
    InsufficientBalanceView,
    LedgerEntryView,
    ReceiptView,
    WalletOperationRequest,
)

router = APIRouter(
    prefix="/v1", tags=["internal"], dependencies=[Depends(internal_caller), Depends(inject_faults)]
)


@router.post(
    "/payments",
    response_model=ReceiptView,
    status_code=status.HTTP_201_CREATED,
    responses={402: {"model": InsufficientBalanceView}, 409: {"model": ErrorView}, 503: {"model": ErrorView}},
)
def pay_from_wallet(
    body: WalletOperationRequest, response: Response, key: IdempotencyKey, c: ContainerDep
) -> ReceiptView:
    receipt = c.wallet.pay(body.user_id, body.amount_kurus, body.reference, key)
    if receipt.replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return ReceiptView.of_receipt(receipt)


@router.post(
    "/refunds",
    response_model=ReceiptView,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorView}, 503: {"model": ErrorView}},
)
def refund_to_wallet(
    body: WalletOperationRequest, response: Response, key: IdempotencyKey, c: ContainerDep
) -> ReceiptView:
    receipt = c.wallet.refund(body.user_id, body.amount_kurus, body.reference, key)
    if receipt.replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return ReceiptView.of_receipt(receipt)


@router.get("/payments/{entry_id}", response_model=LedgerEntryView, responses={404: {"model": ErrorView}})
def get_payment(entry_id: str, c: ContainerDep) -> LedgerEntryView:
    return LedgerEntryView.of(c.wallet.entry(entry_id))
