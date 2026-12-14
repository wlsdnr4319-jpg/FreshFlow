"""Validate the master CSVs and optionally insert them in one transaction."""

import argparse
import csv
import re
import sys
from datetime import date
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
BACKEND_DIR = DATA_DIR.parent / "backend"
BATCH_SIZE = 1000
MYSQL_INT_MAX = 2_147_483_647
KEY_FIELDS = ("item_code", "kind_code")
PRODUCT_FIELDS = ("item_name", "kind_name", "market", "rank_code")
LIMITS = {
    "item_code": 6, "kind_code": 2, "item_name": 20, "kind_name": 30,
    "market": 10, "rank_code": 2, "category": 10,
}


class ImportValidationError(ValueError):
    pass


def csv_rows(path, required):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        try:
            fields = reader.fieldnames or []
            if len(set(fields)) != len(fields):
                raise ImportValidationError(f"{path.name}: 헤더에 중복 컬럼이 있습니다.")
            missing = set(required) - set(fields)
            if missing:
                raise ImportValidationError(f"{path.name}: 필수 헤더 누락: {', '.join(sorted(missing))}")
            for row in reader:
                location = f"{path.name}:{reader.line_num}"
                if None in row or any(value is None for value in row.values()):
                    raise ImportValidationError(f"{location}: 헤더와 데이터의 컬럼 수가 다릅니다.")
                for field in required:
                    value = row[field]
                    if not value.strip() or value != value.strip() or "\x00" in value:
                        raise ImportValidationError(f"{location}: {field} 값이 비어 있거나 공백·NUL을 포함합니다.")
                    if field in LIMITS and len(value) > LIMITS[field]:
                        raise ImportValidationError(f"{location}: {field} 길이가 {LIMITS[field]}자를 초과합니다.")
                yield location, row
        except (csv.Error, UnicodeDecodeError) as exc:
            raise ImportValidationError(f"{path.name}:{reader.line_num}: UTF-8 CSV 형식 오류") from exc


def bounded_integer(value, low, high, location, field):
    if not re.fullmatch(r"[0-9]+", value) or len(value) > len(str(high)):
        raise ImportValidationError(f"{location}: {field}는 {low}~{high} 범위의 정수여야 합니다.")
    number = int(value)
    if not low <= number <= high:
        raise ImportValidationError(f"{location}: {field}는 {low}~{high} 범위의 정수여야 합니다.")
    return number


def load_master(master_path, shelf_path):
    """Return validated Product and AuctionPrice insert rows."""
    shelf = {}
    for location, row in csv_rows(shelf_path, (*KEY_FIELDS, "item_name", "kind_name", "category", "shelf_days")):
        key = tuple(row[field] for field in KEY_FIELDS)
        if key in shelf:
            raise ImportValidationError(f"{location}: 소비기한 품종 키 중복 {key!r}")
        shelf[key] = (row, bounded_integer(row["shelf_days"], 4, 21, location, "shelf_days"))

    products = {}
    prices = {}
    for location, row in csv_rows(master_path, (*KEY_FIELDS, *PRODUCT_FIELDS, "date", "price")):
        key = tuple(row[field] for field in KEY_FIELDS)
        if key not in shelf:
            raise ImportValidationError(f"{location}: 소비기한 매핑 및 product 참조 없음 {key!r}")

        shelf_row, days = shelf[key]
        if any(row[field] != shelf_row[field] for field in ("item_name", "kind_name")):
            raise ImportValidationError(f"{location}: 두 CSV의 품목명 또는 품종명 불일치 {key!r}")
        product = {field: row[field] for field in (*KEY_FIELDS, *PRODUCT_FIELDS)}
        product.update(category=shelf_row["category"], shelf_days=days, unit="kg")
        if products.setdefault(key, product) != product:
            raise ImportValidationError(f"{location}: 같은 품종의 품목명·품종명·시장·등급 불일치 {key!r}")

        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", row["date"]):
                raise ValueError
            price_date = date.fromisoformat(row["date"])
            if price_date.year < 1000:
                raise ValueError
        except ValueError as exc:
            raise ImportValidationError(f"{location}: date는 MySQL DATE 범위의 YYYY-MM-DD여야 합니다.") from exc
        price_key = (*key, price_date)
        if price_key in prices:
            raise ImportValidationError(f"{location}: 경락가 키 중복 {price_key!r}")
        price = bounded_integer(row["price"], 1, MYSQL_INT_MAX, location, "price")
        prices[price_key] = dict(item_code=key[0], kind_code=key[1], price_date=price_date, price=price)

    missing = set(shelf) - set(products)
    if missing:
        raise ImportValidationError(f"{master_path.name}: 마스터에 없는 소비기한 키 {sorted(missing)!r}")
    if not products:
        raise ImportValidationError("적재할 품종과 경락가가 없습니다.")

    return list(products.values()), list(prices.values())


def insert_missing(db, table, rows, batch_size):
    from sqlalchemy import insert, select, tuple_

    key_columns = tuple(table.primary_key.columns)
    inserted = 0
    for start in range(0, len(rows), batch_size):
        batch = rows[start:start + batch_size]
        expected = {tuple(row[c.name] for c in key_columns): row for row in batch}
        query = select(table).where(tuple_(*key_columns).in_(list(expected))).with_for_update()
        for existing in db.execute(query).mappings():
            key = tuple(existing[c.name] for c in key_columns)
            candidate = expected.pop(key, None)
            if candidate is None or any(existing[field] != value for field, value in candidate.items()):
                raise ImportValidationError(f"{table.name}: 기존 DB 값과 CSV 값 충돌 {key!r}")
        if expected:
            db.execute(insert(table), list(expected.values()))
            inserted += len(expected)
    return inserted


def apply_master(session_factory, product_table, price_table, products, prices, batch_size=BATCH_SIZE):
    """Insert only missing rows, committing both tables together."""
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    with session_factory.begin() as db:
        product_count = insert_missing(db, product_table, products, batch_size)
        price_count = insert_missing(db, price_table, prices, batch_size)
    return product_count, price_count


def main():
    parser = argparse.ArgumentParser(description="FreshFlow 마스터 CSV 초기 적재")
    parser.add_argument("--apply", action="store_true", help="검증 후 설정된 MySQL에 실제 적용")
    args = parser.parse_args()
    try:
        products, prices = load_master(DATA_DIR / "마스터.csv", DATA_DIR / "품종_소비기한.csv")
        print(f"CSV 검증 완료: product {len(products):,}행, auction_price {len(prices):,}행")
        if not args.apply:
            return 0

        sys.path.insert(0, str(BACKEND_DIR))
        from sqlalchemy.exc import SQLAlchemyError
        from app.database import SessionLocal
        from app.models import AuctionPrice, Product

        try:
            product_count, price_count = apply_master(
                SessionLocal, Product.__table__, AuctionPrice.__table__, products, prices,
            )
        except SQLAlchemyError as exc:
            code = getattr(getattr(exc, "orig", None), "args", ())
            error_number = code[0] if code and isinstance(code[0], int) else "확인 불가"
            print(f"DB 작업 실패 (오류 코드: {error_number}). 저장 여부를 확인한 뒤 재시도하세요.", file=sys.stderr)
            return 1
        print(f"신규 저장: product {product_count:,}행, auction_price {price_count:,}행")
        print(f"동일 데이터 건너뜀: product {len(products)-product_count:,}행, auction_price {len(prices)-price_count:,}행")
        return 0
    except (ImportValidationError, OSError) as exc:
        print(f"적재 중단: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
