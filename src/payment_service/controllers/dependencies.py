from typing import Annotated

from fastapi import Depends, Request

from payment_service.application.payment_processor import PaymentProcessor
from payment_service.infrastructure.fault_injection import FaultInjector


def get_processor(request: Request) -> PaymentProcessor:
    return request.app.state.processor


def inject_faults(request: Request) -> None:
    injector: FaultInjector = request.app.state.faults
    injector.apply()


ProcessorDep = Annotated[PaymentProcessor, Depends(get_processor)]
