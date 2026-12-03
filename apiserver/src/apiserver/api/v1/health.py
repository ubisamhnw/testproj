from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str


@router.get("/health", response_model=HealthResponse, operation_id="get_health")
def get_health() -> HealthResponse:
    return HealthResponse(status="ok")
