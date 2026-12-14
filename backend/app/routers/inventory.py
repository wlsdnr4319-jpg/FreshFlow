from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.inbound import require_admin
from app.schemas.inventory import InventoryLotDetail, InventorySummaryItem
from app.services import inventory_service

router = APIRouter(
    prefix="/api/admin/inventory",
    tags=["admin-inventory"],
    dependencies=[Depends(require_admin)],
)


@router.get("", response_model=list[InventorySummaryItem])
def get_inventory_summary(
    db: Annotated[Session, Depends(get_db)],
    category: str | None = None,
    q: str | None = None,
) -> list[InventorySummaryItem]:
    return inventory_service.get_inventory_summary(db, category=category, q=q)


@router.get("/{item_code}/{kind_code}", response_model=list[InventoryLotDetail])
def get_product_inventory_lots(
    item_code: str,
    kind_code: str,
    db: Annotated[Session, Depends(get_db)],
) -> list[InventoryLotDetail]:
    return inventory_service.get_product_inventory_lots(db, item_code, kind_code)
