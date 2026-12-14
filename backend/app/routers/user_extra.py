from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.routers.auth import get_rtr_session_factory
from app.routers.inbound import require_admin
from app.routers.user_order_detail import require_user_client_id
from app.schemas.user import Account
from app.schemas.user_extra import (
    ItemRequestCreate,
    ItemRequestDecision,
    ItemRequestOut,
    ItemRequestStatus,
    OrderStats,
    RequestableItem,
)
from app.services import user_extra_service as service

# 50~53번: 거래처 품종별 구매 통계, 품종 추가 요청
router = APIRouter(prefix="/api/user", tags=["user-extra"])
# 54번: 담당자의 품종 추가 요청 처리
admin_router = APIRouter(prefix="/api/admin/item-requests", tags=["admin-item-requests"],
                         dependencies=[Depends(require_admin)])
ClientId = Annotated[str, Depends(require_user_client_id)]
Db = Annotated[Session, Depends(get_db)]
Sessions = Annotated[sessionmaker, Depends(get_rtr_session_factory)]


@router.get("/order-stats")
def order_stats(
    db: Db, client_id: ClientId,
    from_date: Annotated[date, Query(alias="from")], to_date: Annotated[date, Query(alias="to")],
) -> OrderStats:
    return service.order_stats(db, client_id, from_date, to_date)


@router.get("/requestable-items")
def requestable_items(db: Db, client_id: ClientId) -> list[RequestableItem]:
    return service.requestable_items(db, client_id)


@router.get("/item-requests")
def list_my_requests(db: Db, client_id: ClientId) -> list[ItemRequestOut]:
    return service.list_my_requests(db, client_id)


@router.post("/item-requests", status_code=201)
def create_request(request: ItemRequestCreate, client_id: ClientId, sessions: Sessions) -> ItemRequestOut:
    return service.create_request(sessions, client_id, request)


@admin_router.get("")
def list_requests(db: Db, status: ItemRequestStatus | None = None) -> list[ItemRequestOut]:
    return service.list_requests(db, status)


@admin_router.post("/{request_id}/decision")
def decide_request(
    request_id: Annotated[int, Path(ge=1)], decision: ItemRequestDecision, sessions: Sessions,
    account: Annotated[Account, Depends(require_admin)],
) -> ItemRequestOut:
    return service.decide_request(sessions, request_id, decision, account.account_id)
