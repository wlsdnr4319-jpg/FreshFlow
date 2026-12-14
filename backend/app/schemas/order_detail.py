from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

OrderStatus = Literal["접수", "출고", "취소"]

class OrderLineResponse(BaseModel):
    line_no : int
    item_code : str
    kind_code : str
    item_name : str
    kind_name : str
    qty : int 
    unit_price : int
    amount : int
    
class OrderDetailResponse(BaseModel):
    order_id : str
    contract_id : str
    order_date : date
    status : OrderStatus
    shipped_date : date|None
    total_amount : int
    lines : list[OrderLineResponse]
    
class OrderListItem(BaseModel):
    order_id: str
    order_date: date
    status: OrderStatus
    shipped_date: date | None
    total_amount: int
    line_count: int


# 4번. 거래처가 보내는 품종과 수량
class OrderItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_code: str = Field(min_length=1, max_length=6)
    kind_code: str = Field(min_length=1, max_length=2)
    qty: int = Field(strict=True, ge=1, le=2_147_483_647)


class OrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lines: list[OrderItemRequest] = Field(min_length=1, max_length=32_767)


class OrderCreateResponse(BaseModel):
    order_id: str
    contract_id: str
    order_date: date
    status: Literal["접수"]
    total_amount: int
    lines: list[OrderLineResponse]


# 8번. 취소 결과
class OrderCancelResponse(BaseModel):
    order_id: str
    status: Literal["취소"]