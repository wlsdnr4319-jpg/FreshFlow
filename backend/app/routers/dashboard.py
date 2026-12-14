from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.inbound import require_admin
from app.schemas.dashboard import DashboardResponse
from app.services import dashboard_service

router = APIRouter(
    prefix="/api/admin",
    tags=["admin-dashboard"],
    dependencies=[Depends(require_admin)],
)


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(
    db: Annotated[Session, Depends(get_db)],
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    unit: Literal["week", "month"] = "week",
    group: Literal["category", "item", "client"] = "category",
) -> DashboardResponse:
    return dashboard_service.get_dashboard(
        db,
        from_date=from_date,
        to_date=to_date,
        unit=unit,
        group=group,
    )
