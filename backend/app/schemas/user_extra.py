from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

ItemRequestStatus = Literal["요청", "반영", "거절"]
Memo = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class OrderStatItem(BaseModel):
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    category: str
    order_count: int  # 이 품종이 들어간 주문 수
    total_qty: int
    total_amount: int
    last_date: date  # 기간 안에서 마지막으로 주문한 날
    last_qty: int  # 그날 주문 수량


class OrderStatMonth(BaseModel):
    month: str  # 'YYYY-MM'
    amount: int


class OrderStats(BaseModel):
    from_date: date
    to_date: date
    order_count: int  # 취소 제외 주문 수
    total_amount: int
    items: list[OrderStatItem]  # 금액 큰 순
    months: list[OrderStatMonth]  # 기간 안 월별 금액 (주문 있는 달만)


class RequestableItem(BaseModel):
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    category: str
    requested: bool  # 이미 처리 전 요청이 있음


class ItemRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_code: Annotated[str, StringConstraints(min_length=1, max_length=6)]
    kind_code: Annotated[str, StringConstraints(min_length=1, max_length=2)]
    memo: Memo | None = None


class ItemRequestOut(BaseModel):
    request_id: int
    client_id: str
    client_name: str
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    category: str
    memo: str | None
    status: ItemRequestStatus
    requested_at: datetime
    handled_at: datetime | None
    reply: str | None


class ItemRequestDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["반영", "거절"]
    reply: Memo | None = None
