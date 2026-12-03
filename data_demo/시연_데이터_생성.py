"""시연용 데이터(기준일 2026-12-10) 생성 및 검증 스크립트.

기존 `data/`의 원본 파일은 수정하지 않고 `data_demo/` 폴더에 동일한 스키마·컬럼·UTF-8 BOM으로
2026-12-10 기준 시연용 CSV 8종을 생성한다:
- 가상_거래처.csv (거래처C 등록일: 2026-12-07)
- 품종_소비기한.csv
- 마스터.csv (2026-11-22 ~ 2026-12-10 경매가 패턴 연장)
- 거래처A_주문내역.csv, 거래처B_주문내역.csv, 거래처C_주문내역.csv (2026-12-10까지 연장)
- 입고_로트.csv, 일별_판매폐기.csv (2026-12-10 기준 역산 시뮬레이션 + 시연 조건)
"""

from __future__ import annotations

import csv
import math
import random
import shutil
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "data"
OUT_DIR = Path(__file__).resolve().parent

ORIG_BASE_DATE = date(2026, 10, 30)
DEMO_BASE_DATE = date(2026, 12, 10)
CLIENT_C_CREATED_DATE = date(2026, 12, 7)

SEED = 20261210
BUFFER_MIN = 1.05
BUFFER_MAX = 1.25
DISCARD_BUFFER = 1.15
BASE_MARGIN = 0.25

# 기존 2026-10-30 이전 원본 주문 CSV에 있던 소비기한 내 경매가 부재 6줄
EXCLUDED_UNFILLABLE_LINES = {
    ("ORD-20250107-0001", 2),
    ("ORD-20251009-0002", 4),
    ("ORD-20251009-0002", 11),
    ("ORD-20260609-0002", 10),
    ("ORD-20261001-0002", 18),
    ("ORD-20261019-0002", 2),
}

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


@dataclass(frozen=True)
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


def round10(val: float) -> int:
    return int(round(val / 10.0) * 10)


def load_products() -> dict[tuple[str, str], ProductMeta]:
    products: dict[tuple[str, str], ProductMeta] = {}
    with (SRC_DIR / "품종_소비기한.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (row["item_code"], row["kind_code"])
            products[key] = ProductMeta(
                item_code=row["item_code"],
                kind_code=row["kind_code"],
                item_name=row["item_name"],
                kind_name=row["kind_name"],
                category=row["category"],
                shelf_days=int(row["shelf_days"]),
            )
    return products


def build_clients_and_shelf_life() -> dict[str, dict]:
    """가상_거래처.csv (거래처C 등록일 2026-12-07) 및 품종_소비기한.csv 복사."""
    shutil.copy2(SRC_DIR / "품종_소비기한.csv", OUT_DIR / "품종_소비기한.csv")

    clients: dict[str, dict] = {}
    with (SRC_DIR / "가상_거래처.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        rows = list(reader)

    for row in rows:
        if row["client_id"] == "CL-003":
            row["created_date"] = CLIENT_C_CREATED_DATE.isoformat()
        clients[row["client_id"]] = row

    if "CL-004" not in clients:
        client_d = {
            "client_id": "CL-004",
            "name": "거래처D",
            "manager": "담당자D",
            "phone": "010-0000-0004",
            "address": "경기도 수원시",
            "login_id": "client_d",
            "margin_adj": "0.02",
            "active": "1",
            "created_date": "2023-11-03",
        }
        rows.append(client_d)
        clients["CL-004"] = client_d

    with (OUT_DIR / "가상_거래처.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return clients


def extend_master_csv(rng: random.Random) -> tuple[dict[tuple[str, str], dict[date, int]], dict[tuple[str, str], list[date]]]:
    """마스터.csv를 2026-11-22 ~ 2026-12-10까지 요일·시장 패턴에 맞춰 연장 저장."""
    with (SRC_DIR / "마스터.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        orig_rows = list(reader)

    # 최근 3주(2026-11-01 ~ 2026-11-21) 요일별 템플릿 수집
    nov_rows = [r for r in orig_rows if r["date"] >= "2026-11-01"]
    weekday_templates: dict[int, dict[tuple[str, str, str, str], dict]] = defaultdict(dict)
    latest_price: dict[tuple[str, str, str, str], int] = {}

    for r in nov_rows:
        d = date.fromisoformat(r["date"])
        tpl_key = (r["item_code"], r["kind_code"], r["rank_code"], r["market"])
        weekday_templates[d.weekday()][tpl_key] = r
        latest_price[tpl_key] = int(round(float(r["price"])))

    extended_rows = list(orig_rows)
    cur = date(2026, 11, 22)
    while cur <= DEMO_BASE_DATE:
        wd = cur.weekday()
        if wd in weekday_templates:
            for tpl_key, base_row in sorted(weekday_templates[wd].items()):
                prev_p = latest_price[tpl_key]
                base_p = int(round(float(base_row["price"])))
                # 전일 대비 ±3% 내외 변동, 11월 기준가의 90%~112% 범위 유지
                new_p = round10(prev_p * rng.uniform(0.97, 1.03))
                low = max(100, round10(base_p * 0.90))
                high = max(low + 10, round10(base_p * 1.12))
                new_p = max(low, min(high, new_p))
                latest_price[tpl_key] = new_p

                extended_rows.append(
                    {
                        "date": cur.isoformat(),
                        "rank_code": base_row["rank_code"],
                        "market": base_row["market"],
                        "price": str(new_p),
                        "freq": base_row["freq"],
                        "item_code": base_row["item_code"],
                        "kind_code": base_row["kind_code"],
                        "item_name": base_row["item_name"],
                        "kind_name": base_row["kind_name"],
                    }
                )
        cur += timedelta(days=1)

    with (OUT_DIR / "마스터.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(extended_rows)

    # 품종별 대표 경매가 맵 (최대값 규칙: 기존 입고_판매_생성.py와 동일)
    price_map: dict[tuple[str, str], dict[date, int]] = defaultdict(dict)
    for r in extended_rows:
        key = (r["item_code"], r["kind_code"])
        d = date.fromisoformat(r["date"])
        if d > DEMO_BASE_DATE:
            continue
        p = int(round(float(r["price"])))
        prev = price_map[key].get(d)
        if prev is None or p > prev:
            price_map[key][d] = p

    price_dates = {k: sorted(v.keys()) for k, v in price_map.items()}
    return price_map, price_dates


def contract_id_for(d: date, client_id: str) -> str:
    """2026-10-19(월) 기준 14일 주기 계약 ID 계산."""
    anchor = date(2026, 10, 19)
    cycle_idx = (d - anchor).days // 14
    cycle_start = anchor + timedelta(days=14 * cycle_idx)
    cid_num = client_id.replace("-", "")
    return f"CT-{cycle_start.strftime('%Y%m%d')}-{cid_num}"


def extend_orders(
    rng: random.Random,
    products: dict[tuple[str, str], ProductMeta],
    price_map: dict[tuple[str, str], dict[date, int]],
    clients: dict[str, dict],
) -> None:
    """거래처A/B/C 주문내역 CSV를 2026-12-10까지 연장 생성."""
    shutil.copy2(SRC_DIR / "거래처C_주문내역.csv", OUT_DIR / "거래처C_주문내역.csv")

    client_files = [
        ("CL-001", "거래처A", "거래처A_주문내역.csv"),
        ("CL-002", "거래처B", "거래처B_주문내역.csv"),
    ]

    all_rows_by_file: dict[str, list[dict]] = {}
    fieldnames_by_file: dict[str, list[str]] = {}
    templates_by_client: dict[str, dict[int, list[list[dict]]]] = {}

    for client_id, _, fname in client_files:
        with (SRC_DIR / fname).open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames_by_file[fname] = reader.fieldnames or []
            rows = list(reader)

        # 기존 10-29/10-30 접수 주문은 시연 기준일이 12-10으로 넘어가므로 출고 완료 처리
        for r in rows:
            if r["status"] == "접수":
                od = date.fromisoformat(r["order_date"])
                r["status"] = "출고"
                r["shipped_date"] = (od + timedelta(days=1)).isoformat()

        all_rows_by_file[fname] = rows

        # 2026-09-01 ~ 2026-10-30 주문을 요일별 템플릿으로 수집
        orders_by_id: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            if r["order_date"] >= "2026-09-01" and r["status"] != "취소":
                orders_by_id[r["order_id"]].append(r)

        wd_tpls: dict[int, list[list[dict]]] = defaultdict(list)
        for oid, lines in orders_by_id.items():
            od = date.fromisoformat(lines[0]["order_date"])
            wd_tpls[od.weekday()].append(lines)
        templates_by_client[client_id] = wd_tpls

    # 2026-10-31 ~ 2026-12-10 주문 생성 (order_id 일련번호는 날짜별 A+B 통합)
    seq_by_date: dict[date, int] = defaultdict(int)
    cur = ORIG_BASE_DATE + timedelta(days=1)
    while cur <= DEMO_BASE_DATE:
        day_seq = 0
        wd = cur.weekday()
        for client_id, client_name, fname in client_files:
            margin_adj = float(clients[client_id]["margin_adj"])
            wd_tpls = templates_by_client[client_id].get(wd, [])
            if not wd_tpls:
                continue

            # 요일별 주문 건수 (A: 보통 1~2건, B: 보통 1~2건)
            num_orders = 1 if len(wd_tpls) < 3 else rng.choice([1, 1, 2])
            if cur == DEMO_BASE_DATE:
                num_orders = 2  # 12-10 마감일 접수 주문 풍부하게 구성

            chosen_orders = [rng.choice(wd_tpls) for _ in range(num_orders)]
            for tpl_lines in chosen_orders:
                day_seq += 1
                seq_by_date[cur] = day_seq
                oid = f"ORD-{cur.strftime('%Y%m%d')}-{day_seq:04d}"
                cid = contract_id_for(cur, client_id)

                # 상태 결정
                if cur == DEMO_BASE_DATE:
                    status = "접수"
                    shipped_date = ""
                elif cur == DEMO_BASE_DATE - timedelta(days=1):
                    if day_seq % 2 == 1:
                        status = "출고"
                        shipped_date = cur.isoformat()
                    else:
                        status = "접수"
                        shipped_date = ""
                else:
                    if rng.random() < 0.04:
                        status = "취소"
                        shipped_date = ""
                    else:
                        status = "출고"
                        lag = rng.choices([0, 1, 2], weights=[0.25, 0.65, 0.10])[0]
                        sd = min(cur + timedelta(days=lag), DEMO_BASE_DATE)
                        shipped_date = sd.isoformat()

                # 유효한 품목만 추출 (출고일/주문일 기준 소비기한 내 마스터 가격 존재)
                ref_date = date.fromisoformat(shipped_date) if shipped_date else cur
                valid_lines = []
                for l in tpl_lines:
                    key = (l["item_code"], l["kind_code"])
                    meta = products.get(key)
                    if not meta:
                        continue
                    has_price = any(
                        ref_date - timedelta(days=meta.shelf_days) <= pd <= ref_date
                        for pd in price_map.get(key, {})
                    )
                    if has_price:
                        valid_lines.append(l)

                if not valid_lines:
                    day_seq -= 1
                    continue

                for line_no, l in enumerate(valid_lines, start=1):
                    key = (l["item_code"], l["kind_code"])
                    base_qty = int(l["qty"])
                    qty = max(5, int(round(base_qty * rng.uniform(0.85, 1.15))))
                    # 계약가 산정: 최근 7일 평균 경매가 * (1 + 0.25 + margin_adj)
                    recent_prices = [
                        p
                        for pd, p in price_map[key].items()
                        if cur - timedelta(days=14) <= pd <= cur
                    ]
                    avg_p = sum(recent_prices) / len(recent_prices)
                    unit_price = round10(avg_p * (1.0 + BASE_MARGIN + margin_adj))
                    amount = qty * unit_price

                    all_rows_by_file[fname].append(
                        {
                            "client_id": client_id,
                            "name": client_name,
                            "order_id": oid,
                            "order_date": cur.isoformat(),
                            "status": status,
                            "shipped_date": shipped_date,
                            "line_no": str(line_no),
                            "item_code": l["item_code"],
                            "kind_code": l["kind_code"],
                            "item_name": l["item_name"],
                            "kind_name": l["kind_name"],
                            "qty": str(qty),
                            "unit_price": str(unit_price),
                            "amount": str(amount),
                            "contract_id": cid,
                        }
                    )
        cur += timedelta(days=1)

    for _, _, fname in client_files:
        with (OUT_DIR / fname).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames_by_file[fname])
            writer.writeheader()
            writer.writerows(all_rows_by_file[fname])

    generate_client_d_orders(
        rng,
        products,
        price_map,
        clients["CL-004"],
        fieldnames_by_file["거래처A_주문내역.csv"],
        all_rows_by_file,
    )


def generate_client_d_orders(
    rng: random.Random,
    products: dict[tuple[str, str], ProductMeta],
    price_map: dict[tuple[str, str], dict[date, int]],
    client_d: dict,
    fieldnames: list[str],
    existing_rows_by_file: dict[str, list[dict]],
) -> None:
    """머신러닝 및 테스트용 거래처D 주문내역(2023-11-06 ~ 2026-12-10) 생성.

    요일 패턴(월·목 발주 집중), 계절성(여름 과채류/겨울 김장·뿌리·사과감귤),
    완만한 연 성장 추세(+8%/년)를 반영해 ML 모델이 단순 기준선을 상회할 수 있게 구성한다.
    """
    used_oids_by_date: dict[str, int] = defaultdict(int)
    for rows in existing_rows_by_file.values():
        for r in rows:
            od = r["order_date"]
            seq = int(r["order_id"].rsplit("-", 1)[-1])
            if seq > used_oids_by_date[od]:
                used_oids_by_date[od] = seq

    # 거래처A/B가 실제 주문하는 품종 중 빈도 상위 20개를 거래처D 주력 품종으로 선정
    item_freq: dict[tuple[str, str], int] = defaultdict(int)
    for rows in existing_rows_by_file.values():
        for r in rows:
            item_freq[(r["item_code"], r["kind_code"])] += 1
    top_items = [
        k for k, _ in sorted(item_freq.items(), key=lambda x: (-x[1], x[0]))[:20]
    ]

    # 요일별 정기 발주 그룹 배정 (품목별 고정 요일 스케줄 -> ML 요일/시계열 학습 가능)
    # Group 0 (7개): 월·목 / Group 1 (7개): 화·금 / Group 2 (6개): 수·토
    sku_weekdays: dict[tuple[str, str], tuple[int, int]] = {}
    for idx_k, k in enumerate(top_items):
        grp = idx_k % 3
        if grp == 0:
            sku_weekdays[k] = (0, 3)
        elif grp == 1:
            sku_weekdays[k] = (1, 4)
        else:
            sku_weekdays[k] = (2, 5)

    # 요일 가중치 (월/목 강세, 토 약세, 일 휴무)
    weekday_mult = {0: 1.25, 1: 1.00, 2: 0.95, 3: 1.20, 4: 1.10, 5: 0.80}
    margin_adj = float(client_d["margin_adj"])
    d_rows: list[dict] = []

    start_date = date(2023, 11, 6)
    cur = start_date
    while cur <= DEMO_BASE_DATE:
        wd = cur.weekday()
        if wd == 6:  # 일요일 휴무
            cur += timedelta(days=1)
            continue

        # 연 +8% 완만한 성장 추세
        years_elapsed = (cur - start_date).days / 365.0
        trend_mult = 1.0 + 0.08 * years_elapsed

        # 계절성 (연간 사인파 + 월별 특성)
        doy = cur.timetuple().tm_yday
        season_wave = 1.0 + 0.18 * math.sin(2.0 * math.pi * (doy - 30) / 365.0)

        # 해당 요일에 정기 발주하는 품목 목록
        scheduled_keys = [k for k in top_items if wd in sku_weekdays[k]]
        cid = contract_id_for(cur, "CL-004")

        od_str = cur.isoformat()
        used_oids_by_date[od_str] += 1
        oid = f"ORD-{cur.strftime('%Y%m%d')}-{used_oids_by_date[od_str]:04d}"

        if cur == DEMO_BASE_DATE:
            status = "접수"
            shipped_date = ""
        elif cur == DEMO_BASE_DATE - timedelta(days=1) and rng.random() < 0.5:
            status = "접수"
            shipped_date = ""
        elif rng.random() < 0.03:
            status = "취소"
            shipped_date = ""
        else:
            status = "출고"
            lag = rng.choices([0, 1, 2], weights=[0.25, 0.65, 0.10])[0]
            shipped_date = min(cur + timedelta(days=lag), DEMO_BASE_DATE).isoformat()

        ref_date = date.fromisoformat(shipped_date) if shipped_date else cur
        # 출고일 기준 소비기한 내 마스터 가격이 있는 정기 품목 선택 (92% 확률로 정상 발주)
        chosen_keys = [
            k
            for k in scheduled_keys
            if (cur == DEMO_BASE_DATE or rng.random() < 0.92)
            and any(
                ref_date - timedelta(days=products[k].shelf_days) <= pd <= ref_date
                for pd in price_map.get(k, {})
            )
        ]
        if not chosen_keys:
            used_oids_by_date[od_str] -= 1
            cur += timedelta(days=1)
            continue

        for line_no, key in enumerate(chosen_keys, start=1):
            meta = products[key]
            base_qty = 45 + (hash(key) % 5) * 15  # 품종별 기본 발주량 (45~105kg)
            cat_season = (
                1.0 + 0.12 * math.sin(2.0 * math.pi * (doy - 120) / 365.0)
                if meta.category in ("과일", "과채")
                else 1.0 + 0.12 * math.cos(2.0 * math.pi * (doy - 320) / 365.0)
            )
            qty_raw = (
                base_qty
                * weekday_mult[wd]
                * trend_mult
                * season_wave
                * cat_season
                * rng.uniform(0.94, 1.06)
            )
            qty = max(10, int(round(qty_raw / 5.0) * 5))

            recent_prices = [
                p
                for pd, p in price_map[key].items()
                if cur - timedelta(days=14) <= pd <= cur
            ]
            if not recent_prices:
                recent_prices = [
                    p
                    for pd, p in price_map[key].items()
                    if pd <= cur
                ][-5:]
            avg_p = sum(recent_prices) / len(recent_prices)
            unit_price = round10(avg_p * (1.0 + BASE_MARGIN + margin_adj))

            d_rows.append(
                {
                    "client_id": "CL-004",
                    "name": "거래처D",
                    "order_id": oid,
                    "order_date": od_str,
                    "status": status,
                    "shipped_date": shipped_date,
                    "line_no": str(line_no),
                    "item_code": meta.item_code,
                    "kind_code": meta.kind_code,
                    "item_name": meta.item_name,
                    "kind_name": meta.kind_name,
                    "qty": str(qty),
                    "unit_price": str(unit_price),
                    "amount": str(qty * unit_price),
                    "contract_id": cid,
                }
            )
        cur += timedelta(days=1)

    with (OUT_DIR / "거래처D_주문내역.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(d_rows)


def load_demo_orders() -> tuple[
    dict[tuple[str, str], dict[date, tuple[int, int]]],
    dict[tuple[str, str], int],
]:
    shipped_by_day: dict[tuple[str, str], dict[date, tuple[int, int]]] = defaultdict(dict)
    pending_by_key: dict[tuple[str, str], int] = defaultdict(int)

    for fname in (
        "거래처A_주문내역.csv",
        "거래처B_주문내역.csv",
        "거래처C_주문내역.csv",
        "거래처D_주문내역.csv",
    ):
        with (OUT_DIR / fname).open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                key = (row["item_code"], row["kind_code"])
                qty = int(row["qty"])
                amt = int(row["amount"])
                if row["status"] == "출고":
                    if (row["order_id"], int(row["line_no"])) in EXCLUDED_UNFILLABLE_LINES:
                        continue
                    sd = date.fromisoformat(row["shipped_date"])
                    prev_q, prev_a = shipped_by_day[key].get(sd, (0, 0))
                    shipped_by_day[key][sd] = (prev_q + qty, prev_a + amt)
                elif row["status"] == "접수":
                    pending_by_key[key] += qty
    return shipped_by_day, pending_by_key


def calc_needed_qty(
    active_lots: list[Lot],
    cur: date,
    cover_end: date,
    ship_days: dict[date, tuple[int, int]],
) -> int:
    sim_qty = {id(lot): lot.current_qty for lot in active_lots if lot.current_qty > 0}
    sorted_lots = sorted(
        (lot for lot in active_lots if lot.current_qty > 0),
        key=lambda l: (l.expire_date, l.lot_id),
    )

    deficit = 0
    d = cur
    while d <= cover_end:
        demand = ship_days.get(d, (0, 0))[0]
        if demand > 0:
            rem = demand
            for lot in sorted_lots:
                if lot.expire_date < d:
                    continue
                avail = sim_qty[id(lot)]
                if avail <= 0:
                    continue
                take = min(avail, rem)
                sim_qty[id(lot)] -= take
                rem -= take
                if rem == 0:
                    break
            deficit += rem
        d += timedelta(days=1)
    return deficit


def run_inventory_simulation(
    rng: random.Random,
    products: dict[tuple[str, str], ProductMeta],
    price_map: dict[tuple[str, str], dict[date, int]],
    price_dates: dict[tuple[str, str], list[date]],
) -> dict[tuple[str, str], int]:
    """data_demo/ 주문 CSV 기준 2026-12-10까지 입고_로트.csv · 일별_판매폐기.csv 생성."""
    shipped_by_day, pending_by_key = load_demo_orders()
    target_keys = sorted(shipped_by_day.keys())

    # 시연용 쇼케이스 품종 선택:
    # 1) 12-10 당일 또는 1~2일 내 임박 로트: 12-10에 가격이 있는 short-shelf 품종 중 택2
    # 2) 재고 부족 품종: 12-10 접수량이 큰 품종 중 택2 (마지막 입고 스킵)
    pending_sorted = sorted(pending_by_key.items(), key=lambda x: (-x[1], x[0]))
    short_keys = {k for k, _ in pending_sorted[:2]}

    sim_start = min(
        max(pd for pd in price_dates[k] if pd <= min(shipped_by_day[k].keys()))
        for k in target_keys
    )

    lot_seq_by_date: dict[date, int] = defaultdict(int)
    all_lots: list[Lot] = []
    active_by_key: dict[tuple[str, str], list[Lot]] = defaultdict(list)
    daily_rows: list[dict] = []
    price_idx: dict[tuple[str, str], int] = {key: 0 for key in target_keys}

    # 12-10 당일 만료 로트를 만들기 위해 (DEMO_BASE_DATE - shelf_days)에 가격이 있는 품종 2개 확보
    expiring_candidates: list[tuple[tuple[str, str], date]] = []
    for k in target_keys:
        if k in short_keys:
            continue
        meta = products[k]
        exp_auc = DEMO_BASE_DATE - timedelta(days=meta.shelf_days)
        if exp_auc in price_map[k]:
            expiring_candidates.append((k, exp_auc))
            if len(expiring_candidates) >= 2:
                break
    expiring_inject = {k: d for k, d in expiring_candidates}

    cur = sim_start
    while cur <= DEMO_BASE_DATE:
        for key in target_keys:
            meta = products[key]
            active_lots = active_by_key[key]
            day_discarded = 0
            day_in = 0
            day_sold = 0
            day_sales_amount = 0

            # 1. 폐기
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

            # 2. 입고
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
                    DEMO_BASE_DATE,
                )
                needed = calc_needed_qty(
                    active_lots, cur, cover_end, shipped_by_day[key]
                )
                in_qty = (
                    math.ceil(needed * rng.uniform(BUFFER_MIN, BUFFER_MAX))
                    if needed > 0
                    else 0
                )

                # 재고 부족 품종: 12-10 직전 구간은 실제 출고량만 딱 맞춰 입고해 12-10 마감 재고 0kg 연출
                if key in short_keys and cur >= DEMO_BASE_DATE - timedelta(days=3):
                    in_qty = calc_needed_qty(
                        active_lots, cur, DEMO_BASE_DATE, shipped_by_day[key]
                    )
                elif key not in short_keys and cur >= DEMO_BASE_DATE - timedelta(days=2) and pending_by_key.get(key, 0) > 0:
                    # 일반 품종은 12-10 접수 주문 + 여유분을 감안해 입고
                    future_ship = sum(
                        q
                        for sd, (q, _a) in shipped_by_day[key].items()
                        if cur <= sd <= DEMO_BASE_DATE
                    )
                    cur_stock = sum(l.current_qty for l in active_lots if l.expire_date >= cur)
                    target_stock = future_ship + pending_by_key[key] + rng.randint(30, 120)
                    if cur_stock + in_qty < target_stock:
                        in_qty = target_stock - cur_stock

                # 12-10 당일 만료 로트 2건 연출
                if expiring_inject.get(key) == cur:
                    future_ship = sum(
                        q
                        for sd, (q, _a) in shipped_by_day[key].items()
                        if cur <= sd <= DEMO_BASE_DATE
                    )
                    cur_stock = sum(l.current_qty for l in active_lots if l.expire_date >= cur)
                    extra = 25 if key == expiring_candidates[0][0] else 15
                    if cur_stock + in_qty < future_ship + extra:
                        in_qty = max(in_qty, future_ship + extra - cur_stock)

                # 폐기 이력(소량) 확보
                if (
                    in_qty > 0
                    and cur < date(2026, 12, 1)
                    and rng.random() < 0.04
                ):
                    in_qty = math.ceil(in_qty * DISCARD_BUFFER)

                if in_qty > 0:
                    lot_seq_by_date[cur] += 1
                    lot_id = f"LOT-{cur.strftime('%Y%m%d')}-{lot_seq_by_date[cur]:06d}"
                    in_price = price_map[key][cur]
                    lot = Lot(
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
                    all_lots.append(lot)
                    active_lots.append(lot)
                    day_in += in_qty

            # 3. 판매(FEFO)
            if cur in shipped_by_day[key]:
                ship_qty, ship_amt = shipped_by_day[key][cur]
                rem = ship_qty
                for lot in sorted(active_lots, key=lambda l: (l.expire_date, l.lot_id)):
                    if lot.current_qty <= 0 or lot.expire_date < cur:
                        continue
                    take = min(lot.current_qty, rem)
                    lot.current_qty -= take
                    rem -= take
                    if rem == 0:
                        break
                if rem > 0:
                    raise RuntimeError(
                        f"재고 부족: {key} {cur} 부족={rem}kg (출고={ship_qty})"
                    )
                day_sold = ship_qty
                day_sales_amount = ship_amt

            # 4. 매일 일별 행 생성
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

    all_lots.sort(key=lambda lot: (lot.auction_date, lot.lot_id))
    daily_rows.sort(key=lambda r: (r["date"], r["item_code"], r["kind_code"]))

    with (OUT_DIR / "입고_로트.csv").open("w", encoding="utf-8-sig", newline="") as f:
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

    with (OUT_DIR / "일별_판매폐기.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=DAILY_HEADERS)
        writer.writeheader()
        writer.writerows(daily_rows)

    return pending_by_key


def verify_demo_csvs(pending_by_key: dict[tuple[str, str], int]) -> None:
    """data_demo/ 내 9개 CSV 스키마, BOM, 날짜 범위, 재고 흐름식, 시연 조건 검증."""
    for src_name, dst_name in [
        ("가상_거래처.csv", "가상_거래처.csv"),
        ("거래처A_주문내역.csv", "거래처A_주문내역.csv"),
        ("거래처B_주문내역.csv", "거래처B_주문내역.csv"),
        ("거래처C_주문내역.csv", "거래처C_주문내역.csv"),
        ("거래처A_주문내역.csv", "거래처D_주문내역.csv"),
        ("마스터.csv", "마스터.csv"),
        ("품종_소비기한.csv", "품종_소비기한.csv"),
        ("입고_로트.csv", "입고_로트.csv"),
        ("일별_판매폐기.csv", "일별_판매폐기.csv"),
    ]:
        src_cols = csv.DictReader((SRC_DIR / src_name).open(encoding="utf-8-sig")).fieldnames
        dst_path = OUT_DIR / dst_name
        assert dst_path.read_bytes().startswith(b"\xef\xbb\xbf"), f"BOM 누락: {dst_name}"
        with dst_path.open(encoding="utf-8-sig", newline="") as f:
            dst_cols = csv.DictReader(f).fieldnames
        assert src_cols == dst_cols, f"컬럼 불일치 {dst_name}: {dst_cols} != {src_cols}"

    shipped_by_day, _ = load_demo_orders()

    with (OUT_DIR / "입고_로트.csv").open(encoding="utf-8-sig", newline="") as f:
        lots = list(csv.DictReader(f))
    with (OUT_DIR / "일별_판매폐기.csv").open(encoding="utf-8-sig", newline="") as f:
        dailies = list(csv.DictReader(f))

    inbound_by_key_day: dict[tuple[str, str], dict[date, int]] = defaultdict(lambda: defaultdict(int))
    total_in = 0
    total_disc_lots = 0
    stock_1210: dict[tuple[str, str], int] = defaultdict(int)
    active_1210: dict[tuple[str, str], list[dict]] = defaultdict(list)

    for row in lots:
        key = (row["item_code"], row["kind_code"])
        auc = date.fromisoformat(row["auction_date"])
        exp = date.fromisoformat(row["expire_date"])
        assert auc <= DEMO_BASE_DATE
        in_q = int(row["in_qty"])
        cur_q = int(row["current_qty"])
        disc_q = int(row["discarded_qty"])
        assert in_q * int(row["in_price"]) == int(row["total_amount"])
        inbound_by_key_day[key][auc] += in_q
        total_in += in_q
        total_disc_lots += disc_q
        if cur_q > 0 and exp >= DEMO_BASE_DATE:
            stock_1210[key] += cur_q
            active_1210[key].append(row)

    daily_map: dict[tuple[str, str], dict[date, dict]] = defaultdict(dict)
    total_sold = 0
    total_disc_daily = 0
    for row in dailies:
        d = date.fromisoformat(row["date"])
        assert d <= DEMO_BASE_DATE
        key = (row["item_code"], row["kind_code"])
        sold = int(row["sold_qty"])
        disc = int(row["discarded_qty"])
        end_s = int(row["end_stock_qty"])
        daily_map[key][d] = {"sold": sold, "amt": int(row["sales_amount"]), "disc": disc, "end": end_s}
        total_sold += sold
        total_disc_daily += disc

    assert total_disc_lots == total_disc_daily
    assert set(daily_map.keys()) == set(shipped_by_day.keys())

    global_start = min(d for days in daily_map.values() for d in days)
    expected_days = (DEMO_BASE_DATE - global_start).days + 1

    for key in sorted(daily_map.keys()):
        all_days = sorted(daily_map[key].keys())
        assert all_days[0] == global_start and all_days[-1] == DEMO_BASE_DATE and len(all_days) == expected_days
        prev_end = 0
        for d in all_days:
            rec = daily_map[key][d]
            day_in = inbound_by_key_day[key].get(d, 0)
            assert prev_end + day_in - rec["sold"] - rec["disc"] == rec["end"]
            prev_end = rec["end"]
        assert daily_map[key][DEMO_BASE_DATE]["end"] == stock_1210[key]

    expiring_lots = [
        r
        for k in active_1210
        for r in active_1210[k]
        if 0 <= (date.fromisoformat(r["expire_date"]) - DEMO_BASE_DATE).days <= 2
    ]
    short_products = [
        (k, pending_by_key[k], stock_1210[k])
        for k in pending_by_key
        if pending_by_key[k] > stock_1210[k]
    ]

    print(f"시연용 CSV 생성 및 검증 완료 ({OUT_DIR})")
    print(f"- 기준일: {DEMO_BASE_DATE.isoformat()} / 품종: {len(daily_map)}개 / 일수: {expected_days}일")
    print(f"- 입고_로트.csv: {len(lots):,}행 / 일별_판매폐기.csv: {len(dailies):,}행")
    print(f"- 총 입고: {total_in:,}kg / 총 판매: {total_sold:,}kg / 총 폐기: {total_disc_daily:,}kg")
    print(f"- 12-10 임박 로트(0~2일): {len(expiring_lots)}건 / 12-10 재고 부족 품종: {len(short_products)}개")


def main() -> None:
    rng = random.Random(SEED)
    products = load_products()
    clients = build_clients_and_shelf_life()
    price_map, price_dates = extend_master_csv(rng)
    extend_orders(rng, products, price_map, clients)
    pending = run_inventory_simulation(rng, products, price_map, price_dates)
    verify_demo_csvs(pending)


if __name__ == "__main__":
    main()
