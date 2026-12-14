from datetime import date

from pydantic import BaseModel, ConfigDict


class LotUploadError(BaseModel):
    row: int
    message: str


class LotUploadResponse(BaseModel):
    saved: int
    lot_ids: list[str]


class LotItem(BaseModel):
    lot_id: str
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    auction_date: date
    expire_date: date
    in_qty: int
    in_price: int
    current_qty: int
    discarded_qty: int
    discarded_date: date | None

    model_config = ConfigDict(from_attributes=True)


class LotExpireUpdateRequest(BaseModel):
    expire_date: date


class InventorySummaryItem(BaseModel):
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    category: str
    stock_qty: int
    pending_qty: int
    available_qty: int
    expiring_qty: int
    lot_count: int
    nearest_expire: date | None


class InventoryLotDetail(BaseModel):
    lot_id: str
    auction_date: date
    in_qty: int
    expire_date: date
    days_left: int
    current_qty: int
    in_price: int
