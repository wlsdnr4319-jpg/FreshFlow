from collections import Counter
from datetime import date

from fastapi import HTTPException
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.models import DailySales, InventoryLot


def discard_expired_lots(db: Session, target_date: date) -> tuple[int, int]:
    """Return the new lot count and quantity within the caller's transaction.

    The caller must hold the singleton setting row lock before invoking this.
    """
    lots = db.scalars(
        select(InventoryLot)
        .where(
            InventoryLot.auction_date <= target_date,
            InventoryLot.expire_date < target_date,
            InventoryLot.current_qty > 0,
        )
        .order_by(
            InventoryLot.item_code, InventoryLot.kind_code, InventoryLot.expire_date,
            InventoryLot.auction_date, InventoryLot.lot_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    if not lots:
        return 0, 0

    quantities: Counter[tuple[str, str]] = Counter()
    for lot in lots:
        if (lot.discarded_qty or lot.discarded_date is not None) and lot.discarded_date != target_date:
            raise HTTPException(409, detail={
                "code": "LOT_STATE",
                "message": "기존 폐기일을 보존해야 하는 로트에 잔량이 남아 있습니다",
            })
        quantities[lot.item_code, lot.kind_code] += lot.current_qty
        lot.discarded_qty += lot.current_qty
        lot.current_qty = 0
        lot.discarded_date = target_date
    db.flush()

    stocks = {
        (item_code, kind_code): quantity
        for item_code, kind_code, quantity in db.execute(
            select(InventoryLot.item_code, InventoryLot.kind_code, func.sum(InventoryLot.current_qty))
            .where(
                tuple_(InventoryLot.item_code, InventoryLot.kind_code).in_(sorted(quantities)),
                InventoryLot.auction_date <= target_date,
                InventoryLot.expire_date >= target_date,
                InventoryLot.current_qty > 0,
            )
            .group_by(InventoryLot.item_code, InventoryLot.kind_code)
        )
    }
    for key, quantity in sorted(quantities.items()):
        daily = db.get(DailySales, (*key, target_date), with_for_update=True, populate_existing=True)
        stock = int(stocks.get(key, 0))
        if daily is None:
            db.add(DailySales(item_code=key[0], kind_code=key[1], sales_date=target_date,
                              sold_qty=0, sales_amount=0, discarded_qty=quantity, end_stock_qty=stock))
        else:
            daily.discarded_qty += quantity
            daily.end_stock_qty = stock

    return len(lots), sum(quantities.values())
