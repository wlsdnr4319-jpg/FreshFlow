import csv
import io
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import DailySales, InventoryLot, Product, Setting
from app.schemas.inventory import (
    LotExpireUpdateRequest,
    LotItem,
    LotUploadResponse,
)

REQUIRED_LOT_CSV_COLUMNS = {
    "item_code",
    "kind_code",
    "auction_date",
    "in_qty",
    "in_price",
}


def get_base_date(db: Session) -> date:
    """Return the configured business base date (`setting.base_date`)."""
    base_date = db.scalar(select(Setting.base_date).where(Setting.id == 1))
    if base_date is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "SETTING_UNAVAILABLE",
                "message": "기준 날짜가 설정되지 않았습니다",
            },
        )
    return base_date


def _parse_positive_int(raw: str) -> int | None:
    """Parse strictly base-10 positive integer text (>= 1)."""
    value = raw.strip()
    if not value or not (value.isascii() and value.isdigit()):
        return None
    parsed = int(value)
    return parsed if parsed >= 1 else None


def _parse_iso_date(raw: str) -> date | None:
    """Parse strict YYYY-MM-DD calendar date."""
    value = raw.strip()
    if len(value) != 10 or value[4] != "-" or value[7] != "-":
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _next_lot_seq(db: Session, auction_date: date) -> int:
    """Return the next sequential 6-digit lot number for `auction_date`."""
    prefix = f"LOT-{auction_date.strftime('%Y%m%d')}-"
    max_lot_id = db.scalar(
        select(func.max(InventoryLot.lot_id)).where(
            InventoryLot.lot_id.like(f"{prefix}%")
        )
    )
    if not max_lot_id:
        return 1
    try:
        return int(max_lot_id.rsplit("-", 1)[1]) + 1
    except (IndexError, ValueError):
        return 1


def _recompute_daily_sales_end_stock(
    db: Session,
    item_code: str,
    kind_code: str,
    target_date: date,
) -> None:
    """Recompute `daily_sales.end_stock_qty` from valid unexpired lots on `target_date`."""
    stock_sum = db.scalar(
        select(func.coalesce(func.sum(InventoryLot.current_qty), 0)).where(
            InventoryLot.item_code == item_code,
            InventoryLot.kind_code == kind_code,
            InventoryLot.auction_date <= target_date,
            InventoryLot.expire_date >= target_date,
        )
    )
    end_stock_qty = int(stock_sum or 0)

    daily = db.get(DailySales, (item_code, kind_code, target_date))
    if daily is None:
        db.add(
            DailySales(
                item_code=item_code,
                kind_code=kind_code,
                sales_date=target_date,
                sold_qty=0,
                sales_amount=0,
                discarded_qty=0,
                end_stock_qty=end_stock_qty,
            )
        )
    else:
        daily.end_stock_qty = end_stock_qty


def _csv_invalid_error(errors: list[dict[str, int | str]]) -> HTTPException:
    return HTTPException(
        status_code=400,
        detail={
            "code": "CSV_INVALID",
            "message": "CSV에 오류가 있습니다",
            "errors": errors,
        },
    )


def _to_lot_item(lot: InventoryLot, product: Product) -> LotItem:
    return LotItem(
        lot_id=lot.lot_id,
        item_code=lot.item_code,
        kind_code=lot.kind_code,
        item_name=product.item_name,
        kind_name=product.kind_name,
        auction_date=lot.auction_date,
        expire_date=lot.expire_date,
        in_qty=lot.in_qty,
        in_price=lot.in_price,
        current_qty=lot.current_qty,
        discarded_qty=lot.discarded_qty,
        discarded_date=lot.discarded_date,
    )


def upload_lots_csv(db: Session, content: bytes) -> LotUploadResponse:
    """Validate and atomically import auction inbound lots from a UTF-8 CSV file."""
    base_date = get_base_date(db)

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _csv_invalid_error(
            [{"row": 1, "message": "UTF-8 인코딩 CSV 파일만 업로드할 수 있습니다"}]
        ) from exc

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise _csv_invalid_error(
            [{"row": 1, "message": "CSV 헤더가 비어 있습니다"}]
        )

    reader.fieldnames = [name.strip() if name is not None else "" for name in reader.fieldnames]
    missing_cols = sorted(REQUIRED_LOT_CSV_COLUMNS - set(reader.fieldnames))
    if missing_cols:
        raise _csv_invalid_error(
            [{"row": 1, "message": f"필수 컬럼이 없습니다: {', '.join(missing_cols)}"}]
        )

    products: dict[tuple[str, str], Product] = {
        (p.item_code, p.kind_code): p
        for p in db.scalars(select(Product)).all()
    }

    parsed_rows: list[tuple[Product, date, int, int]] = []
    errors: list[dict[str, int | str]] = []

    for row_num, raw_row in enumerate(reader, start=2):
        # Skip completely blank lines in the CSV file.
        if all(
            (val is None or (isinstance(val, str) and not val.strip()))
            for val in raw_row.values()
        ):
            continue

        item_code = (raw_row.get("item_code") or "").strip()
        kind_code = (raw_row.get("kind_code") or "").strip()
        auction_date_str = (raw_row.get("auction_date") or "").strip()
        in_qty_str = (raw_row.get("in_qty") or "").strip()
        in_price_str = (raw_row.get("in_price") or "").strip()

        row_has_error = False
        product = products.get((item_code, kind_code))
        if product is None:
            errors.append(
                {"row": row_num, "message": f"없는 품종 코드 ({item_code}/{kind_code})"}
            )
            row_has_error = True

        auction_date = _parse_iso_date(auction_date_str)
        if auction_date is None:
            errors.append(
                {"row": row_num, "message": "경매일 형식이 올바르지 않습니다 (YYYY-MM-DD)"}
            )
            row_has_error = True
        elif auction_date > base_date:
            errors.append(
                {"row": row_num, "message": "경매일은 기준 날짜 이후일 수 없습니다"}
            )
            row_has_error = True

        in_qty = _parse_positive_int(in_qty_str)
        if in_qty is None:
            errors.append(
                {"row": row_num, "message": "입고 수량은 1 이상의 정수여야 합니다"}
            )
            row_has_error = True

        in_price = _parse_positive_int(in_price_str)
        if in_price is None:
            errors.append(
                {"row": row_num, "message": "낙찰가는 1 이상의 정수여야 합니다"}
            )
            row_has_error = True

        if not row_has_error:
            assert product is not None and auction_date is not None
            assert in_qty is not None and in_price is not None
            parsed_rows.append((product, auction_date, in_qty, in_price))

    if errors:
        raise _csv_invalid_error(errors)

    if not parsed_rows:
        raise _csv_invalid_error(
            [{"row": 1, "message": "저장할 입고 데이터가 없습니다"}]
        )

    seq_by_date: dict[date, int] = {}
    lot_ids: list[str] = []
    affected_keys: set[tuple[str, str, date]] = set()

    for product, auction_date, in_qty, in_price in parsed_rows:
        if auction_date not in seq_by_date:
            seq_by_date[auction_date] = _next_lot_seq(db, auction_date)
        seq = seq_by_date[auction_date]
        seq_by_date[auction_date] = seq + 1

        lot_id = f"LOT-{auction_date.strftime('%Y%m%d')}-{seq:06d}"
        expire_date = auction_date + timedelta(days=int(product.shelf_days))
        db.add(
            InventoryLot(
                lot_id=lot_id,
                item_code=product.item_code,
                kind_code=product.kind_code,
                auction_date=auction_date,
                expire_date=expire_date,
                in_qty=in_qty,
                in_price=in_price,
                total_amount=in_qty * in_price,
                current_qty=in_qty,
                discarded_qty=0,
                discarded_date=None,
            )
        )
        lot_ids.append(lot_id)
        affected_keys.add((product.item_code, product.kind_code, auction_date))

    db.flush()
    for item_code, kind_code, target_date in sorted(affected_keys):
        _recompute_daily_sales_end_stock(db, item_code, kind_code, target_date)

    db.commit()
    return LotUploadResponse(saved=len(lot_ids), lot_ids=lot_ids)


def list_lots(
    db: Session,
    item_code: str | None = None,
    kind_code: str | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    remaining: bool = False,
    discarded: bool = False,
) -> list[LotItem]:
    """List inbound lots up to `setting.base_date` with optional filters.

    discarded=True: 폐기된 건만, 기간은 경매일이 아니라 폐기일 기준.
    """
    base_date = get_base_date(db)
    resolved_to = to_date or base_date
    resolved_from = from_date or (resolved_to - timedelta(days=29))

    if resolved_from > resolved_to:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "BAD_DATE",
                "message": "시작일은 종료일보다 늦을 수 없습니다",
            },
        )

    effective_to = min(resolved_to, base_date)

    stmt = (
        select(InventoryLot, Product)
        .join(
            Product,
            (InventoryLot.item_code == Product.item_code)
            & (InventoryLot.kind_code == Product.kind_code),
        )
    )
    period_col = InventoryLot.discarded_date if discarded else InventoryLot.auction_date
    stmt = stmt.where(period_col >= resolved_from, period_col <= effective_to)
    if discarded:
        stmt = stmt.where(InventoryLot.discarded_qty > 0)

    if item_code is not None and item_code.strip():
        stmt = stmt.where(InventoryLot.item_code == item_code.strip())
    if kind_code is not None and kind_code.strip():
        stmt = stmt.where(InventoryLot.kind_code == kind_code.strip())
    if remaining:
        stmt = stmt.where(InventoryLot.current_qty > 0)

    stmt = stmt.order_by(period_col.desc(), InventoryLot.lot_id.desc())
    rows = db.execute(stmt).all()
    return [_to_lot_item(lot, product) for lot, product in rows]


def update_lot_expire_date(
    db: Session,
    lot_id: str,
    request: LotExpireUpdateRequest,
) -> LotItem:
    """Update `expire_date` of a non-discarded inbound lot visible on or before `base_date`."""
    base_date = get_base_date(db)
    row = db.execute(
        select(InventoryLot, Product)
        .join(
            Product,
            (InventoryLot.item_code == Product.item_code)
            & (InventoryLot.kind_code == Product.kind_code),
        )
        .where(
            InventoryLot.lot_id == lot_id,
            InventoryLot.auction_date <= base_date,
        )
    ).one_or_none()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "입고 건을 찾을 수 없습니다"},
        )

    lot, product = row
    if lot.discarded_qty > 0 or lot.discarded_date is not None:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "BAD_DATE",
                "message": "이미 폐기된 입고 건은 소비기한을 수정할 수 없습니다",
            },
        )

    if request.expire_date < lot.auction_date:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "BAD_DATE",
                "message": "소비기한은 경매일보다 앞설 수 없습니다",
            },
        )

    lot.expire_date = request.expire_date
    db.commit()
    db.refresh(lot)
    return _to_lot_item(lot, product)
