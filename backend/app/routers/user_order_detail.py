from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Security, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker
from urllib.parse import quote

from app.database import get_db
from app.routers.auth import get_rtr_session_factory
from app.schemas.order_detail import (
    OrderCancelResponse,
    OrderCreateRequest,
    OrderCreateResponse,
    OrderDetailResponse,
    OrderListItem,
    OrderStatus,
)
from app.services import auth_service, order_detail_service


router = APIRouter(prefix="/api/user/orders", tags=["user-orders"])
bearer_scheme = HTTPBearer(auto_error=False)
DATE_FILTER_PATTERN = r"^(?:[0-9]{4}-[0-9]{2}-[0-9]{2})?$"


# 로그인 정보를 확인하고 거래처 ID를 가져옵니다.
def require_user_client_id(
    db: Annotated[Session, Depends(get_db)],
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Security(bearer_scheme),
    ],
) -> str:
    token = credentials.credentials if credentials is not None else None
    account = auth_service.authenticate_token(db, token, required_role="user")

    if account.client_id is None:
        raise HTTPException(
            status_code=403,
            detail={"code": "FORBIDDEN", "message": "접근 권한이 없습니다"},
        )

    return account.client_id


# 5번. 내 주문 목록
@router.get("", response_model=list[OrderListItem])
def get_my_orders(
    db: Annotated[Session, Depends(get_db)],
    client_id: Annotated[str, Depends(require_user_client_id)],
    from_value: Annotated[
        str | None, Query(alias="from", pattern=DATE_FILTER_PATTERN)
    ] = None,
    to_value: Annotated[
        str | None, Query(alias="to", pattern=DATE_FILTER_PATTERN)
    ] = None,
    status: OrderStatus | Literal[""] | None = None,
) -> list[OrderListItem]:
    return order_detail_service.list_my_orders(
        db,
        client_id,
        from_value=from_value,
        to_value=to_value,
        status=status or None,
    )


# 4번. 주문하기
@router.post("", status_code=201, response_model=OrderCreateResponse)
def create_order(
    request: OrderCreateRequest,
    client_id: Annotated[str, Depends(require_user_client_id)],
    sessions: Annotated[sessionmaker, Depends(get_rtr_session_factory)],
) -> OrderCreateResponse:
    return order_detail_service.create_my_order(sessions, client_id, request)


# 6번. 내 주문 상세
@router.get("/{order_id}", response_model=OrderDetailResponse)
def get_order_detail(
    order_id: Annotated[str, Path(min_length=1, max_length=20)],
    db: Annotated[Session, Depends(get_db)],
    client_id: Annotated[str, Depends(require_user_client_id)],
) -> OrderDetailResponse:
    return order_detail_service.get_my_order_detail(
        db=db,
        order_id=order_id,
        client_id=client_id,
    )


# 8번. 내 주문 취소
@router.post("/{order_id}/cancel", response_model=OrderCancelResponse)
def cancel_order(
    order_id: Annotated[str, Path(min_length=1, max_length=20)],
    client_id: Annotated[str, Depends(require_user_client_id)],
    sessions: Annotated[sessionmaker, Depends(get_rtr_session_factory)],
) -> OrderCancelResponse:
    return order_detail_service.cancel_my_order(sessions, client_id, order_id)

@router.get(
    "/{order_id}/pdf",
    response_class=Response,
    responses={
        200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}},
        404: {"description": "주문 없음"},
        409: {"description": "취소된 주문"},
    },
)
def download_order_pdf(
    order_id: Annotated[str, Path(min_length=1, max_length=20)],
    db: Annotated[Session, Depends(get_db)],
    client_id: Annotated[str, Depends(require_user_client_id)],
) -> Response:
    actual_order_id, pdf = order_detail_service.get_my_order_pdf(db, order_id, client_id)
    filename = quote(f"{actual_order_id}.pdf", safe="")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"; filename*=UTF-8\'\'{filename}',
            "Cache-Control": "private, no-store",
        },
    )