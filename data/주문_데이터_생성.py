"""data/ 폴더의 가상 거래처·주문 CSV(2023-11-06 ~ 2026-12-07) 생성 스크립트.

특징:
- 도매시장 실제 박스 무게(4~20kg) 기반의 현실적인 품목군별 주문량(브로콜리 8~45kg 등)
- 요일·계절성·명절·김장·행사 스파이크·거래처C 1년 성장 추세를 반영한 다이내믹한 패턴
- 거래처A(3년+), 거래처B(3년+ 대량), 거래처C(2025-12-01 등록, 1년 거래) 모두 기존 ML 59개 SKU 기반
- 모든 출고·주문이 data/마스터.csv 소비기한 내 경락가를 만족하여 입고 불능 예외 0건 보장
"""

from __future__ import annotations

import csv
import math
import random
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
SEED = 20261207

CONTRACT_START = date(2023, 11, 6)
BASE_DATE = date(2026, 12, 7)
BASE_MARGIN = 0.25

CLIENT_HEADERS = [
    "client_id", "name", "manager", "phone", "address",
    "login_id", "margin_adj", "active", "created_date",
]

ORDER_HEADERS = [
    "client_id", "name", "order_id", "order_date", "status", "shipped_date",
    "line_no", "item_code", "kind_code", "item_name", "kind_name",
    "qty", "unit_price", "amount", "contract_id",
]

HOLIDAYS = (
    date(2024, 2, 10),
    date(2024, 9, 17),
    date(2025, 1, 29),
    date(2025, 10, 6),
    date(2026, 2, 17),
    date(2026, 9, 25),
)
HOLIDAY_PRE_DAYS = {
    h - timedelta(days=d)
    for h in HOLIDAYS
    for d in range(1, 8)
}

SUMMER_PEAK = {
    ("221", "00"), ("223", "02"), ("214", "02"),
    ("225", "00"), ("422", "01"), ("251", "00"), ("257", "00"),
}
WINTER_PEAK = {
    ("415", "00"), ("279", "00"), ("215", "00"),
    ("J1102", "00"), ("151", "00"), ("213", "00"),
}
KIMJANG_ITEMS = {
    ("279", "00"), ("215", "00"), ("J1102", "00"),
    ("258", "01"), ("258", "03"), ("258", "05"), ("J1013", "00"),
}
FRUIT_ITEMS = {
    ("221", "00"), ("411", "05"), ("412", "01"), ("414", "07"),
    ("414", "12"), ("415", "00"), ("418", "02"), ("420", "02"),
    ("421", "02"), ("422", "01"), ("424", "00"), ("257", "00"),
}
SHORTAGE_SHOWCASE_KEYS = {("280", "00"), ("223", "02")}

SKU_TIERS: dict[tuple[str, str], str] = {
    # heavy
    ("151", "00"): "heavy", ("152", "00"): "heavy", ("152", "01"): "heavy",
    ("212", "00"): "heavy", ("212", "98"): "heavy", ("232", "00"): "heavy",
    ("232", "01"): "heavy", ("245", "00"): "heavy", ("245", "10"): "heavy",
    ("279", "00"): "heavy", ("J1102", "00"): "heavy", ("J0902", "00"): "heavy",
    ("221", "00"): "heavy",
    # medium
    ("223", "02"): "medium", ("225", "00"): "medium", ("251", "00"): "medium",
    ("257", "00"): "medium", ("411", "05"): "medium", ("412", "01"): "medium",
    ("414", "07"): "medium", ("414", "12"): "medium", ("415", "00"): "medium",
    ("418", "02"): "medium", ("420", "02"): "medium", ("421", "02"): "medium",
    ("422", "01"): "medium",
    # light
    ("213", "00"): "light", ("214", "02"): "light", ("215", "00"): "light",
    ("252", "00"): "light", ("254", "00"): "light", ("280", "00"): "light",
    ("280", "98"): "light", ("315", "00"): "light", ("315", "01"): "light",
    ("317", "00"): "light", ("J1013", "00"): "light", ("J1016", "00"): "light",
    ("J1017", "00"): "light", ("J1304", "00"): "light", ("J1305", "00"): "light",
    ("J1312", "00"): "light", ("J1406", "00"): "light", ("J1702", "00"): "light",
    ("J1706", "00"): "light",
    # spice
    ("242", "02"): "spice", ("242", "03"): "spice", ("258", "01"): "spice",
    ("258", "03"): "spice", ("258", "05"): "spice", ("424", "00"): "spice",
}

TIER_BOUNDS = {
    "CL-001": {
        "heavy": (28, 56, 95),
        "medium": (14, 32, 55),
        "light": (8, 18, 35),
        "spice": (5, 12, 25),
    },
    "CL-002": {
        "heavy": (55, 115, 200),
        "medium": (26, 56, 95),
        "light": (14, 32, 65),
        "spice": (9, 22, 40),
    },
    "CL-003": {
        "heavy": (22, 45, 80),
        "medium": (12, 26, 45),
        "light": (7, 16, 30),
        "spice": (4, 12, 22),
    },
}

CLIENTS = [
    {
        "client_id": "CL-001",
        "name": "거래처A",
        "manager": "담당자A",
        "phone": "010-0000-0001",
        "address": "서울시 송파구",
        "login_id": "client_a",
        "margin_adj": "0.03",
        "active": "1",
        "created_date": "2023-11-01",
        "order_start": date(2023, 11, 6),
        "primary_dows": {0: 1.12, 2: 1.00, 4: 1.12},
        "secondary_dows": {1: 0.75, 3: 0.75},
        "primary_prob": 0.85,
        "secondary_prob": 0.18,
        "line_range": (6, 12),
        "skus": [
            ("152", "00"), ("212", "00"), ("232", "00"), ("245", "10"), ("221", "00"),
            ("422", "01"), ("411", "05"), ("412", "01"), ("415", "00"), ("414", "07"),
            ("418", "02"), ("420", "02"), ("421", "02"), ("251", "00"),
            ("280", "98"), ("214", "02"), ("254", "00"), ("213", "00"), ("315", "00"),
            ("315", "01"), ("317", "00"), ("J1706", "00"), ("J1013", "00"),
            ("258", "03"), ("242", "03"),
        ],
    },
    {
        "client_id": "CL-002",
        "name": "거래처B",
        "manager": "담당자B",
        "phone": "010-0000-0002",
        "address": "경기도 성남시",
        "login_id": "client_b",
        "margin_adj": "-0.02",
        "active": "1",
        "created_date": "2023-11-02",
        "order_start": date(2023, 11, 6),
        "primary_dows": {0: 1.15, 1: 1.00, 3: 1.08, 4: 1.15},
        "secondary_dows": {2: 0.75, 5: 0.75},
        "primary_prob": 0.90,
        "secondary_prob": 0.22,
        "line_range": (9, 17),
        "skus": [
            ("151", "00"), ("152", "00"), ("152", "01"), ("212", "00"), ("212", "98"),
            ("245", "00"), ("232", "00"), ("232", "01"), ("279", "00"), ("J1102", "00"),
            ("J0902", "00"), ("221", "00"),
            ("223", "02"), ("225", "00"), ("422", "01"), ("411", "05"), ("412", "01"),
            ("415", "00"), ("414", "12"), ("418", "02"), ("257", "00"),
            ("280", "00"), ("280", "98"), ("215", "00"), ("252", "00"), ("J1304", "00"),
            ("J1305", "00"), ("J1312", "00"), ("J1016", "00"), ("J1017", "00"),
            ("J1702", "00"), ("317", "00"),
            ("242", "02"), ("242", "03"), ("258", "01"), ("424", "00"),
        ],
    },
    {
        "client_id": "CL-003",
        "name": "거래처C",
        "manager": "담당자C",
        "phone": "010-0000-0003",
        "address": "경기도 고양시",
        "login_id": "client_c",
        "margin_adj": "0.0",
        "active": "1",
        "created_date": "2025-12-01",
        "order_start": date(2025, 12, 1),
        "primary_dows": {1: 1.00, 3: 1.15, 5: 1.15},
        "secondary_dows": {0: 0.75, 4: 0.75},
        "primary_prob": 0.85,
        "secondary_prob": 0.18,
        "line_range": (5, 10),
        "skus": [
            ("151", "00"), ("152", "00"), ("212", "00"), ("245", "00"), ("232", "00"),
            ("223", "02"), ("225", "00"), ("422", "01"), ("411", "05"), ("415", "00"),
            ("280", "00"), ("214", "02"), ("213", "00"), ("254", "00"), ("315", "00"),
            ("J1702", "00"), ("J1406", "00"), ("J1016", "00"),
            ("258", "05"), ("242", "03"),
        ],
    },
]


def round10(val: float) -> int:
    return int(round(val / 10.0) * 10)


def load_products() -> dict[tuple[str, str], dict]:
    products: dict[tuple[str, str], dict] = {}
    with (DATA_DIR / "품종_소비기한.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (row["item_code"].strip(), row["kind_code"].strip())
            products[key] = {
                "item_name": row["item_name"].strip(),
                "kind_name": row["kind_name"].strip(),
                "shelf_days": int(row["shelf_days"]),
            }
    return products


def load_master_prices(target_keys: set[tuple[str, str]]):
    price_map: dict[tuple[str, str], dict[date, int]] = defaultdict(dict)
    with (DATA_DIR / "마스터.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (row["item_code"].strip(), row["kind_code"].strip())
            if key not in target_keys:
                continue
            d = date.fromisoformat(row["date"].strip())
            if d <= BASE_DATE:
                price_map[key][d] = int(row["price"])
    sorted_dates = {k: sorted(v.keys()) for k, v in price_map.items()}
    return price_map, sorted_dates


def has_auction_price_within_shelf(
    sorted_dates: list[date], target_day: date, shelf_days: int
) -> bool:
    idx = bisect_right(sorted_dates, target_day) - 1
    if idx < 0:
        return False
    return (target_day - sorted_dates[idx]).days <= shelf_days


def lookup_unit_price(
    price_map: dict[date, int], sorted_dates: list[date], order_day: date, margin_adj: float
) -> int:
    idx = bisect_right(sorted_dates, order_day) - 1
    if idx < 0:
        raise ValueError(f"주문일 이전 경락가 없음: {order_day}")
    start = order_day - timedelta(days=6)
    recent = [price_map[d] for d in sorted_dates[max(0, idx - 7):idx + 1] if d >= start]
    p7 = sum(recent) / len(recent) if recent else price_map[sorted_dates[idx]]
    return max(10, round10(p7 * (1.0 + BASE_MARGIN + margin_adj)))


def contract_id_for(client_id: str, order_day: date) -> str:
    elapsed = (order_day - CONTRACT_START).days
    cycle_start = CONTRACT_START + timedelta(days=(elapsed // 14) * 14)
    return f"CT-{cycle_start:%Y%m%d}-{client_id.replace('-', '')}"


def seasonal_factor(key: tuple[str, str], d: date) -> float:
    m = d.month
    if key in SUMMER_PEAK:
        if 6 <= m <= 8:
            return 1.45
        if m in (12, 1, 2):
            return 0.60
        return 0.95
    if key in WINTER_PEAK:
        if m in (11, 12, 1, 2):
            return 1.45
        if 6 <= m <= 8:
            return 0.62
        return 0.95
    doy = d.timetuple().tm_yday
    phase = (hash(key) % 360) * math.pi / 180.0
    return 1.0 + 0.14 * math.sin(2.0 * math.pi * doy / 365.25 + phase)


def dynamic_qty(
    rng: random.Random,
    client: dict,
    key: tuple[str, str],
    d: date,
    dow_mult: float,
    sku_base: dict[tuple[str, str], float],
    event_mult: float,
) -> int:
    cid = client["client_id"]
    tier = SKU_TIERS[key]
    low, high, hard_cap = TIER_BOUNDS[cid][tier]

    qty = sku_base[key] * dow_mult * seasonal_factor(key, d) * event_mult
    if d in HOLIDAY_PRE_DAYS:
        qty *= 1.55 if key in FRUIT_ITEMS else 1.40
    if d.month == 11 and 10 <= d.day <= 30 and key in KIMJANG_ITEMS:
        qty *= 1.45
    if cid == "CL-003":
        progress = min(1.0, max(0.0, (d - client["order_start"]).days / 365.0))
        qty *= 0.75 + 0.40 * progress

    noise = min(1.38, max(0.72, math.exp(rng.gauss(0.0, 0.16))))
    qty *= noise
    rounded = int(round(qty))
    return max(max(2, low // 3), min(hard_cap, rounded))


def main():
    rng = random.Random(SEED)
    products = load_products()
    all_keys = {key for c in CLIENTS for key in c["skus"]}
    assert all(k in products for k in all_keys), "품종_소비기한 누락 키 존재"
    assert all(k in SKU_TIERS for k in all_keys), "SKU_TIERS 누락 키 존재"

    price_map, sorted_dates = load_master_prices(all_keys)

    # 1. 가상_거래처.csv 저장
    with (DATA_DIR / "가상_거래처.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CLIENT_HEADERS)
        writer.writeheader()
        for c in CLIENTS:
            writer.writerow({h: c[h] for h in CLIENT_HEADERS})

    # 2. 품종별 고정 기준량(rng 초기화)
    sku_base_by_client: dict[str, dict[tuple[str, str], float]] = {}
    for c in CLIENTS:
        cid = c["client_id"]
        sku_base_by_client[cid] = {
            k: rng.uniform(TIER_BOUNDS[cid][SKU_TIERS[k]][0], TIER_BOUNDS[cid][SKU_TIERS[k]][1])
            for k in c["skus"]
        }

    rows_by_client: dict[str, list[dict]] = {c["client_id"]: [] for c in CLIENTS}
    seq_by_date: dict[date, int] = defaultdict(int)

    # 날짜 순으로 3개 거래처 주문을 생성해 일별 order_id 일련번호 유지
    start_date = min(c["order_start"] for c in CLIENTS)
    cur = start_date
    while cur <= BASE_DATE:
        dow = cur.weekday()
        if dow == 6:  # 일요일 휴무
            cur += timedelta(days=1)
            continue

        for c in CLIENTS:
            if cur < c["order_start"]:
                continue
            cid = c["client_id"]
            margin_adj = float(c["margin_adj"])

            if cur == BASE_DATE:
                # 시연 기준일 당일 접수 주문 (거래처별 1건)
                is_primary = True
                dow_mult = 1.0
                forced_status = "접수"
            elif dow in c["primary_dows"]:
                if rng.random() > c["primary_prob"]:
                    continue
                is_primary = True
                dow_mult = c["primary_dows"][dow]
                forced_status = None
            elif dow in c["secondary_dows"]:
                if rng.random() > c["secondary_prob"]:
                    continue
                is_primary = False
                dow_mult = c["secondary_dows"][dow]
                forced_status = None
            else:
                continue

            event_mult = 1.35 if rng.random() < 0.05 else 1.0

            if forced_status is not None:
                status = "접수"
                shipped_date = None
            elif rng.random() < 0.04:
                status = "취소"
                shipped_date = None
            else:
                status = "출고"
                # 대부분 당일 출고, 일부(+1일, 일요일 제외) 익일 출고
                offset = 1 if (rng.random() < 0.15 and cur + timedelta(days=1) <= BASE_DATE and (cur + timedelta(days=1)).weekday() != 6) else 0
                shipped_date = cur + timedelta(days=offset)

            target_day = shipped_date if status == "출고" else cur

            # 선택 가능한 품종 필터 (소비기한 내 경락가 존재 + 주문일 기준 마스터 가격 존재)
            eligible = [
                k for k in c["skus"]
                if bisect_right(sorted_dates[k], cur) > 0
                and has_auction_price_within_shelf(sorted_dates[k], target_day, products[k]["shelf_days"])
            ]
            # 재고 부족 시연 품종은 12-07 출고에서 제외해 당일 접수 주문 대비 재고 부족 유지
            if status == "출고" and cur >= BASE_DATE - timedelta(days=1):
                eligible = [k for k in eligible if k not in SHORTAGE_SHOWCASE_KEYS]
            if not eligible:
                continue

            lo_n, hi_n = c["line_range"]
            if not is_primary:
                lo_n = max(3, lo_n // 2)
                hi_n = max(lo_n + 1, hi_n // 2)
            n_lines = min(len(eligible), rng.randint(lo_n, hi_n))

            chosen: list[tuple[str, str]] = []
            if cur == BASE_DATE:
                # 12-07 접수 주문에는 부족 쇼케이스 품종을 우선 포함
                for sk in ("280", "00"), ("223", "02"):
                    if sk in eligible and sk not in chosen:
                        chosen.append(sk)
            # 12-04/12-05/12-07 최근 구간에 쇼케이스 버섯·방울토마토 출고 기록 확보
            if status == "출고" and cur >= date(2026, 12, 1):
                for sk in ("J1706", "00"), ("422", "01"), ("J1702", "00"), ("151", "00"), ("245", "00"):
                    if sk in eligible and sk not in chosen and len(chosen) < n_lines:
                        chosen.append(sk)

            remaining = [k for k in eligible if k not in chosen]
            need = max(0, n_lines - len(chosen))
            if need > 0 and remaining:
                weights = [
                    seasonal_factor(k, cur) * (1.2 if SKU_TIERS[k] in ("heavy", "medium") else 0.9)
                    for k in remaining
                ]
                picked = set()
                while len(picked) < min(need, len(remaining)):
                    picked.add(rng.choices(remaining, weights=weights, k=1)[0])
                chosen.extend(sorted(picked))

            if not chosen:
                continue

            seq_by_date[cur] += 1
            oid = f"ORD-{cur:%Y%m%d}-{seq_by_date[cur]:04d}"
            cid_contract = contract_id_for(cid, cur)
            ship_str = shipped_date.isoformat() if shipped_date else ""

            for line_no, key in enumerate(chosen, 1):
                meta = products[key]
                qty = dynamic_qty(rng, c, key, cur, dow_mult, sku_base_by_client[cid], event_mult)
                unit_price = lookup_unit_price(price_map[key], sorted_dates[key], cur, margin_adj)
                rows_by_client[cid].append({
                    "client_id": cid,
                    "name": c["name"],
                    "order_id": oid,
                    "order_date": cur.isoformat(),
                    "status": status,
                    "shipped_date": ship_str,
                    "line_no": line_no,
                    "item_code": key[0],
                    "kind_code": key[1],
                    "item_name": meta["item_name"],
                    "kind_name": meta["kind_name"],
                    "qty": qty,
                    "unit_price": unit_price,
                    "amount": qty * unit_price,
                    "contract_id": cid_contract,
                })

        cur += timedelta(days=1)

    for c in CLIENTS:
        cid = c["client_id"]
        out_path = DATA_DIR / f"{c['name']}_주문내역.csv"
        rows = rows_by_client[cid]
        with out_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=ORDER_HEADERS)
            writer.writeheader()
            writer.writerows(rows)
        n_orders = len({r["order_id"] for r in rows})
        qtys = [r["qty"] for r in rows]
        print(
            f"{out_path.name}: {n_orders:,}건 / {len(rows):,}줄 / "
            f"기간 {rows[0]['order_date']} ~ {rows[-1]['order_date']} / "
            f"수량 min={min(qtys)}, max={max(qtys)}kg"
        )


if __name__ == "__main__":
    main()
