from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.routers.auth import get_rtr_session_factory
from app.routers.inbound import require_admin
from app.schemas import admin_planning as dto
from app.schemas.user import Account
from app.services import admin_planning_service as service


router = APIRouter(
    prefix="/api/admin",
    tags=["admin-planning"],
    dependencies=[Depends(require_admin)],
)

ReadDb = Annotated[Session, Depends(get_db)]
WriteSessions = Annotated[sessionmaker, Depends(get_rtr_session_factory)]
Admin = Annotated[Account, Depends(require_admin)]
ItemCode = Annotated[str | None, Query(max_length=6)]
KindCode = Annotated[str | None, Query(max_length=2)]
Category = Annotated[str | None, Query(max_length=10)]


@router.get("/alerts", response_model=list[dto.Alert])
def list_alerts(db: ReadDb, type: dto.AlertType | Literal[""] | None = None):
    return service.list_alerts(db, type or None)


@router.post("/alerts/price/confirm", status_code=204, response_class=Response)
def confirm_price_alert(request: dto.PriceAlertConfirm, sessions: WriteSessions, admin: Admin):
    service.confirm_price_alert(sessions, request, admin.account_id)
    return Response(status_code=204)


@router.get("/forecasts/sales")
def get_sales_forecast(
    db: ReadDb,
    client_id: Annotated[str | None, Query(max_length=10)] = None,
    item_code: ItemCode = None,
    kind_code: KindCode = None,
    group: Literal["item", ""] | None = None,
) -> dto.SalesResponse:
    return service.sales_forecast(
        db, client_id=client_id, item_code=item_code, kind_code=kind_code, group=group,
    )


@router.get("/forecasts/prices")
def get_price_forecast(
    db: ReadDb, category: Category = None, item_code: ItemCode = None, kind_code: KindCode = None,
) -> dto.PricesResponse:
    return service.price_forecast(db, category=category, item_code=item_code, kind_code=kind_code)


@router.get("/recommendations")
def get_recommendations(db: ReadDb, category: Category = None) -> dto.RecommendationsResponse:
    return service.recommendations(db, category=category)