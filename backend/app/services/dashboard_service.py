from collections import defaultdict
from datetime import date, timedelta
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Client, CustomerOrder, DailySales, InventoryLot, OrderLine, Product
from app.schemas.dashboard import (
    DashboardClientSales,
    DashboardResponse,
    DashboardSalesPoint,
    DashboardSummary,
)
from app.services.inbound_service import get_base_date
from app.services.inventory_service import EXPIRING_DAYS_THRESHOLD


def _build_summary(db: Session, today: date) -> DashboardSummary:
    yesterday = today - timedelta(days=1)

    yesterday_sales = int(
        db.scalar(
            select(func.coalesce(func.sum(OrderLine.amount), 0))
            .join(CustomerOrder, OrderLine.order_id == CustomerOrder.order_id)
            .where(
                CustomerOrder.status == "출고",
                CustomerOrder.shipped_date == yesterday,
            )
        )
        or 0
    )
    yesterday_ship_count = int(
        db.scalar(
            select(func.count(CustomerOrder.order_id)).where(
                CustomerOrder.status == "출고",
                CustomerOrder.shipped_date == yesterday,
            )
        )
        or 0
    )

    month_start = today.replace(day=1)
    discard_row = db.execute(
        select(
            func.coalesce(
                func.sum(InventoryLot.discarded_qty * InventoryLot.in_price), 0
            ).label("loss"),
            func.count(InventoryLot.lot_id).label("lots"),
        ).where(
            InventoryLot.discarded_date.is_not(None),
            InventoryLot.discarded_date >= month_start,
            InventoryLot.discarded_date <= today,
            InventoryLot.discarded_qty > 0,
        )
    ).one()
    month_discard_loss = int(discard_row.loss or 0)
    month_discard_lots = int(discard_row.lots or 0)

    pending_order_ids = db.scalars(
        select(CustomerOrder.order_id).where(
            CustomerOrder.status == "접수",
            CustomerOrder.order_date <= today,
        )
    ).all()
    pending_orders = len(pending_order_ids)

    short_orders = 0
    if pending_order_ids:
        stock_rows = db.execute(
            select(
                InventoryLot.item_code,
                InventoryLot.kind_code,
                func.coalesce(func.sum(InventoryLot.current_qty), 0).label("stock_qty"),
            )
            .where(
                InventoryLot.auction_date <= today,
                InventoryLot.expire_date >= today,
                InventoryLot.current_qty > 0,
            )
            .group_by(InventoryLot.item_code, InventoryLot.kind_code)
        ).all()
        stock_map = {
            (r.item_code, r.kind_code): int(r.stock_qty or 0) for r in stock_rows
        }

        pending_lines = db.execute(
            select(
                OrderLine.order_id,
                OrderLine.item_code,
                OrderLine.kind_code,
                OrderLine.qty,
            ).where(OrderLine.order_id.in_(pending_order_ids))
        ).all()
        short_order_id_set = {
            line.order_id
            for line in pending_lines
            if int(line.qty) > stock_map.get((line.item_code, line.kind_code), 0)
        }
        short_orders = len(short_order_id_set)

    expiring_cutoff = today + timedelta(days=EXPIRING_DAYS_THRESHOLD)
    expiring_lots = int(
        db.scalar(
            select(func.count(InventoryLot.lot_id)).where(
                InventoryLot.auction_date <= today,
                InventoryLot.expire_date >= today,
                InventoryLot.expire_date <= expiring_cutoff,
                InventoryLot.current_qty > 0,
            )
        )
        or 0
    )

    return DashboardSummary(
        yesterday_sales=yesterday_sales,
        yesterday_ship_count=yesterday_ship_count,
        month_discard_loss=month_discard_loss,
        month_discard_lots=month_discard_lots,
        pending_orders=pending_orders,
        short_orders=short_orders,
        expiring_lots=expiring_lots,
    )


def get_dashboard(
    db: Session,
    from_date: date | None = None,
    to_date: date | None = None,
    unit: Literal["week", "month"] = "week",
    group: Literal["category", "item", "client"] = "category",
) -> DashboardResponse:
    """Return admin dashboard summary cards, periodic sales, and per-client sales (#40)."""
    today = get_base_date(db)
    resolved_to = to_date or today
    resolved_from = from_date or (resolved_to - timedelta(days=29))

    if resolved_from > resolved_to:
        raise HTTPException(
            status_code=400,
            detail={"code": "BAD_DATE", "message": "시작일은 종료일보다 늦을 수 없습니다"},
        )
    effective_to = min(resolved_to, today)

    summary = _build_summary(db, today)

    buckets: dict[tuple[date, str], list[int]] = defaultdict(lambda: [0, 0])
    item_labels: dict[str, tuple[str, str]] = {}

    if group == "client":
        shipped_rows = db.execute(
            select(
                CustomerOrder.shipped_date,
                Client.client_id,
                OrderLine.qty,
                OrderLine.amount,
            )
            .join(Client, Client.client_id == CustomerOrder.client_id)
            .join(OrderLine, OrderLine.order_id == CustomerOrder.order_id)
            .where(
                CustomerOrder.status == "출고",
                CustomerOrder.shipped_date >= resolved_from,
                CustomerOrder.shipped_date <= effective_to,
            )
        ).all()
        for shipped_date, client_id, qty, amount in shipped_rows:
            if unit == "week":
                period = shipped_date - timedelta(days=shipped_date.weekday())
            else:
                period = shipped_date.replace(day=1)
            buckets[(period, client_id)][0] += int(qty)
            buckets[(period, client_id)][1] += int(amount)
    else:
        daily_rows = db.execute(
            select(DailySales, Product)
            .join(
                Product,
                (DailySales.item_code == Product.item_code)
                & (DailySales.kind_code == Product.kind_code),
            )
            .where(
                DailySales.sales_date >= resolved_from,
                DailySales.sales_date <= effective_to,
            )
        ).all()

        for daily, product in daily_rows:
            if unit == "week":
                period = daily.sales_date - timedelta(days=daily.sales_date.weekday())
            else:
                period = daily.sales_date.replace(day=1)

            if group == "category":
                key = product.category
            else:
                key = f"{product.item_code}-{product.kind_code}"
                item_labels[key] = (product.item_name, product.kind_name)

            buckets[(period, key)][0] += int(daily.sold_qty)
            buckets[(period, key)][1] += int(daily.sales_amount)

    sales: list[DashboardSalesPoint] = []
    for (period, key) in sorted(buckets.keys()):
        sold_qty, sales_amount = buckets[(period, key)]
        if sold_qty == 0 and sales_amount == 0:
            continue
        item_name, kind_name = (
            item_labels[key] if group == "item" else (None, None)
        )
        sales.append(
            DashboardSalesPoint(
                period=period,
                key=key,
                sold_qty=sold_qty,
                sales_amount=sales_amount,
                item_name=item_name,
                kind_name=kind_name,
            )
        )

    client_sales_expr = func.coalesce(func.sum(OrderLine.amount), 0).label(
        "sales_amount"
    )
    client_rows = db.execute(
        select(
            Client.client_id,
            Client.name,
            client_sales_expr,
        )
        .join(CustomerOrder, CustomerOrder.client_id == Client.client_id)
        .join(OrderLine, OrderLine.order_id == CustomerOrder.order_id)
        .where(
            CustomerOrder.status == "출고",
            CustomerOrder.shipped_date >= resolved_from,
            CustomerOrder.shipped_date <= effective_to,
        )
        .group_by(Client.client_id, Client.name)
        .order_by(client_sales_expr.desc(), Client.client_id.asc())
    ).all()

    clients = [
        DashboardClientSales(
            client_id=row.client_id,
            name=row.name,
            sales_amount=int(row.sales_amount or 0),
        )
        for row in client_rows
    ]

    return DashboardResponse(summary=summary, sales=sales, clients=clients)
