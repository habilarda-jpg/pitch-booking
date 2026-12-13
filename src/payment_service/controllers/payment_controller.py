from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status

from payment_service.controllers.dependencies import ProcessorDep, inject_faults
from payment_service.views.payment_views import CreatePaymentRequest, ErrorView, PaymentView

router = APIRouter(prefix="/v1/payments", tags=["payments"], dependencies=[Depends(inject_faults)])


@router.post(
    "",
    response_model=PaymentView,
    status_code=status.HTTP_201_CREATED,
    responses={402: {"model": ErrorView}, 409: {"model": ErrorView}, 503: {"model": ErrorView}},
)
def create_payment(
    body: CreatePaymentRequest,
    response: Response,
    processor: ProcessorDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=100)],
) -> PaymentView:
    payment, replayed = processor.charge(idempotency_key, body.to_domain())
    if replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return PaymentView.of(payment)


@router.get("/{payment_id}", response_model=PaymentView, responses={404: {"model": ErrorView}})
def get_payment(payment_id: str, processor: ProcessorDep) -> PaymentView:
    return PaymentView.of(processor.get(payment_id))
