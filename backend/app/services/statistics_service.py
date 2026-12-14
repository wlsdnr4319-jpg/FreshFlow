import csv
import io
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Client,
    CustomerOrder,
    DailySales,
    InventoryLot,
    OrderLine,
    PriceContract,
    Product,
)
from app.schemas.sales import (
    ContractProfitResponse,
    ContractProfitRow,
    ContractProfitTotal,
    DiscardLossReportResponse,
    DiscardLossRow,
    DiscardLossTotal,
    OrderHistoryUploadResponse,
    SalesReportResponse,
    SalesReportRow,
    SalesReportTotal,
)
from app.services.inbound_service import (
    _csv_invalid_error,
    _parse_iso_date,
    _parse_positive_int,
    get_base_date,
)

REQUIRED_ORDER_HISTORY_COLUMNS = {
    "client_id",
    "order_date",
    "item_code",
    "kind_code",
    "qty",
    "unit_price",
}


def _round_rate(numerator: Decimal, denominator: Decimal) -> float | None:
    if denominator == 0:
        return None
    return float((numerator / denominator).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def _round_int(numerator: int, denominator: int) -> int | None:
    if denominator == 0:
        return None
    return int((Decimal(numerator) / Decimal(denominator)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _validate_date_range(db: Session, from_date: date, to_date: date) -> tuple[date, date]:
    base_date = get_base_date(db)
    if from_date > to_date:
        raise HTTPException(
            status_code=400,
            detail={"code": "BAD_DATE", "message": "시작일은 종료일보다 늦을 수 없습니다"},
        )
    return from_date, min(to_date, base_date)


def _next_order_seq(db: Session, order_date: date) -> int:
    prefix = f"ORD-{order_date.strftime('%Y%m%d')}-"
    max_order_id = db.scalar(
        select(func.max(CustomerOrder.order_id)).where(
            CustomerOrder.order_id.like(f"{prefix}%")
        )
    )
    if not max_order_id:
        return 1
    try:
        return int(max_order_id.rsplit("-", 1)[1]) + 1
    except (IndexError, ValueError):
        return 1


def get_sales_report(
    db: Session,
    from_date: date,
    to_date: date,
    category: str | None = None,
) -> SalesReportResponse:
    """Aggregate sales, revenue, discard, inbound quantity, and discard rate (#31)."""
    start_date, end_date = _validate_date_range(db, from_date, to_date)
    cat_filter = category.strip() if category and category.strip() else None

    daily_stmt = (
        select(
            DailySales.item_code,
            DailySales.kind_code,
            func.coalesce(func.sum(DailySales.sold_qty), 0).label("sold_qty"),
            func.coalesce(func.sum(DailySales.sales_amount), 0).label("sales_amount"),
            func.coalesce(func.sum(DailySales.discarded_qty), 0).label("discarded_qty"),
        )
        .join(
            Product,
            (DailySales.item_code == Product.item_code)
            & (DailySales.kind_code == Product.kind_code),
        )
        .where(DailySales.sales_date >= start_date, DailySales.sales_date <= end_date)
    )
    if cat_filter is not None:
        daily_stmt = daily_stmt.where(Product.category == cat_filter)
    daily_stmt = daily_stmt.group_by(DailySales.item_code, DailySales.kind_code)
    daily_map = {
        (row.item_code, row.kind_code): row for row in db.execute(daily_stmt).all()
    }

    lot_stmt = (
        select(
            InventoryLot.item_code,
            InventoryLot.kind_code,
            func.coalesce(func.sum(InventoryLot.in_qty), 0).label("in_qty"),
        )
        .join(
            Product,
            (InventoryLot.item_code == Product.item_code)
            & (InventoryLot.kind_code == Product.kind_code),
        )
        .where(
            InventoryLot.auction_date >= start_date,
            InventoryLot.auction_date <= end_date,
        )
    )
    if cat_filter is not None:
        lot_stmt = lot_stmt.where(Product.category == cat_filter)
    lot_stmt = lot_stmt.group_by(InventoryLot.item_code, InventoryLot.kind_code)
    lot_map = {
        (row.item_code, row.kind_code): int(row.in_qty or 0)
        for row in db.execute(lot_stmt).all()
    }

    products = {
        (p.item_code, p.kind_code): p
        for p in db.scalars(select(Product)).all()
    }

    rows: list[SalesReportRow] = []
    total_sold = 0
    total_sales_amount = 0
    total_discarded = 0
    total_in = 0

    for key in sorted(set(daily_map) | set(lot_map)):
        product = products[key]
        daily = daily_map.get(key)
        sold_qty = int(daily.sold_qty or 0) if daily is not None else 0
        sales_amount = int(daily.sales_amount or 0) if daily is not None else 0
        discarded_qty = int(daily.discarded_qty or 0) if daily is not None else 0
        in_qty = lot_map.get(key, 0)

        rows.append(
            SalesReportRow(
                item_code=product.item_code,
                kind_code=product.kind_code,
                item_name=product.item_name,
                kind_name=product.kind_name,
                category=product.category,
                sold_qty=sold_qty,
                sales_amount=sales_amount,
                discarded_qty=discarded_qty,
                in_qty=in_qty,
                discard_rate=_round_rate(Decimal(discarded_qty), Decimal(in_qty)),
            )
        )
        total_sold += sold_qty
        total_sales_amount += sales_amount
        total_discarded += discarded_qty
        total_in += in_qty

    return SalesReportResponse(
        rows=rows,
        total=SalesReportTotal(
            sold_qty=total_sold,
            sales_amount=total_sales_amount,
            discarded_qty=total_discarded,
            in_qty=total_in,
            discard_rate=_round_rate(Decimal(total_discarded), Decimal(total_in)),
        ),
    )


def get_discard_loss_report(
    db: Session,
    from_date: date,
    to_date: date,
    category: str | None = None,
) -> DiscardLossReportResponse:
    """Aggregate discard loss amounts by `discarded_date` (#32)."""
    start_date, end_date = _validate_date_range(db, from_date, to_date)
    cat_filter = category.strip() if category and category.strip() else None

    loss_expr = func.coalesce(
        func.sum(InventoryLot.discarded_qty * InventoryLot.in_price), 0
    ).label("loss_amount")

    stmt = (
        select(
            Product.item_code,
            Product.kind_code,
            Product.item_name,
            Product.kind_name,
            Product.category,
            func.coalesce(func.sum(InventoryLot.discarded_qty), 0).label("discarded_qty"),
            loss_expr,
        )
        .join(
            Product,
            (InventoryLot.item_code == Product.item_code)
            & (InventoryLot.kind_code == Product.kind_code),
        )
        .where(
            InventoryLot.discarded_date.is_not(None),
            InventoryLot.discarded_date >= start_date,
            InventoryLot.discarded_date <= end_date,
            InventoryLot.discarded_qty > 0,
        )
    )
    if cat_filter is not None:
        stmt = stmt.where(Product.category == cat_filter)

    stmt = stmt.group_by(
        Product.item_code,
        Product.kind_code,
        Product.item_name,
        Product.kind_name,
        Product.category,
    ).order_by(loss_expr.desc(), Product.item_code.asc(), Product.kind_code.asc())

    rows: list[DiscardLossRow] = []
    total_discarded = 0
    total_loss = 0
    for row in db.execute(stmt).all():
        d_qty = int(row.discarded_qty or 0)
        l_amt = int(row.loss_amount or 0)
        rows.append(
            DiscardLossRow(
                item_code=row.item_code,
                kind_code=row.kind_code,
                item_name=row.item_name,
                kind_name=row.kind_name,
                category=row.category,
                discarded_qty=d_qty,
                loss_amount=l_amt,
            )
        )
        total_discarded += d_qty
        total_loss += l_amt

    return DiscardLossReportResponse(
        rows=rows,
        total=DiscardLossTotal(
            discarded_qty=total_discarded,
            loss_amount=total_loss,
        ),
    )


def get_contract_profit_report(
    db: Session,
    from_date: date,
    to_date: date,
    category: str | None = None,
    client_id: str | None = None,
) -> ContractProfitResponse:
    """Compare average contract selling price vs average auction inbound price (#33)."""
    start_date, end_date = _validate_date_range(db, from_date, to_date)
    cat_filter = category.strip() if category and category.strip() else None
    client_filter = client_id.strip() if client_id and client_id.strip() else None

    shipped_stmt = (
        select(
            OrderLine.item_code,
            OrderLine.kind_code,
            func.coalesce(func.sum(OrderLine.qty), 0).label("shipped_qty"),
            func.coalesce(func.sum(OrderLine.amount), 0).label("shipped_amount"),
        )
        .join(CustomerOrder, OrderLine.order_id == CustomerOrder.order_id)
        .join(
            Product,
            (OrderLine.item_code == Product.item_code)
            & (OrderLine.kind_code == Product.kind_code),
        )
        .where(
            CustomerOrder.status == "출고",
            CustomerOrder.shipped_date >= start_date,
            CustomerOrder.shipped_date <= end_date,
        )
    )
    if client_filter is not None:
        shipped_stmt = shipped_stmt.where(CustomerOrder.client_id == client_filter)
    if cat_filter is not None:
        shipped_stmt = shipped_stmt.where(Product.category == cat_filter)
    shipped_stmt = shipped_stmt.group_by(OrderLine.item_code, OrderLine.kind_code)
    shipped_map = {
        (row.item_code, row.kind_code): (
            int(row.shipped_qty or 0),
            int(row.shipped_amount or 0),
        )
        for row in db.execute(shipped_stmt).all()
    }

    lot_stmt = (
        select(
            InventoryLot.item_code,
            InventoryLot.kind_code,
            func.coalesce(func.sum(InventoryLot.in_qty), 0).label("in_qty"),
            func.coalesce(func.sum(InventoryLot.total_amount), 0).label("in_amount"),
        )
        .join(
            Product,
            (InventoryLot.item_code == Product.item_code)
            & (InventoryLot.kind_code == Product.kind_code),
        )
        .where(
            InventoryLot.auction_date >= start_date,
            InventoryLot.auction_date <= end_date,
        )
    )
    if cat_filter is not None:
        lot_stmt = lot_stmt.where(Product.category == cat_filter)
    lot_stmt = lot_stmt.group_by(InventoryLot.item_code, InventoryLot.kind_code)
    lot_map = {
        (row.item_code, row.kind_code): (
            int(row.in_qty or 0),
            int(row.in_amount or 0),
        )
        for row in db.execute(lot_stmt).all()
    }

    products = {
        (p.item_code, p.kind_code): p
        for p in db.scalars(select(Product)).all()
    }

    keys = (
        sorted(shipped_map.keys())
        if client_filter is not None
        else sorted(set(shipped_map) | set(lot_map))
    )

    rows: list[ContractProfitRow] = []
    total_shipped_qty = 0
    total_shipped_amount = 0
    total_in_qty = 0
    total_in_amount = 0

    for key in keys:
        product = products[key]
        s_qty, s_amt = shipped_map.get(key, (0, 0))
        i_qty, i_amt = lot_map.get(key, (0, 0))

        avg_contract = _round_int(s_amt, s_qty)
        avg_in = _round_int(i_amt, i_qty)
        if s_qty == 0 or i_qty == 0 or i_amt == 0:
            margin_rate = None
        else:
            avg_c_dec = Decimal(s_amt) / Decimal(s_qty)
            avg_i_dec = Decimal(i_amt) / Decimal(i_qty)
            margin_rate = _round_rate(avg_c_dec - avg_i_dec, avg_i_dec)

        rows.append(
            ContractProfitRow(
                item_code=product.item_code,
                kind_code=product.kind_code,
                item_name=product.item_name,
                kind_name=product.kind_name,
                category=product.category,
                avg_contract_price=avg_contract,
                avg_in_price=avg_in,
                margin_rate=margin_rate,
            )
        )
        total_shipped_qty += s_qty
        total_shipped_amount += s_amt
        total_in_qty += i_qty
        total_in_amount += i_amt

    total_avg_contract = _round_int(total_shipped_amount, total_shipped_qty)
    total_avg_in = _round_int(total_in_amount, total_in_qty)
    if total_shipped_qty == 0 or total_in_qty == 0 or total_in_amount == 0:
        total_margin_rate = None
    else:
        total_c_dec = Decimal(total_shipped_amount) / Decimal(total_shipped_qty)
        total_i_dec = Decimal(total_in_amount) / Decimal(total_in_qty)
        total_margin_rate = _round_rate(total_c_dec - total_i_dec, total_i_dec)

    return ContractProfitResponse(
        rows=rows,
        total=ContractProfitTotal(
            avg_contract_price=total_avg_contract,
            avg_in_price=total_avg_in,
            margin_rate=total_margin_rate,
        ),
    )


def upload_order_history_csv(
    db: Session,
    content: bytes,
) -> OrderHistoryUploadResponse:
    """Import historical shipped orders from UTF-8 CSV without altering lots or daily_sales (#34)."""
    base_date = get_base_date(db)

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _csv_invalid_error(
            [{"row": 1, "message": "UTF-8 인코딩 CSV 파일만 업로드할 수 있습니다"}]
        ) from exc

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise _csv_invalid_error([{"row": 1, "message": "CSV 헤더가 비어 있습니다"}])

    reader.fieldnames = [name.strip() if name is not None else "" for name in reader.fieldnames]
    missing_cols = sorted(REQUIRED_ORDER_HISTORY_COLUMNS - set(reader.fieldnames))
    if missing_cols:
        raise _csv_invalid_error(
            [{"row": 1, "message": f"필수 컬럼이 없습니다: {', '.join(missing_cols)}"}]
        )

    clients = {c.client_id for c in db.scalars(select(Client)).all()}
    products = {
        (p.item_code, p.kind_code) for p in db.scalars(select(Product)).all()
    }
    contracts_by_client: dict[str, list[PriceContract]] = defaultdict(list)
    for contract in db.scalars(
        select(PriceContract).where(PriceContract.status == "확정")
    ).all():
        contracts_by_client[contract.client_id].append(contract)

    parsed_rows: list[tuple[str, date, str, str, int, int, str]] = []
    seen_keys: set[tuple[str, date, str, str]] = set()
    errors: list[dict[str, int | str]] = []

    for row_num, raw_row in enumerate(reader, start=2):
        if all(
            (val is None or (isinstance(val, str) and not val.strip()))
            for val in raw_row.values()
        ):
            continue

        client_id = (raw_row.get("client_id") or "").strip()
        order_date_str = (raw_row.get("order_date") or "").strip()
        item_code = (raw_row.get("item_code") or "").strip()
        kind_code = (raw_row.get("kind_code") or "").strip()
        qty_str = (raw_row.get("qty") or "").strip()
        unit_price_str = (raw_row.get("unit_price") or "").strip()

        row_has_error = False
        if client_id not in clients:
            errors.append(
                {"row": row_num, "message": f"없는 거래처 코드 ({client_id})"}
            )
            row_has_error = True

        order_date = _parse_iso_date(order_date_str)
        if order_date is None:
            errors.append(
                {"row": row_num, "message": "주문일 형식이 올바르지 않습니다 (YYYY-MM-DD)"}
            )
            row_has_error = True
        elif order_date > base_date:
            errors.append(
                {"row": row_num, "message": "주문일은 기준 날짜 이후일 수 없습니다"}
            )
            row_has_error = True

        if (item_code, kind_code) not in products:
            errors.append(
                {"row": row_num, "message": f"없는 품종 코드 ({item_code}/{kind_code})"}
            )
            row_has_error = True

        qty = _parse_positive_int(qty_str)
        if qty is None:
            errors.append(
                {"row": row_num, "message": "수량은 1 이상의 정수여야 합니다"}
            )
            row_has_error = True

        unit_price = _parse_positive_int(unit_price_str)
        if unit_price is None:
            errors.append(
                {"row": row_num, "message": "단가는 1 이상의 정수여야 합니다"}
            )
            row_has_error = True

        matched_contract_id: str | None = None
        if client_id in clients and order_date is not None:
            for contract in contracts_by_client.get(client_id, []):
                if contract.start_date <= order_date <= contract.end_date:
                    matched_contract_id = contract.contract_id
                    break
            if matched_contract_id is None:
                errors.append(
                    {
                        "row": row_num,
                        "message": f"해당 날짜({order_date})에 확정된 계약이 없습니다 ({client_id})",
                    }
                )
                row_has_error = True

        if not row_has_error:
            assert order_date is not None and qty is not None and unit_price is not None
            assert matched_contract_id is not None
            dup_key = (client_id, order_date, item_code, kind_code)
            if dup_key in seen_keys:
                errors.append(
                    {
                        "row": row_num,
                        "message": f"동일 주문 내 중복 품종입니다 ({client_id}, {order_date}, {item_code}/{kind_code})",
                    }
                )
            else:
                seen_keys.add(dup_key)
                parsed_rows.append(
                    (
                        client_id,
                        order_date,
                        item_code,
                        kind_code,
                        qty,
                        unit_price,
                        matched_contract_id,
                    )
                )

    if errors:
        raise _csv_invalid_error(errors)

    if not parsed_rows:
        raise _csv_invalid_error(
            [{"row": 1, "message": "저장할 과거 주문 데이터가 없습니다"}]
        )

    grouped: dict[tuple[str, date], list[tuple[str, str, int, int, str]]] = defaultdict(list)
    for client_id, order_date, item_code, kind_code, qty, unit_price, contract_id in parsed_rows:
        grouped[(client_id, order_date)].append(
            (item_code, kind_code, qty, unit_price, contract_id)
        )

    seq_by_date: dict[date, int] = {}
    order_ids: list[str] = []
    saved_lines = 0

    for (client_id, order_date) in sorted(grouped.keys(), key=lambda item: (item[1], item[0])):
        lines = grouped[(client_id, order_date)]
        if order_date not in seq_by_date:
            seq_by_date[order_date] = _next_order_seq(db, order_date)
        seq = seq_by_date[order_date]
        seq_by_date[order_date] = seq + 1

        order_id = f"ORD-{order_date.strftime('%Y%m%d')}-{seq:04d}"
        contract_id = lines[0][4]
        db.add(
            CustomerOrder(
                order_id=order_id,
                client_id=client_id,
                contract_id=contract_id,
                order_date=order_date,
                status="출고",
                shipped_date=order_date,
            )
        )
        for line_no, (item_code, kind_code, qty, unit_price, _cid) in enumerate(
            lines, start=1
        ):
            db.add(
                OrderLine(
                    order_id=order_id,
                    line_no=line_no,
                    item_code=item_code,
                    kind_code=kind_code,
                    qty=qty,
                    unit_price=unit_price,
                    amount=qty * unit_price,
                )
            )
            saved_lines += 1
        order_ids.append(order_id)

    db.commit()
    return OrderHistoryUploadResponse(
        saved=len(order_ids),
        saved_lines=saved_lines,
        order_ids=order_ids,
    )
