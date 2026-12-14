from datetime import date

from pydantic import BaseModel, ConfigDict


class ProductItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    category: str
    unit: str
    shelf_days: int


class AuctionPriceItem(BaseModel):
    price_date: date
    price: int


class PriceHistory(BaseModel):
    item_code: str
    kind_code: str
    market: str
    p7: int | None
    p3: int | None
    prices: list[AuctionPriceItem]
