from fastapi import APIRouter, Response, status

from payment_service.controllers.dependencies import ContainerDep, CurrentUser, IdempotencyKey
from payment_service.views.payment_views import ErrorView, ReceiptView, TopUpRequest, WalletView

router = APIRouter(prefix="/v1/wallet", tags=["wallet"])


@router.get("", response_model=WalletView)
def get_wallet(user: CurrentUser, c: ContainerDep) -> WalletView:
    return WalletView.of(c.wallet.statement(user.user_id))


@router.post(
    "/top-ups",
    response_model=ReceiptView,
    status_code=status.HTTP_201_CREATED,
    responses={402: {"model": ErrorView}, 404: {"model": ErrorView}, 409: {"model": ErrorView}},
)
def top_up(
    body: TopUpRequest, response: Response, user: CurrentUser, key: IdempotencyKey, c: ContainerDep
) -> ReceiptView:
    receipt = c.wallet.top_up(user.user_id, body.card_id, body.amount_kurus, key)
    if receipt.replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return ReceiptView.of_receipt(receipt)
