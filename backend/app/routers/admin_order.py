from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.routers.auth import get_rtr_session_factory
from app.routers.inbound import require_admin
from app.schemas.admin_order import (
    AdminOrderDetail,
    AdminOrderListItem,
    ShipOrderResponse,
)
from app.schemas.order_detail import OrderCancelResponse, OrderStatus
from app.services import admin_order_service as service


router = APIRouter(
    prefix="/api/admin/orders",
    tags=["admin-orders"],
    dependencies=[Depends(require_admin)],
)

DATE_FILTER_PATTERN = r"^(?:[0-9]{4}-[0-9]{2}-[0-9]{2})?$"
OrderId = Annotated[str, Path(min_length=1, max_length=20)]
WriteSessions = Annotated[sessionmaker, Depends(get_rtr_session_factory)]


# 22번. 주문 목록
@router.get("", response_model=list[AdminOrderListItem])
def list_orders(
    db: Annotated[Session, Depends(get_db)],
    from_value: Annotated[
        str | None, Query(alias="from", pattern=DATE_FILTER_PATTERN)
    ] = None,
    to_value: Annotated[
        str | None, Query(alias="to", pattern=DATE_FILTER_PATTERN)
    ] = None,
    client_id: Annotated[str | None, Query(max_length=10)] = None,
    status: OrderStatus | Literal[""] | None = None,
):
    return service.list_orders(
        db,
        from_value=from_value,
        to_value=to_value,
        client_id=client_id,
        status=status or None,
    )


# 23번. 주문 상세
@router.get("/{order_id}", response_model=AdminOrderDetail)
def get_order_detail(order_id: OrderId, db: Annotated[Session, Depends(get_db)]):
    return service.get_order_detail(db, order_id)


# 24번. 출고
@router.post("/{order_id}/ship", response_model=ShipOrderResponse)
def ship_order(order_id: OrderId, sessions: WriteSessions):
    return service.ship_order(sessions, order_id)


# 25번. 주문 취소
@router.post("/{order_id}/cancel", response_model=OrderCancelResponse)
def cancel_order(order_id: OrderId, sessions: WriteSessions):
    return service.cancel_order(sessions, order_id)