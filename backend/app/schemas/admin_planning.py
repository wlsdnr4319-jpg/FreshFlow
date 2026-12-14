from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field


AlertType = Literal["expiry", "stock", "price", "contract", "forecast"]


class ProductRef(BaseModel):
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str


class ExpiryAlert(ProductRef):
    type: Literal["expiry"] = "expiry"
    lot_id: str
    expire_date: date
    days_left: int
    current_qty: int


class StockAlert(ProductRef):
    type: Literal["stock"] = "stock"
    available_qty: int
    need_qty: int


class PriceAlert(ProductRef):
    type: Literal["price"] = "price"
    contract_id: str
    client_id: str
    client_name: str
    valid_from: date
    unit_price: int
    recent3_price: int
    margin_now: float


class DraftAlert(BaseModel):
    type: Literal["contract"] = "contract"
    contract_id: str
    client_id: str
    client_name: str
    start_date: date


class ForecastAlert(BaseModel):
    type: Literal["forecast"] = "forecast"
    client_id: str
    client_name: str
    record_days: int


Alert = Annotated[
    ExpiryAlert | StockAlert | PriceAlert | DraftAlert | ForecastAlert,
    Field(discriminator="type"),
]


class PriceAlertConfirm(BaseModel):
    contract_id: str = Field(min_length=1, max_length=20)
    item_code: str = Field(min_length=1, max_length=6)
    kind_code: str = Field(min_length=1, max_length=2)
    valid_from: date


class UnpredictableClient(BaseModel):
    client_id: str
    name: str
    record_days: int


class ItemSalesRow(BaseModel):
    item_code: str
    kind_code: str
    target_date: date
    pred_qty: float


class ClientSalesRow(ItemSalesRow):
    client_id: str


class SalesResponse(BaseModel):
    base_date: date | None
    unpredictable_clients: list[UnpredictableClient]
    rows: list[ClientSalesRow | ItemSalesRow]


class PriceForecastRow(ProductRef):
    today_price: int | None
    pred_price: int
    change_rate: float | None
    use_model: int
    volatile: int


class PricesResponse(BaseModel):
    base_date: date | None
    rows: list[PriceForecastRow]


class RecommendationRow(ProductRef):
    pred_qty: float
    available_qty: int
    safety_qty: int
    recommend_qty: int


class RecommendationsResponse(BaseModel):
    base_date: date | None
    cover_days: int
    safety_rate: float
    excluded_clients: list[str]
    rows: list[RecommendationRow]