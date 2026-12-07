import argparse
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

# 기존 주문 적재기가 backend 경로를 등록합니다.
from import_order_data import (
    ROOT, batches, check_lengths, iso_date, missing_rows, put_unique, require,
)
from 마스터_적재 import bounded_integer, csv_rows

from sqlalchemy import BigInteger, create_engine, insert, select
from sqlalchemy.exc import SQLAlchemyError

from app.database import DATABASE_URL
from app.models import Client, DailySales, InventoryLot, Product
from app.models.price_forecast import PriceForecast
from app.models.sales_forecast import SalesForecast


SOURCE_DIRS = {
    "produce_dev": ROOT / "data",
    "produce_demo_1210": ROOT / "data_demo",
}


def parse_value(column, value, location):
    kind = column.type.python_type

    if kind is date:
        return iso_date(value)

    if kind is int:
        upper = 2**63 - 1 if isinstance(column.type, BigInteger) else 2**31 - 1
        if column.name in {"use_model", "volatile"}:
            upper = 1
        lower = 1 if column.name in {"in_qty", "in_price", "pred_price"} else 0
        return bounded_integer(value, lower, upper, location, column.name)

    if kind is Decimal:
        number = Decimal(value)
        scale = column.type.scale
        limit = 10 ** (column.type.precision - scale)
        require(
            number.is_finite() and 0 <= number < limit and number == round(number, scale),
            f"{location}: {column.name}의 범위 또는 소수 자리 오류",
        )
        return number

    return value


def load_csv(file, table):
    sources = {col.name: col.name for col in table.columns}
    if table is DailySales.__table__:
        sources["sales_date"] = "date"

    defaults = {"discarded_date": None, "volatile": 0}
    required = [source for name, source in sources.items() if name not in defaults]
    rows = {}

    for location, raw in csv_rows(file, required):
        try:
            row = {}
            for col in table.columns:
                value = raw.get(sources[col.name], "")
                row[col.name] = (
                    defaults[col.name] if value == "" and col.name in defaults
                    else parse_value(col, value, location)
                )

            if table is InventoryLot.__table__:
                require(
                    row["current_qty"] + row["discarded_qty"] <= row["in_qty"],
                    "잔량과 폐기량의 합이 입고량을 초과합니다",
                )
                require(
                    row["discarded_qty"] == 0 or row["discarded_date"] is not None,
                    "폐기량이 있으면 폐기일이 필요합니다",
                )
                require(
                    row["total_amount"] == row["in_qty"] * row["in_price"],
                    "입고금액이 수량 × 단가와 일치하지 않습니다",
                )

            key = tuple(row[col.name] for col in table.primary_key.columns)
            put_unique(rows, key, row, location)
        except (ValueError, InvalidOperation) as exc:
            raise ValueError(f"{location}: {exc}") from None

    require(bool(rows), f"{file.name}: 데이터가 비어 있습니다")
    check_lengths(table, rows.values())
    return list(rows.values())


def main():
    parser = argparse.ArgumentParser(description="입고·판매 집계·예측 CSV 적재")
    parser.add_argument("--db", choices=SOURCE_DIRS, default="produce_dev")
    parser.add_argument("--inventory-sales", action="store_true")
    parser.add_argument("--sales-forecast", type=Path)
    parser.add_argument("--price-forecast", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    jobs = []
    if args.inventory_sales or not (args.sales_forecast or args.price_forecast):
        if args.db == "produce_demo_1210":
            # CSV 의 남은 재고는 12-10 값이라 시작일(11-16) 시연 DB 와 맞지 않는다
            parser.error("시연 DB 의 입고·일별 집계는 dev_db/build_demo_db.py 가 시작일 시점으로 넣습니다. "
                         "예측 CSV 만 넣으려면 --sales-forecast / --price-forecast 를 쓰세요")
        source = SOURCE_DIRS[args.db]
        jobs.extend([
            (InventoryLot.__table__, source / "입고_로트.csv"),
            (DailySales.__table__, source / "일별_판매폐기.csv"),
        ])
    if args.sales_forecast:
        jobs.append((SalesForecast.__table__, args.sales_forecast))
    if args.price_forecast:
        jobs.append((PriceForecast.__table__, args.price_forecast))

    try:
        loaded = [(table, load_csv(file, table)) for table, file in jobs]
        engine = create_engine(DATABASE_URL.set(database=args.db), hide_parameters=True)

        with engine.begin() as db:
            if not args.apply:
                db.exec_driver_sql("START TRANSACTION READ ONLY")

            product_keys = {
                tuple(row) for row in db.execute(select(Product.item_code, Product.kind_code))
            }
            client_ids = set(db.scalars(select(Client.client_id))) if args.sales_forecast else set()

            print(f"대상 DB: {args.db}")
            for table, rows in loaded:
                for row in rows:
                    key = (row["item_code"], row["kind_code"])
                    require(key in product_keys, f"{table.name}: product에 없는 품종 {key}")
                    if table is SalesForecast.__table__:
                        require(
                            row["client_id"] in client_ids,
                            f"client에 없는 거래처 {row['client_id']}",
                        )

                pending = missing_rows(db, table, rows)
                print(f"{table.name}: CSV {len(rows):,}건 / 신규 {len(pending):,}건")

                if args.apply:
                    for batch in batches(pending):
                        db.execute(insert(table), batch)

        print("적재 완료" if args.apply else "검증 완료. 저장하려면 --apply를 추가하세요.")
    except (ValueError, OSError, SQLAlchemyError) as exc:
        parser.exit(1, f"중단: {exc}\n")


if __name__ == "__main__":
    main()