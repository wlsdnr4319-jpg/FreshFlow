"""개발용 DB 나머지 적재 (팀 스크립트가 안 넣는 것): 운영 설정·계정·계약 상세·입고 로트·일별 집계.

build_demo_db.py 가 마스터·거래처·주문을 넣은 뒤 부른다 (직접 실행: python dev_db/dev_seed.py data_demo 2026-12-10).
계약가는 모델 없이(P̂2 = P7, 완충분 0) REQ-11 식으로 계산한다.
shortcut: 가격 예측(price_forecast)·판매 예측(sales_forecast)은 넣지 않는다 (dev_seed_forecast.py 가 임시값).
"""
import csv
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "data_demo")
BASE_DATE = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date(2026, 12, 10)
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import insert, select, text  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.database import engine  # noqa: E402
from app.models import Account, AuctionPrice, Client, DailySales, InventoryLot, PriceContract, PriceContractLine, Setting  # noqa: E402
from app.models.price_forecast import PriceForecast  # noqa: E402
from app.services.price_contract_service import calculate_recommended_price, ordered_product_keys  # noqa: E402

BASE_MARGIN, MIN_MARGIN, SAFETY_RATE = Decimal("0.25"), Decimal("0.10"), Decimal("0.05")
DEV_PASSWORD = "pass1234"  # 개발용. 실제 시연 DB 에는 쓰지 않는다
CONTRACT_START, CYCLE = date(2023, 11, 6), 14


def round10(n):
    return int((n / 10 + Decimal("0.5")).__floor__() * 10)


def csv_rows(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def contract_lines(db, contract_id, client_id, margin, ref_date, valid_from):
    """ref_date 기준 최근 7일 경락가가 있는 품종 중 거래처가 최근 4주 동안 주문한 품종 → 추천가 줄."""
    ordered = ordered_product_keys(db, client_id, ref_date) or ordered_product_keys(db, None, ref_date)
    rows = db.execute(
        select(AuctionPrice.item_code, AuctionPrice.kind_code, AuctionPrice.price).where(
            AuctionPrice.price_date > ref_date - timedelta(days=7), AuctionPrice.price_date <= ref_date
        )
    ).all()
    forecasts = {(f.item_code, f.kind_code): f for f in db.execute(  # Core 연결이라 칸을 직접 고른다
        select(PriceForecast.item_code, PriceForecast.kind_code, PriceForecast.pred_price, PriceForecast.buffer_rate,
               PriceForecast.use_model, PriceForecast.volatile).where(PriceForecast.base_date == ref_date))}
    by = {}
    for item, kind, price in rows:
        by.setdefault((item, kind), []).append(Decimal(price))
    lines = []
    for (item, kind), prices in sorted(by.items()):
        if ordered and (item, kind) not in ordered:
            continue
        p7 = round(sum(prices) / len(prices))
        f = forecasts.get((item, kind))
        if f:  # 모델 예측값이 있으면 화면 계약 초안과 같은 계산 (P̂2·완충분)
            c = calculate_recommended_price(p7=Decimal(p7), pred_price=f.pred_price, buffer_rate=f.buffer_rate,
                                            use_model=f.use_model, volatile=f.volatile, base_margin=margin,
                                            margin_adj=Decimal("0"), min_margin=MIN_MARGIN)
            price = dict(pred_price=c.pred_price, buffer_rate=c.buffer_rate, base_cost=c.base_cost,
                         suggested_price=c.suggested_price, volatile=c.volatile)
        else:
            suggested = round10(max(Decimal(p7) * (1 + margin), Decimal(p7) * Decimal("1.1")))
            price = dict(pred_price=None, buffer_rate=Decimal("0"), base_cost=p7, suggested_price=suggested, volatile=0)
        lines.append(dict(contract_id=contract_id, item_code=item, kind_code=kind, valid_from=valid_from,
                          recent_price=p7, **price, unit_price=price["suggested_price"], reason=None,
                          changed_by=None, is_active=1, changed_at=datetime.combine(ref_date, datetime.min.time())))
    return lines


def main():
    with engine.begin() as db:
        require_empty = db.execute(select(Account.account_id).limit(1)).first()
        if require_empty:
            sys.exit("account 에 이미 행이 있습니다. 새 DB 에서만 실행합니다")

        db.execute(insert(Setting), [dict(id=1, base_margin=BASE_MARGIN, min_margin=MIN_MARGIN, safety_rate=SAFETY_RATE,
                                          contract_start=CONTRACT_START, base_date=BASE_DATE)])

        clients = db.execute(select(Client.client_id, Client.manager, Client.margin_adj, Client.created_date)).all()
        now = datetime.combine(BASE_DATE, datetime.min.time())
        accounts = [dict(account_id="AD-001", login_id="admin", password_hash=hash_password(DEV_PASSWORD),
                         role="admin", name="관리자", client_id=None, created_at=now)]
        logins = {r["client_id"]: r.get("login_id") for r in csv_rows("가상_거래처.csv")}
        for i, (cid, manager, _, _) in enumerate(clients, start=1):
            accounts.append(dict(account_id=f"US-{i:03d}", login_id=logins.get(cid) or f"client_{chr(96 + i)}",
                                 password_hash=hash_password(DEV_PASSWORD), role="user", name=manager,
                                 client_id=cid, created_at=now))
        db.execute(insert(Account), accounts)

        # 기준일이 든 기간의 확정 계약 + 다음 기간이 3일 안에 시작하면 그 초안 (10-30 → 10-19~11-01 확정, 11-02 초안)
        cur_start = CONTRACT_START + timedelta(days=(BASE_DATE - CONTRACT_START).days // CYCLE * CYCLE)
        cur_end = cur_start + timedelta(days=CYCLE - 1)
        next_start = cur_end + timedelta(days=1)
        make_drafts = (next_start - BASE_DATE).days <= 3
        existing = {r[0] for r in db.execute(select(PriceContract.contract_id))}
        headers, lines = [], []
        for cid, _, adj, created in clients:
            if created > BASE_DATE:  # 기준일 뒤에 등록되는 거래처 (시연 DB 는 그날 들어옴)
                continue
            margin = BASE_MARGIN + Decimal(adj)
            start = max(cur_start, created)
            cur_id = f"CT-{start:%Y%m%d}-{cid.replace('-', '')}"
            if cur_id not in existing:
                headers.append(dict(contract_id=cur_id, client_id=cid, start_date=start, end_date=cur_end, status="확정",
                                    confirmed_by="AD-001", confirmed_at=datetime.combine(start, datetime.min.time())))
            lines += contract_lines(db, cur_id, cid, margin, start - timedelta(days=3) if start == cur_start else start, start)
            # 바로 전 계약(주문 적재기가 만든 빈 확정 계약)에도 줄을 넣는다: user 화면의 '지난 계약 대비' 비교용
            prev_start = cur_start - timedelta(days=CYCLE)
            prev_id = f"CT-{prev_start:%Y%m%d}-{cid.replace('-', '')}"
            if prev_id in existing:
                lines += contract_lines(db, prev_id, cid, margin, prev_start - timedelta(days=3), prev_start)
            if not make_drafts:
                continue
            next_id = f"CT-{next_start:%Y%m%d}-{cid.replace('-', '')}"
            headers.append(dict(contract_id=next_id, client_id=cid, start_date=next_start,
                                end_date=next_start + timedelta(days=13), status="초안", confirmed_by=None, confirmed_at=None))
            lines += contract_lines(db, next_id, cid, margin, BASE_DATE, next_start)
        if headers:
            db.execute(insert(PriceContract), headers)
        db.execute(insert(PriceContractLine), lines)

        lots = [dict(lot_id=r["lot_id"], item_code=r["item_code"], kind_code=r["kind_code"], auction_date=r["auction_date"],
                     expire_date=r["expire_date"], in_qty=int(r["in_qty"]), in_price=int(r["in_price"]),
                     total_amount=int(r["total_amount"]), current_qty=int(r["current_qty"]),
                     discarded_qty=int(r["discarded_qty"]), discarded_date=r["discarded_date"] or None)
                for r in csv_rows("입고_로트.csv") if r["auction_date"] <= str(BASE_DATE)]
        for i in range(0, len(lots), 1000):
            db.execute(insert(InventoryLot), lots[i:i + 1000])

        daily = [dict(item_code=r["item_code"], kind_code=r["kind_code"], sales_date=r["date"], sold_qty=int(r["sold_qty"]),
                      sales_amount=int(r["sales_amount"]), discarded_qty=int(r["discarded_qty"]),
                      end_stock_qty=int(r["end_stock_qty"]))
                 for r in csv_rows("일별_판매폐기.csv") if r["date"] <= str(BASE_DATE)]
        for i in range(0, len(daily), 2000):
            db.execute(insert(DailySales), daily[i:i + 2000])

        print(f"setting 1, account {len(accounts)}, price_contract +{len(headers)}, price_contract_line {len(lines)}, "
              f"inventory_lot {len(lots)}, daily_sales {len(daily)}")
        print(db.execute(text("select contract_id, status, count(*) from price_contract_line join price_contract using (contract_id) "
                              "group by contract_id, status order by contract_id")).all())


if __name__ == "__main__":
    main()
