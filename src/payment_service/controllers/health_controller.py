from fastapi import APIRouter

from payment_service.views.payment_views import HealthView

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthView)
def health() -> HealthView:
    return HealthView(status="ok")
