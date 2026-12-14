from datetime import date

from pydantic import BaseModel


class DashboardSummary(BaseModel):
    yesterday_sales: int
    yesterday_ship_count: int
    month_discard_loss: int
    month_discard_lots: int
    pending_orders: int
    short_orders: int
    expiring_lots: int


class DashboardSalesPoint(BaseModel):
    period: date
    key: str
    sold_qty: int
    sales_amount: int
    item_name: str | None = None
    kind_name: str | None = None


class DashboardClientSales(BaseModel):
    client_id: str
    name: str
    sales_amount: int


class DashboardResponse(BaseModel):
    summary: DashboardSummary
    sales: list[DashboardSalesPoint]
    clients: list[DashboardClientSales]
