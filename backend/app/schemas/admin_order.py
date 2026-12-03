from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.schemas.order_detail import OrderLineResponse, OrderListItem, OrderStatus


class AdminOrderListItem(OrderListItem):
    client_id: str
    client_name: str
    short: bool


class LotPick(BaseModel):
    lot_id: str
    expire_date: date
    qty: int


class AdminOrderLine(OrderLineResponse):
    stock_qty: int
    short: bool
    short_qty: int
    picks: list[LotPick]


class AdminOrderDetail(BaseModel):
    order_id: str
    client_id: str
    client_name: str
    order_date: date
    status: OrderStatus
    total_amount: int
    lines: list[AdminOrderLine]


class ShippedLot(BaseModel):
    item_code: str
    kind_code: str
    lot_id: str
    qty: int


class ShipOrderResponse(BaseModel):
    order_id: str
    status: Literal["출고"]
    shipped_date: date
    picked: list[ShippedLot]