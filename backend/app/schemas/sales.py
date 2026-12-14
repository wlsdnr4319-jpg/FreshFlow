from pydantic import BaseModel


class SalesReportRow(BaseModel):
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    category: str
    sold_qty: int
    sales_amount: int
    discarded_qty: int
    in_qty: int
    discard_rate: float | None


class SalesReportTotal(BaseModel):
    sold_qty: int
    sales_amount: int
    discarded_qty: int
    in_qty: int
    discard_rate: float | None


class SalesReportResponse(BaseModel):
    rows: list[SalesReportRow]
    total: SalesReportTotal


class DiscardLossRow(BaseModel):
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    category: str
    discarded_qty: int
    loss_amount: int


class DiscardLossTotal(BaseModel):
    discarded_qty: int
    loss_amount: int


class DiscardLossReportResponse(BaseModel):
    rows: list[DiscardLossRow]
    total: DiscardLossTotal


class ContractProfitRow(BaseModel):
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    category: str
    avg_contract_price: int | None
    avg_in_price: int | None
    margin_rate: float | None


class ContractProfitTotal(BaseModel):
    avg_contract_price: int | None
    avg_in_price: int | None
    margin_rate: float | None


class ContractProfitResponse(BaseModel):
    rows: list[ContractProfitRow]
    total: ContractProfitTotal


class OrderHistoryUploadResponse(BaseModel):
    saved: int
    saved_lines: int
    order_ids: list[str]
