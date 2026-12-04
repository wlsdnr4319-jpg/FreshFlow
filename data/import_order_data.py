import argparse
import csv
import re
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

DATA = Path(__file__).resolve().parent  # C:\study\SEMI\semi\data
ROOT = DATA.parent                     # C:\study\SEMI\semi

# backend 폴더 안에 app 패키지가 있으므로 경로를 먼저 등록합니다.
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import insert, select, tuple_
from sqlalchemy.exc import SQLAlchemyError

from app.database import engine
from app.models import Client, CustomerOrder, OrderLine, PriceContract, Product



def require(condition, message):
    if not condition:
        raise ValueError(message)


def csv_rows(name, required):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        headers = reader.fieldnames or []
        require(len(headers) == len(set(headers)), f"{name}: 헤더 중복")
        require(set(required) <= set(headers), f"{name}: 필수 컬럼 누락")
        for number, raw in enumerate(reader, 2):
            location = f"{name}:{number}"
            require(None not in raw and all(v is not None for v in raw.values()),
                    f"{location}: 컬럼 수 불일치")
            if not any(v.strip() for v in raw.values()):
                continue
            row = {k: v.strip() for k, v in raw.items()}
            require(all(row[k] for k in required if k != "shipped_date"),
                    f"{location}: 필수 값 누락")
            yield location, row


def iso_date(value):
    parsed = date.fromisoformat(value)
    require(parsed.isoformat() == value and parsed.year >= 1000,
            f"날짜 형식 오류: {value}")
    return parsed


def integer(value, upper):
    require(re.fullmatch(r"[0-9]+", value) is not None,
            "수량·단가·금액·줄번호는 정수여야 합니다")
    number = int(value)
    require(1 <= number <= upper, "정수 값이 허용 범위를 벗어났습니다")
    return number


def put_unique(target, key, row, location):
    require(key not in target, f"{location}: 중복 키 {key}")
    target[key] = row


def check_lengths(table, rows):
    for row in rows:
        for column in table.columns:
            value = row.get(column.name)
            limit = getattr(column.type, "length", None)
            if isinstance(value, str) and limit:
                require(len(value) <= limit,
                        f"{table.name}.{column.name}: 최대 {limit}자 초과")


def load_data():
    clients, orders, lines, product_names = {}, {}, {}, {}
    client_fields = "client_id name manager phone address margin_adj active created_date".split()

    # 거래처 CSV를 client 테이블에 맞는 형태로 변환합니다.
    # login_id는 account 테이블의 값이므로 여기서는 저장하지 않습니다.
    for location, row in csv_rows("가상_거래처.csv", client_fields):
        item = {k: row[k] for k in "client_id name manager phone address".split()}
        margin = Decimal(row["margin_adj"])
        require(margin.is_finite() and abs(margin) <= Decimal("9.9999")
                and margin == margin.quantize(Decimal("0.0001")),
                f"{location}: margin_adj 범위·소수 자릿수 오류")
        require(row["active"] in {"0", "1"}, f"{location}: active는 0 또는 1")
        item.update(margin_adj=margin, active=int(row["active"]),
                    created_date=iso_date(row["created_date"]))
        put_unique(clients, item["client_id"], item, location)

    fields = ("client_id name order_id order_date status shipped_date line_no "
              "item_code kind_code item_name kind_name qty unit_price amount contract_id").split()
    order_products = set()

    # 한 CSV에 함께 있는 주문 기본 정보와 상세 정보를 분리합니다.
    order_files = sorted(
        path for path in DATA.glob("*_주문내역.csv") if path.is_file()
    )
    require(bool(order_files), f"{DATA}: *_주문내역.csv 파일을 찾을 수 없습니다.")
    print("읽을 주문 CSV:", ", ".join(path.name for path in order_files))

    for path in order_files:
        for location, row in csv_rows(path.name, fields):
            cid, oid = row["client_id"], row["order_id"]
            require(cid in clients, f"{location}: 거래처 CSV에 없는 거래처")
            require(row["name"] == clients[cid]["name"], f"{location}: 거래처명 불일치")
            status = row["status"]
            require(status in {"접수", "출고", "취소"}, f"{location}: 주문 상태 오류")
            ordered = iso_date(row["order_date"])
            shipped = iso_date(row["shipped_date"]) if row["shipped_date"] else None
            require(ordered >= clients[cid]["created_date"], f"{location}: 거래처 등록 전 주문")
            require((status == "출고" and shipped is not None and shipped >= ordered)
                    or (status != "출고" and shipped is None),
                    f"{location}: 주문 상태와 출고일 불일치")

            order = dict(order_id=oid, client_id=cid, contract_id=row["contract_id"],
                         order_date=ordered, status=status, shipped_date=shipped)
            require(oid not in orders or orders[oid] == order,
                    f"{location}: 같은 주문번호의 기본 정보 불일치")
            orders[oid] = order

            pkey = (row["item_code"], row["kind_code"])
            names = (row["item_name"], row["kind_name"])
            require(pkey not in product_names or product_names[pkey] == names,
                    f"{location}: 같은 품종의 이름 불일치")
            product_names[pkey] = names
            line_key = (oid, line_no)
            previous = lines.get(line_key)

            if previous is not None:
                require(
                    previous == line,
                    f"{location}: 같은 주문번호·줄번호의 값이 다릅니다: {line_key}",
                )
                continue

            require(
                (oid, *pkey) not in order_products,
                f"{location}: 주문 내 품종 중복",
            )
            order_products.add((oid, *pkey))
            lines[line_key] = line

            qty = integer(row["qty"], 2**31 - 1)
            price = integer(row["unit_price"], 2**31 - 1)
            amount = integer(row["amount"], 2**63 - 1)
            require(amount == qty * price, f"{location}: 수량 × 단가와 금액 불일치")
            line_no = integer(row["line_no"], 32767)

            line = dict(order_id=oid, line_no=line_no, item_code=pkey[0],
                        kind_code=pkey[1], qty=qty, unit_price=price, amount=amount)
            put_unique(lines, (oid, line_no), line, location)

    require(clients and orders and lines, "적재 대상 거래처 또는 주문이 없습니다")
    for model, items in [(Client, clients), (CustomerOrder, orders), (OrderLine, lines)]:
        check_lengths(model.__table__, items.values())
    return list(clients.values()), list(orders.values()), list(lines.values()), product_names


def batches(rows, size=500):
    for start in range(0, len(rows), size):
        yield rows[start:start + size]


def missing_rows(db, table, rows):
    """같은 기본키·값이면 건너뛰고, 다른 값이면 덮어쓰지 않고 중단합니다."""
    columns = tuple(table.primary_key.columns)
    missing = []
    for batch in batches(rows):
        expected = {tuple(row[c.name] for c in columns): row for row in batch}
        query = select(table).where(tuple_(*columns).in_(list(expected)))
        for existing in db.execute(query).mappings():
            key = tuple(existing[c.name] for c in columns)
            candidate = expected.pop(key)
            require(all(existing[k] == v for k, v in candidate.items()),
                    f"{table.name}: 기존 DB 값과 CSV 충돌 {key}")
        missing.extend(expected.values())
    return missing

def make_plan(db, clients, orders, lines, product_names, demo_contracts):
    products = {(r.item_code, r.kind_code): (r.item_name, r.kind_name)
                for r in db.execute(select(Product.item_code, Product.kind_code,
                                           Product.item_name, Product.kind_name))}
    for key, names in product_names.items():
        require(products.get(key) == names, f"DB에 품종이 없거나 이름 불일치: {key}")

    # 기존 확정 계약이 있으면 그대로 사용합니다.
    existing = {r["contract_id"]: r for r in
                db.execute(select(PriceContract.__table__)).mappings()}
    new_contracts = {}
    for order in orders:
        key, cid = order["contract_id"], order["client_id"]
        contract = existing.get(key) or new_contracts.get(key)
        if contract is None:
            require(demo_contracts,
                    f"계약 {key} 없음. 계약 자료를 먼저 적재하거나 "
                    "가상 계약 생성을 허용할 때만 --demo-contracts를 사용하세요")
            match = re.fullmatch(r"CT-([0-9]{8})-(CL[0-9]+)", key)
            require(match is not None and match[2] == cid.replace("-", ""),
                    f"가상 계약번호 형식 오류: {key}")
            raw = match[1]
            start = iso_date(f"{raw[:4]}-{raw[4:6]}-{raw[6:]}")

            # 실제 확정 이력이 아닌 시연용 가상 계약 헤더입니다.
            # 계약 상세 가격표는 이 코드에서 생성하지 않습니다.
            contract = dict(contract_id=key, client_id=cid, start_date=start,
                            end_date=start + timedelta(days=13), status="확정",
                            confirmed_by=None,
                            confirmed_at=datetime.combine(start, time.min))
            new_contracts[key] = contract

        require(contract["client_id"] == cid and contract["status"] == "확정"
                and contract["confirmed_at"] is not None
                and contract["start_date"] <= order["order_date"] <= contract["end_date"],
                f"주문 날짜·거래처와 계약 불일치: {order['order_id']}")
    check_lengths(PriceContract.__table__, new_contracts.values())

    # 대상 주문에 CSV에 없는 기존 줄이 있다면 적재를 중단합니다.
    expected_keys = {(r["order_id"], r["line_no"]) for r in lines}
    for ids in batches([r["order_id"] for r in orders]):
        query = select(OrderLine.order_id, OrderLine.line_no).where(OrderLine.order_id.in_(ids))
        require(all(tuple(row) in expected_keys for row in db.execute(query)),
                "대상 주문에 CSV에 없는 기존 주문 줄이 있습니다")

    groups = [(Client.__table__, clients),
              (PriceContract.__table__, list(new_contracts.values())),
              (CustomerOrder.__table__, orders), (OrderLine.__table__, lines)]
    return [(table, missing_rows(db, table, rows)) for table, rows in groups]


def main():
    parser = argparse.ArgumentParser(description="가상 거래처·주문 CSV 초기 적재")
    parser.add_argument("--apply", action="store_true", help="검증 후 실제 저장")
    parser.add_argument("--demo-contracts", action="store_true",
                        help="없는 계약에 대해 시연용 가상 계약 헤더 생성 허용")
    args = parser.parse_args()
    try:
        clients, orders, lines, names = load_data()
        print(f"CSV: 거래처 {len(clients):,}, 주문 {len(orders):,}, 상세 {len(lines):,}")
        require(
            engine.url.database in {"produce_dev", "produce_demo_1210"},
            "대상 DB 이름을 확인하세요.",
        )
        print(f"대상 DB: {engine.url.host}:{engine.url.port}/{engine.url.database}")
        if args.demo_contracts:
            print("가상 계약 모드: 없는 계약 헤더만 생성, 확정 시각은 시작일 00:00")

        # 실제 저장 시에는 네 테이블을 하나의 트랜잭션으로 처리합니다.
        context = engine.begin() if args.apply else engine.connect()
        with context as db:
            if not args.apply:
                db.exec_driver_sql("START TRANSACTION READ ONLY")
            plan = make_plan(db, clients, orders, lines, names, args.demo_contracts)
            for table, rows in plan:
                print(f"신규 저장 예정: {table.name} {len(rows):,}행")
            if args.apply:
                for table, rows in plan:
                    for batch in batches(rows):
                        db.execute(insert(table), batch)
            else:
                db.rollback()

        print("전체 저장 완료" if args.apply else "검증 완료. DB에 저장하지 않았습니다")
        print("계정·운영 설정·계약 상세·재고·일별 집계는 별도 준비 대상입니다")
        return 0
    except (ValueError, OSError, csv.Error) as exc:
        print(f"중단: {exc}", file=sys.stderr)
    except SQLAlchemyError as exc:
        details = getattr(getattr(exc, "orig", None), "args", ())
        code = details[0] if details and isinstance(details[0], int) else "확인 필요"
        print(f"DB 오류 {code}: 적용 중이었다면 이번 트랜잭션은 롤백됩니다", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())