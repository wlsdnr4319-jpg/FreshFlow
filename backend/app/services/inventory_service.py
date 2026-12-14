from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import CustomerOrder, InventoryLot, OrderLine, Product
from app.schemas.inventory import InventoryLotDetail, InventorySummaryItem
from app.services.inbound_service import get_base_date

EXPIRING_DAYS_THRESHOLD = 2


def get_inventory_summary(
    db: Session,
    category: str | None = None,
    q: str | None = None,
) -> list[InventorySummaryItem]:
    """Return per-product inventory summary up to `setting.base_date`."""
    today = get_base_date(db)
    expiring_cutoff = today + timedelta(days=EXPIRING_DAYS_THRESHOLD)

    product_stmt = select(Product)
    if category is not None and category.strip():
        product_stmt = product_stmt.where(Product.category == category.strip())
    if q is not None and q.strip():
        keyword = q.strip()
        product_stmt = product_stmt.where(
            Product.item_name.contains(keyword) | Product.kind_name.contains(keyword)
        )
    product_stmt = product_stmt.order_by(
        Product.item_code.asc(), Product.kind_code.asc()
    )
    products = db.scalars(product_stmt).all()
    if not products:
        return []

    lot_rows = db.execute(
        select(
            InventoryLot.item_code,
            InventoryLot.kind_code,
            func.coalesce(func.sum(InventoryLot.current_qty), 0).label("stock_qty"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            InventoryLot.expire_date <= expiring_cutoff,
                            InventoryLot.current_qty,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("expiring_qty"),
            func.count(InventoryLot.lot_id).label("lot_count"),
            func.min(InventoryLot.expire_date).label("nearest_expire"),
        )
        .where(
            InventoryLot.auction_date <= today,
            InventoryLot.expire_date >= today,
            InventoryLot.current_qty > 0,
        )
        .group_by(InventoryLot.item_code, InventoryLot.kind_code)
    ).all()
    lot_by_product = {
        (row.item_code, row.kind_code): row for row in lot_rows
    }

    pending_rows = db.execute(
        select(
            OrderLine.item_code,
            OrderLine.kind_code,
            func.coalesce(func.sum(OrderLine.qty), 0).label("pending_qty"),
        )
        .join(CustomerOrder, OrderLine.order_id == CustomerOrder.order_id)
        .where(
            CustomerOrder.status == "접수",
            CustomerOrder.order_date <= today,
        )
        .group_by(OrderLine.item_code, OrderLine.kind_code)
    ).all()
    pending_by_product = {
        (row.item_code, row.kind_code): int(row.pending_qty or 0)
        for row in pending_rows
    }

    results: list[InventorySummaryItem] = []
    for product in products:
        key = (product.item_code, product.kind_code)
        lot_agg = lot_by_product.get(key)
        stock_qty = int(lot_agg.stock_qty or 0) if lot_agg is not None else 0
        expiring_qty = int(lot_agg.expiring_qty or 0) if lot_agg is not None else 0
        lot_count = int(lot_agg.lot_count or 0) if lot_agg is not None else 0
        nearest_expire = lot_agg.nearest_expire if lot_agg is not None else None
        pending_qty = pending_by_product.get(key, 0)
        available_qty = max(0, stock_qty - pending_qty)

        results.append(
            InventorySummaryItem(
                item_code=product.item_code,
                kind_code=product.kind_code,
                item_name=product.item_name,
                kind_name=product.kind_name,
                category=product.category,
                stock_qty=stock_qty,
                pending_qty=pending_qty,
                available_qty=available_qty,
                expiring_qty=expiring_qty,
                lot_count=lot_count,
                nearest_expire=nearest_expire,
            )
        )
    return results


def get_product_inventory_lots(
    db: Session,
    item_code: str,
    kind_code: str,
) -> list[InventoryLotDetail]:
    """Return unexpired, remaining lots for a product ordered by earliest expiry."""
    product = db.get(Product, (item_code, kind_code))
    if product is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "품종을 찾을 수 없습니다"},
        )

    today = get_base_date(db)
    lots = db.scalars(
        select(InventoryLot)
        .where(
            InventoryLot.item_code == item_code,
            InventoryLot.kind_code == kind_code,
            InventoryLot.auction_date <= today,
            InventoryLot.expire_date >= today,
            InventoryLot.current_qty > 0,
        )
        .order_by(
            InventoryLot.expire_date.asc(),
            InventoryLot.auction_date.asc(),
            InventoryLot.lot_id.asc(),
        )
    ).all()

    return [
        InventoryLotDetail(
            lot_id=lot.lot_id,
            auction_date=lot.auction_date,
            in_qty=lot.in_qty,
            expire_date=lot.expire_date,
            days_left=(lot.expire_date - today).days,
            current_qty=lot.current_qty,
            in_price=lot.in_price,
        )
        for lot in lots
    ]
