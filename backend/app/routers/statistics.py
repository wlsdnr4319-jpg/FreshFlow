from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.inbound import require_admin
from app.schemas.sales import (
    ContractProfitResponse,
    DiscardLossReportResponse,
    OrderHistoryUploadResponse,
    SalesReportResponse,
)
from app.services import statistics_service

router = APIRouter(
    prefix="/api/admin",
    tags=["admin-statistics"],
    dependencies=[Depends(require_admin)],
)


@router.get("/reports/sales", response_model=SalesReportResponse)
def get_sales_report(
    db: Annotated[Session, Depends(get_db)],
    from_date: Annotated[date, Query(alias="from")],
    to_date: Annotated[date, Query(alias="to")],
    category: str | None = None,
) -> SalesReportResponse:
    return statistics_service.get_sales_report(db, from_date, to_date, category=category)


@router.get("/reports/discard-loss", response_model=DiscardLossReportResponse)
def get_discard_loss_report(
    db: Annotated[Session, Depends(get_db)],
    from_date: Annotated[date, Query(alias="from")],
    to_date: Annotated[date, Query(alias="to")],
    category: str | None = None,
) -> DiscardLossReportResponse:
    return statistics_service.get_discard_loss_report(
        db, from_date, to_date, category=category
    )


@router.get("/reports/contract-profit", response_model=ContractProfitResponse)
def get_contract_profit_report(
    db: Annotated[Session, Depends(get_db)],
    from_date: Annotated[date, Query(alias="from")],
    to_date: Annotated[date, Query(alias="to")],
    category: str | None = None,
    client_id: str | None = None,
) -> ContractProfitResponse:
    return statistics_service.get_contract_profit_report(
        db, from_date, to_date, category=category, client_id=client_id
    )


@router.post(
    "/order-history/upload",
    status_code=201,
    response_model=OrderHistoryUploadResponse,
)
async def upload_order_history(
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
) -> OrderHistoryUploadResponse:
    content = await file.read()
    return statistics_service.upload_order_history_csv(db, content)
