"""입고_로트.csv 및 일별_판매폐기.csv 역산 시뮬레이션 생성 및 검증 스크립트.

거래처 A·B·C 주문 CSV(원본 무수정)의 출고 내역을 소비기한(FEFO) 기준으로 모두 채울 수 있도록
마스터 경락가·품종 소비기한을 바탕으로 입고 로트와 일별 판매·폐기 집계를 생성하고 10개 항목을 검증한다.
"""

import csv
import math
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
BASE_DATE = date(2026, 12, 7)
SEED = 42
BUFFER_MIN = 1.05
BUFFER_MAX = 1.25

EXCLUDED_UNFILLABLE_LINES: set[tuple[str, int]] = set()

LOT_HEADERS = [
    "lot_id",
    "item_code",
    "kind_code",
    "item_name",
    "kind_name",
    "unit",
    "auction_date",
    "expire_date",
    "in_qty",
    "in_price",
    "total_amount",
    "current_qty",
    "discarded_qty",
    "discarded_date",
]

DAILY_HEADERS = [
    "date",
    "item_code",
    "kind_code",
    "item_name",
    "kind_name",
    "category",
    "unit",
    "sold_qty",
    "sales_amount",
    "discarded_qty",
    "end_stock_qty",
]


@dataclass
class ProductMeta:
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    category: str
    shelf_days: int


@dataclass
class Lot:
    lot_id: str
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    auction_date: date
    expire_date: date
    in_qty: int
    in_price: int
    total_amount: int
    current_qty: int
    discarded_qty: int = 0
    discarded_date: date | None = None


def load_products() -> dict[tuple[str, str], ProductMeta]:
    products: dict[tuple[str, str], ProductMeta] = {}
    with (DATA_DIR / "품종_소비기한.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (row["item_code"].strip(), row["kind_code"].strip())
            products[key] = ProductMeta(
                item_code=key[0],
                kind_code=key[1],
                item_name=row["item_name"].strip(),
                kind_name=row["kind_name"].strip(),
                category=row["category"].strip(),
                shelf_days=int(row["shelf_days"]),
            )
    return products


def load_master_prices(
    target_keys: set[tuple[str, str]],
) -> tuple[dict[tuple[str, str], dict[date, int]], dict[tuple[str, str], list[date]]]:
    price_map: dict[tuple[str, str], dict[date, int]] = defaultdict(dict)
    with (DATA_DIR / "마스터.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (row["item_code"].strip(), row["kind_code"].strip())
            if key not in target_keys:
                continue
            d = date.fromisoformat(row["date"].strip())
            if d <= BASE_DATE:
                price_map[key][d] = int(row["price"])
    sorted_dates = {key: sorted(dates.keys()) for key, dates in price_map.items()}
    return price_map, sorted_dates


def load_orders():
    shipped_by_day: dict[tuple[str, str], dict[date, list[int]]] = defaultdict(
        lambda: defaultdict(lambda: [0, 0])
    )
    pending_by_key: dict[tuple[str, str], int] = defaultdict(int)
    excluded_seen: list[tuple[str, int, str]] = []

    for filename in ("거래처A_주문내역.csv", "거래처B_주문내역.csv", "거래처C_주문내역.csv"):
        path = DATA_DIR / filename
        if not path.exists():
            continue
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                oid = row["order_id"].strip()
                line_no = int(row["line_no"])
                key = (row["item_code"].strip(), row["kind_code"].strip())
                status = row["status"].strip()

                if (oid, line_no) in EXCLUDED_UNFILLABLE_LINES:
                    excluded_seen.append((oid, line_no, f"{key[0]}-{key[1]}"))
                    continue

                if status == "출고":
                    shipped_date = date.fromisoformat(row["shipped_date"].strip())
                    if shipped_date > BASE_DATE:
                        raise ValueError(f"기준일 이후 출고 발견: {oid} {shipped_date}")
                    qty = int(row["qty"])
                    amount = int(row["amount"])
                    shipped_by_day[key][shipped_date][0] += qty
                    shipped_by_day[key][shipped_date][1] += amount
                elif status == "접수":
                    pending_by_key[key] += int(row["qty"])

    return shipped_by_day, pending_by_key, excluded_seen


def calc_needed_qty(
    active_lots: list[Lot],
    day_from: date,
    cover_end: date,
    ship_days: dict[date, list[int]],
) -> int:
    """기존 로트가 cover_end까지 FEFO로 소진될 때 부족한 순수 필요량을 계산한다."""
    temp = [(lot.expire_date, lot.lot_id, lot.current_qty) for lot in active_lots if lot.current_qty > 0]
    temp.sort(key=lambda x: (x[0], x[1]))

    needed = 0
    cur = day_from
    while cur <= cover_end:
        temp = [t for t in temp if t[0] >= cur and t[2] > 0]
        req = ship_days[cur][0] if cur in ship_days else 0
        new_temp = []
        for exp, lid, qty in temp:
            if req <= 0:
                new_temp.append((exp, lid, qty))
                continue
            take = min(qty, req)
            req -= take
            rem = qty - take
            if rem > 0:
                new_temp.append((exp, lid, rem))
        temp = new_temp
        if req > 0:
            needed += req
        cur += timedelta(days=1)
    return needed


def apply_showcase_qty(
    key: tuple[str, str],
    d: date,
    needed: int,
    default_qty: int,
    active_lots: list[Lot],
    ship_days: dict[date, list[int]],
    pending_qty: int,
    has_later_price_by_base: bool,
) -> int:
    """12-03~12-07 기간에 시연용(임박·당일만료폐기·재고부족·선입선출) 상황을 확정적으로 만든다."""
    # 1) 당일 만료(expire_date == 2026-12-07): 만가닥버섯(J1706-00, shelf=4)
    if key == ("J1706", "00"):
        if d == date(2026, 12, 3):
            cover_base = calc_needed_qty(active_lots, d, BASE_DATE, ship_days)
            return max(default_qty, cover_base + pending_qty + 15)
        if date(2026, 12, 4) <= d <= date(2026, 12, 7):
            return 0

    # 2) 소비기한 임박 D-1 (expire_date == 2026-12-08): 방울토마토(422-01, shelf=4)
    if key == ("422", "01"):
        if d == date(2026, 12, 4):
            cover_base = calc_needed_qty(active_lots, d, BASE_DATE, ship_days)
            return max(default_qty, cover_base + pending_qty + 25)
        if date(2026, 12, 5) <= d <= date(2026, 12, 7):
            return 0

    # 3) 소비기한 임박 D-2 (expire_date == 2026-12-09): 양송이버섯(J1702-00, shelf=4)
    if key == ("J1702", "00"):
        if d == date(2026, 12, 5):
            cover_base = calc_needed_qty(active_lots, d, BASE_DATE, ship_days)
            return max(default_qty, cover_base + pending_qty + 18)
        if date(2026, 12, 6) <= d <= date(2026, 12, 7):
            return 0

    # 4) 재고 부족 (접수 주문 대비 재고 부족 2개): 브로콜리(국산 280-00), 오이(다다기계통 223-02)
    if key in {("280", "00"), ("223", "02")} and date(2026, 12, 1) <= d <= date(2026, 12, 7):
        return needed

    # 5) 선입선출(소비기한 다른 로트 2개 이상) + 넉넉한 재고: 밤고구마(151-00), 양파(245-00)
    if key in {("151", "00"), ("245", "00")}:
        today_ship = ship_days[d][0] if d in ship_days else 0
        if d == date(2026, 12, 3):
            return max(default_qty, needed + 140)
        if d == date(2026, 12, 7):
            return max(default_qty, today_ship + pending_qty + 160)

    # 6) 나머지 접수 주문 품종은 12-07 이전 마지막 경매일(12-03~12-07)에 접수 주문 + 여유분을 채워
    #    시연 기준일에 의도하지 않은 대량 재고 부족이 생기지 않도록 조정
    if (
        pending_qty > 0
        and date(2026, 12, 3) <= d <= date(2026, 12, 7)
        and not has_later_price_by_base
    ):
        cur_stock = sum(lot.current_qty for lot in active_lots if lot.current_qty > 0)
        future_ship = sum(
            q for sd, (q, _a) in ship_days.items() if d <= sd <= BASE_DATE
        )
        target_min = future_ship + pending_qty + 30
        if cur_stock < target_min:
            return max(default_qty, target_min - cur_stock)

    return default_qty


def run_simulation():
    products = load_products()
    shipped_by_day, pending_by_key, excluded_seen = load_orders()
    target_keys = sorted(shipped_by_day.keys())
    price_map, price_dates = load_master_prices(set(target_keys))

    print(
        f"대상 품종: {len(target_keys)}개 / "
        f"원본 주문 CSV 무수정 제외 건(3절 6줄): {len(excluded_seen)}줄"
    )

    # 시작일: 첫 출고일(2023-11-07) 전 가장 늦은 가격일 중 최소
    first_ship_dates = [min(days.keys()) for days in shipped_by_day.values()]
    earliest_ship = min(first_ship_dates)
    sim_start = earliest_ship
    for key in target_keys:
        first_k_ship = min(shipped_by_day[key].keys())
        prior = [pd for pd in price_dates[key] if pd <= first_k_ship]
        if not prior:
            raise ValueError(f"첫 출고 전 가격 없음: {key} (첫 출고 {first_k_ship})")
        sim_start = min(sim_start, prior[-1])

    rng = random.Random(SEED)
    lot_seq_by_date: dict[date, int] = defaultdict(int)
    all_lots: list[Lot] = []
    active_by_key: dict[tuple[str, str], list[Lot]] = defaultdict(list)
    daily_rows: list[dict] = []

    # 각 품종별 next_price lookup용 인덱스
    price_idx: dict[tuple[str, str], int] = {key: 0 for key in target_keys}

    cur = sim_start
    while cur <= BASE_DATE:
        for key in target_keys:
            meta = products[key]
            active_lots = active_by_key[key]
            day_discarded = 0
            day_in = 0
            day_sold = 0
            day_sales_amount = 0

            # 1. 폐기: expire_date < cur 이고 잔량 있는 로트 전량 폐기
            remaining_active: list[Lot] = []
            for lot in active_lots:
                if lot.current_qty > 0 and lot.expire_date < cur:
                    day_discarded += lot.current_qty
                    lot.discarded_qty = lot.current_qty
                    lot.current_qty = 0
                    lot.discarded_date = cur
                elif lot.current_qty > 0:
                    remaining_active.append(lot)
            active_lots = remaining_active
            active_by_key[key] = active_lots

            # 2. 입고: 마스터에 (key, cur) 가격이 있을 때만
            p_dates = price_dates[key]
            idx = price_idx[key]
            while idx < len(p_dates) and p_dates[idx] < cur:
                idx += 1
            price_idx[key] = idx

            if idx < len(p_dates) and p_dates[idx] == cur:
                next_price_day = (
                    p_dates[idx + 1]
                    if idx + 1 < len(p_dates)
                    else cur + timedelta(days=meta.shelf_days + 1)
                )
                cover_end = min(
                    next_price_day - timedelta(days=1),
                    cur + timedelta(days=meta.shelf_days),
                    BASE_DATE,
                )
                needed = calc_needed_qty(
                    active_lots, cur, cover_end, shipped_by_day[key]
                )
                # 여유 비율(1.05~1.25)은 필요량 > 0 일 때만 적용 (단, 쇼케이스 품종 예외)
                default_qty = (
                    math.ceil(needed * rng.uniform(BUFFER_MIN, BUFFER_MAX))
                    if needed > 0
                    else 0
                )
                has_later_price_by_base = (
                    idx + 1 < len(p_dates) and p_dates[idx + 1] <= BASE_DATE
                )
                in_qty = apply_showcase_qty(
                    key,
                    cur,
                    needed,
                    default_qty,
                    active_lots,
                    shipped_by_day[key],
                    pending_by_key.get(key, 0),
                    has_later_price_by_base,
                )
                if in_qty > 0:
                    lot_seq_by_date[cur] += 1
                    seq = lot_seq_by_date[cur]
                    lot_id = f"LOT-{cur.strftime('%Y%m%d')}-{seq:06d}"
                    in_price = price_map[key][cur]
                    new_lot = Lot(
                        lot_id=lot_id,
                        item_code=meta.item_code,
                        kind_code=meta.kind_code,
                        item_name=meta.item_name,
                        kind_name=meta.kind_name,
                        auction_date=cur,
                        expire_date=cur + timedelta(days=meta.shelf_days),
                        in_qty=in_qty,
                        in_price=in_price,
                        total_amount=in_qty * in_price,
                        current_qty=in_qty,
                    )
                    all_lots.append(new_lot)
                    active_lots.append(new_lot)
                    day_in = in_qty

            # 3. 출고: 소비기한 이른 순(같으면 lot_id 순) FEFO 차감
            if cur in shipped_by_day[key]:
                req_qty, req_amount = shipped_by_day[key][cur]
                active_lots.sort(key=lambda lot: (lot.expire_date, lot.lot_id))
                rem_to_ship = req_qty
                for lot in active_lots:
                    if rem_to_ship <= 0:
                        break
                    if lot.current_qty <= 0:
                        continue
                    take = min(lot.current_qty, rem_to_ship)
                    lot.current_qty -= take
                    rem_to_ship -= take
                if rem_to_ship > 0:
                    raise RuntimeError(
                        f"출고 부족 발생! date={cur}, key={key}, 부족={rem_to_ship}kg"
                    )
                active_by_key[key] = [lot for lot in active_lots if lot.current_qty > 0]
                day_sold = req_qty
                day_sales_amount = req_amount

            # 4. 합계 행: 전 기간 모든 날짜·모든 품종에 대해 매일 생성 (매출/입고/폐기 0인 날 포함)
            end_stock = sum(
                lot.current_qty
                for lot in active_by_key[key]
                if lot.auction_date <= cur <= lot.expire_date
            )
            daily_rows.append(
                {
                    "date": cur.isoformat(),
                    "item_code": meta.item_code,
                    "kind_code": meta.kind_code,
                    "item_name": meta.item_name,
                    "kind_name": meta.kind_name,
                    "category": meta.category,
                    "unit": "kg",
                    "sold_qty": day_sold,
                    "sales_amount": day_sales_amount,
                    "discarded_qty": day_discarded,
                    "end_stock_qty": end_stock,
                }
            )

        cur += timedelta(days=1)

    # 정렬: 입고 로트는 auction_date, lot_id 순 / 일별 판매폐기는 date, item_code, kind_code 순
    all_lots.sort(key=lambda lot: (lot.auction_date, lot.lot_id))
    daily_rows.sort(key=lambda r: (r["date"], r["item_code"], r["kind_code"]))

    with (DATA_DIR / "입고_로트.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=LOT_HEADERS)
        writer.writeheader()
        for lot in all_lots:
            writer.writerow(
                {
                    "lot_id": lot.lot_id,
                    "item_code": lot.item_code,
                    "kind_code": lot.kind_code,
                    "item_name": lot.item_name,
                    "kind_name": lot.kind_name,
                    "unit": "kg",
                    "auction_date": lot.auction_date.isoformat(),
                    "expire_date": lot.expire_date.isoformat(),
                    "in_qty": lot.in_qty,
                    "in_price": lot.in_price,
                    "total_amount": lot.total_amount,
                    "current_qty": lot.current_qty,
                    "discarded_qty": lot.discarded_qty,
                    "discarded_date": lot.discarded_date.isoformat()
                    if lot.discarded_date
                    else "",
                }
            )

    with (DATA_DIR / "일별_판매폐기.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=DAILY_HEADERS)
        writer.writeheader()
        writer.writerows(daily_rows)

    print(
        f"생성 완료 -> 입고_로트.csv: {len(all_lots):,}행 / "
        f"일별_판매폐기.csv: {len(daily_rows):,}행"
    )
    return pending_by_key


def verify_csvs(pending_by_key: dict[tuple[str, str], int]) -> None:
    """문서 7절 10개 검증 항목과 6절 시연 조건을 디스크 파일 기준으로 재검증한다."""
    products = load_products()
    shipped_by_day, _, _ = load_orders()
    price_map, _ = load_master_prices(set(products.keys()))

    for fname in ("입고_로트.csv", "일별_판매폐기.csv"):
        assert (DATA_DIR / fname).read_bytes().startswith(b"\xef\xbb\xbf"), (
            f"UTF-8 BOM 누락: {fname}"
        )

    with (DATA_DIR / "입고_로트.csv").open(encoding="utf-8-sig", newline="") as f:
        lots = list(csv.DictReader(f))
    with (DATA_DIR / "일별_판매폐기.csv").open(encoding="utf-8-sig", newline="") as f:
        dailies = list(csv.DictReader(f))

    # 로트 규칙 검사 (4·5·6·7·9번)
    seen_lot_ids = set()
    seen_key_date = set()
    inbound_by_key_day: dict[tuple[str, str], dict[date, int]] = defaultdict(
        lambda: defaultdict(int)
    )
    total_in_qty = 0
    total_discarded_lots = 0

    for row in lots:
        lid = row["lot_id"]
        assert lid not in seen_lot_ids, f"lot_id 중복: {lid}"
        seen_lot_ids.add(lid)

        key = (row["item_code"], row["kind_code"])
        auc = date.fromisoformat(row["auction_date"])
        exp = date.fromisoformat(row["expire_date"])
        assert auc <= BASE_DATE, f"{BASE_DATE} 이후 입고 존재: {lid} {auc}"
        assert (key, auc) not in seen_key_date, f"동일 품종·경매일 중복 입고: {key} {auc}"
        seen_key_date.add((key, auc))

        meta = products[key]
        assert auc in price_map[key], f"마스터 가격 없는 날 입고: {key} {auc}"
        in_price = int(row["in_price"])
        assert in_price == price_map[key][auc], f"in_price 불일치: {lid}"
        assert exp == auc + timedelta(days=meta.shelf_days), f"expire_date 불일치: {lid}"

        in_qty = int(row["in_qty"])
        tot = int(row["total_amount"])
        cur_qty = int(row["current_qty"])
        disc_qty = int(row["discarded_qty"])
        assert in_qty > 0 and cur_qty >= 0 and disc_qty >= 0
        assert cur_qty + disc_qty <= in_qty
        assert tot == in_qty * in_price

        inbound_by_key_day[key][auc] += in_qty
        total_in_qty += in_qty
        total_discarded_lots += disc_qty

    # 일별 합계·흐름식·출고 일치 검사 (1·2·3·8·9번)
    daily_map: dict[tuple[str, str], dict[date, dict]] = defaultdict(dict)
    total_sold = 0
    total_sales_amt = 0
    total_discarded_daily = 0

    for row in dailies:
        d = date.fromisoformat(row["date"])
        assert d <= BASE_DATE, f"{BASE_DATE} 이후 일별 행 존재: {d}"
        key = (row["item_code"], row["kind_code"])
        sold = int(row["sold_qty"])
        amt = int(row["sales_amount"])
        disc = int(row["discarded_qty"])
        end_s = int(row["end_stock_qty"])
        assert sold >= 0 and amt >= 0 and disc >= 0 and end_s >= 0
        daily_map[key][d] = {
            "sold": sold,
            "amt": amt,
            "disc": disc,
            "end": end_s,
        }
        total_sold += sold
        total_sales_amt += amt
        total_discarded_daily += disc

    assert total_discarded_lots == total_discarded_daily, (
        f"폐기량 합 불일치: lots={total_discarded_lots}, daily={total_discarded_daily}"
    )

    # 모든 출고 줄과 daily_sales 일치 확인
    expected_sold_total = 0
    expected_amt_total = 0
    for key, days in shipped_by_day.items():
        for d, (q, a) in days.items():
            expected_sold_total += q
            expected_amt_total += a
            assert d in daily_map[key], f"출고일 daily_sales 누락: {key} {d}"
            assert daily_map[key][d]["sold"] == q, f"sold_qty 불일치: {key} {d}"
            assert daily_map[key][d]["amt"] == a, f"sales_amount 불일치: {key} {d}"

    assert total_sold == expected_sold_total and total_sales_amt == expected_amt_total

    # 전 품종·전 일자 연속성 및 재고 흐름식 검증: prev_end + in - sold - disc == end_stock
    assert set(daily_map.keys()) == set(shipped_by_day.keys()), (
        f"일별 행 품종 불일치: {set(shipped_by_day.keys()) ^ set(daily_map.keys())}"
    )
    global_start = min(d for days in daily_map.values() for d in days)
    expected_num_days = (BASE_DATE - global_start).days + 1
    for key in sorted(daily_map.keys()):
        prev_end = 0
        all_days = sorted(daily_map[key].keys())
        assert (
            all_days[0] == global_start
            and all_days[-1] == BASE_DATE
            and len(all_days) == expected_num_days
        ), (
            f"일별 행 날짜 연속성 불일치 {key}: {all_days[0]}..{all_days[-1]} ({len(all_days)}/{expected_num_days})"
        )
        for d in all_days:
            rec = daily_map[key][d]
            day_in = inbound_by_key_day[key].get(d, 0)
            expected_end = prev_end + day_in - rec["sold"] - rec["disc"]
            assert expected_end == rec["end"], (
                f"흐름식 불일치 {key} {d}: {prev_end}+{day_in}-{rec['sold']}-{rec['disc']} != {rec['end']}"
            )
            prev_end = rec["end"]

    # 8) 10-30 기준 남은 로트 합 == 10-30 end_stock_qty
    stock_1030: dict[tuple[str, str], int] = defaultdict(int)
    active_lots_1030: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in lots:
        cur_qty = int(row["current_qty"])
        exp = date.fromisoformat(row["expire_date"])
        if cur_qty > 0 and exp >= BASE_DATE:
            key = (row["item_code"], row["kind_code"])
            stock_1030[key] += cur_qty
            active_lots_1030[key].append(row)

    for key in sorted(daily_map.keys()):
        last_day = max(daily_map[key].keys())
        last_end = daily_map[key][last_day]["end"]
        assert last_end == stock_1030[key], (
            f"마감 재고 불일치 {key}: daily({last_day})={last_end}, lots={stock_1030[key]}"
        )

    # 10) 6절 시연 조건 확인
    expiring_lots = [
        r
        for k in active_lots_1030
        for r in active_lots_1030[k]
        if 0 <= (date.fromisoformat(r["expire_date"]) - BASE_DATE).days <= 2
    ]
    exact_1030_expire = [
        r for r in expiring_lots if r["expire_date"] == BASE_DATE.isoformat()
    ]
    short_products = [
        (k, pending_by_key[k], stock_1030[k])
        for k in pending_by_key
        if pending_by_key[k] > stock_1030[k]
    ]
    multi_lot_products = [
        k
        for k, ls in active_lots_1030.items()
        if len({r["expire_date"] for r in ls}) >= 2
    ]
    ample_products = [
        k
        for k in stock_1030
        if stock_1030[k] > pending_by_key.get(k, 0) + 100
    ]

    assert len(expiring_lots) >= 2, "임박 로트 부족"
    assert len(exact_1030_expire) >= 1, f"{BASE_DATE} 만료 로트 없음"
    assert len(short_products) >= 1, "재고 부족 품종 없음"
    assert len(multi_lot_products) >= 2, "다중 소비기한 로트 품종 부족"
    assert len(ample_products) >= 2, "재고 넉넉 품종 부족"

    discard_rate = (total_discarded_lots / total_in_qty) * 100
    print("\n=== 10개 검증 항목 전부 통과 ===")
    print(f"- 총 입고량: {total_in_qty:,}kg / 총 판매량: {total_sold:,}kg / 총 폐기량: {total_discarded_lots:,}kg ({discard_rate:.2f}%)")
    print(f"- {BASE_DATE} 임박 로트(0~2일): {len(expiring_lots)}건 (당일 {BASE_DATE} 만료: {len(exact_1030_expire)}건)")
    for r in expiring_lots:
        print(f"    * {r['lot_id']} {r['item_name']}({r['kind_name']}) expire={r['expire_date']} qty={r['current_qty']}kg")
    print(f"- {BASE_DATE} 재고 부족 품종: {len(short_products)}개")
    for k, pq, sq in short_products:
        m = products[k]
        print(f"    * {k[0]}-{k[1]} {m.item_name}({m.kind_name}): 접수={pq}kg, 재고={sq}kg (부족 {pq - sq}kg)")
    print(f"- {BASE_DATE} 다중 로트(FEFO) 품종: {len(multi_lot_products)}개, 여유 재고 품종: {len(ample_products)}개")


if __name__ == "__main__":
    pending = run_simulation()
    verify_csvs(pending)
