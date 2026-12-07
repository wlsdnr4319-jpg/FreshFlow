"""시연 DB 를 시작 기준일 시점으로 맞추고, 그 뒤 데이터는 demo_stage_* 에 넣어 둔다.

build_demo_db.py 가 data_demo 전체(~12-10)를 넣은 뒤 부른다. 날짜를 넘기면
backend/app/services/demo_replay_service.py 가 stage 에서 하루씩 꺼내 실제 출고·폐기 코드로 처리한다.

- 경락가: 시작일 뒤는 stage 로
- 주문: 시작일 뒤 주문은 stage 로. 시작일까지 주문 중 출고일이 시작일 뒤면 접수로 돌리고 출고 예정을 stage 로
- 계약: 시작일 뒤에 시작하는 계약은 지움 (날짜를 넘기면 갱신 초안 → 자동 확정으로 생김)
- 시작일 계약 기간의 주문은 그 계약가로 다시 매김 (계약에 없는 품종 줄은 뺌)
- 입고 로트: CSV 의 남은 수량은 12-10 값이라, 생성기와 같은 방식(품종별 하루 출고량을 소비기한 빠른 로트부터)으로
  시작일까지 다시 계산한다. 12-10 까지 돌려 CSV 와 같은지 먼저 확인한다
실행: python dev_db/demo_rewind.py data_demo 2026-11-16
"""
import csv
import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "data_demo")
START = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date(2026, 11, 16)
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import delete, insert, select, text, update  # noqa: E402

from app.database import engine  # noqa: E402
from app.models import (  # noqa: E402
    Account, AuctionPrice, Client, CustomerOrder, InventoryLot, OrderLine, PriceContract, PriceContractLine,
)
from app.services.demo_replay_service import (  # noqa: E402
    stage_client, stage_lot, stage_metadata, stage_order, stage_price, stage_ship,
)


def csv_rows(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def order_rows():
    rows = []
    for path in sorted(DATA.glob("거래처*_주문내역.csv")):
        rows += csv_rows(path.name)
    return rows


def simulate_lots(lots, orders, until):
    """생성기와 같은 규칙으로 until 날 끝 시점 로트 상태 {lot_id: (남은 양, 폐기량, 폐기일)}.

    하루 순서: 소비기한 지난 로트 폐기 → 그날 경매 로트 입고 → 품종별 그날 출고량을 (소비기한, 로트 번호) 순으로 차감.
    """
    state = {r["lot_id"]: [0, 0, None] for r in lots}
    arrive = defaultdict(list)
    for r in lots:
        arrive[date.fromisoformat(r["auction_date"])].append(r)
    shipped = defaultdict(lambda: defaultdict(int))
    for r in orders:
        if r["status"] == "출고":
            shipped[date.fromisoformat(r["shipped_date"])][(r["item_code"], r["kind_code"])] += int(r["qty"])
    active = defaultdict(list)  # 품종 → 로트 행
    day = min(arrive)
    while day <= until:
        for rows in active.values():
            for r in rows:
                s = state[r["lot_id"]]
                if s[0] > 0 and r["expire_date"] < day.isoformat():
                    s[1], s[0], s[2] = s[0], 0, day
        for r in arrive[day]:
            state[r["lot_id"]][0] = int(r["in_qty"])
            active[(r["item_code"], r["kind_code"])].append(r)
        for key, qty in shipped[day].items():
            for r in sorted(active[key], key=lambda r: (r["expire_date"], r["lot_id"])):
                s = state[r["lot_id"]]
                if qty == 0:
                    break
                if s[0] <= 0 or r["expire_date"] < day.isoformat():
                    continue
                take = min(qty, s[0])
                s[0] -= take
                qty -= take
        day += timedelta(days=1)
    return state


def main():
    lots = csv_rows("입고_로트.csv")
    orders = order_rows()
    end = max(date.fromisoformat(r["auction_date"]) for r in lots)
    check = simulate_lots(lots, orders, end)
    wrong = [r["lot_id"] for r in lots if check[r["lot_id"]][:2] != [int(r["current_qty"]), int(r["discarded_qty"])]]
    assert not wrong, f"재계산한 로트 상태가 CSV 와 다릅니다 ({len(wrong)}건, 예: {wrong[:3]})"
    state = simulate_lots(lots, orders, START)
    start_s = START.isoformat()

    with engine.begin() as db:
        base = db.execute(text("select base_date from setting where id = 1")).scalar_one()
        assert base == START, f"setting.base_date 가 {base} 입니다. dev_seed 를 {START} 로 돌린 뒤 실행하세요"
        stage_metadata.drop_all(db)
        stage_metadata.create_all(db)

        # 시작일 뒤에 등록되는 거래처: 계정과 함께 stage 로 (그날 거래처 등록처럼 들어옴)
        for client in db.execute(select(Client.__table__).where(Client.created_date > START)).mappings().all():
            account = db.execute(select(Account.__table__).where(Account.client_id == client["client_id"])).mappings().first()
            db.execute(insert(stage_client).values(
                client_id=client["client_id"], created_date=client["created_date"],
                client_row=json.dumps(dict(client), default=str, ensure_ascii=False),
                account_row=json.dumps(dict(account), default=str, ensure_ascii=False) if account else None))
            db.execute(delete(Account).where(Account.client_id == client["client_id"]))
            db.execute(delete(Client).where(Client.client_id == client["client_id"]))

        # 경락가
        db.execute(insert(stage_price).from_select(
            ["item_code", "kind_code", "price_date", "price"],
            select(AuctionPrice.item_code, AuctionPrice.kind_code, AuctionPrice.price_date, AuctionPrice.price)
            .where(AuctionPrice.price_date > START)))
        db.execute(delete(AuctionPrice).where(AuctionPrice.price_date > START))

        # 주문
        future = [r for r in orders if r["order_date"] > start_s]
        for i in range(0, len(future), 2000):
            db.execute(insert(stage_order), [dict(
                order_id=r["order_id"], line_no=int(r["line_no"]), client_id=r["client_id"], order_date=r["order_date"],
                status=r["status"], ship_date=r["shipped_date"] or None, item_code=r["item_code"],
                kind_code=r["kind_code"], qty=int(r["qty"])) for r in future[i:i + 2000]])
        future_ids = select(CustomerOrder.order_id).where(CustomerOrder.order_date > START)
        db.execute(delete(OrderLine).where(OrderLine.order_id.in_(future_ids)))
        db.execute(delete(CustomerOrder).where(CustomerOrder.order_date > START))
        later = {r["order_id"]: r["shipped_date"] for r in orders
                 if r["order_date"] <= start_s and r["status"] == "출고" and r["shipped_date"] > start_s}
        if later:
            db.execute(insert(stage_ship), [dict(order_id=o, ship_date=d) for o, d in later.items()])
            db.execute(update(CustomerOrder).where(CustomerOrder.order_id.in_(later))
                       .values(status="접수", shipped_date=None))

        # 계약: 시작일 뒤 계약 지움
        future_contracts = select(PriceContract.contract_id).where(PriceContract.start_date > START)
        db.execute(delete(PriceContractLine).where(PriceContractLine.contract_id.in_(future_contracts)))
        db.execute(delete(PriceContract).where(PriceContract.start_date > START))

        # 시작일 계약 기간 주문을 그 계약가로
        current = db.execute(select(PriceContract.contract_id, PriceContract.start_date).where(
            PriceContract.status == "확정", PriceContract.start_date <= START, PriceContract.end_date >= START)).all()
        repriced = dropped = 0
        for contract_id, start in current:
            prices = {(i, k): p for i, k, p in db.execute(text(
                "select l.item_code, l.kind_code, l.unit_price from price_contract_line l "
                "join (select item_code, kind_code, max(valid_from) v from price_contract_line "
                "      where contract_id = :c and valid_from <= :d group by item_code, kind_code) m "
                "  on m.item_code = l.item_code and m.kind_code = l.kind_code and m.v = l.valid_from "
                "where l.contract_id = :c and l.is_active = 1"), {"c": contract_id, "d": START})}
            for order_id, in db.execute(select(CustomerOrder.order_id).where(
                    CustomerOrder.contract_id == contract_id, CustomerOrder.order_date >= start)).all():
                for line in db.execute(select(OrderLine.line_no, OrderLine.item_code, OrderLine.kind_code, OrderLine.qty)
                                       .where(OrderLine.order_id == order_id)).all():
                    key = (line.item_code, line.kind_code)
                    if key in prices:
                        db.execute(update(OrderLine).where(OrderLine.order_id == order_id, OrderLine.line_no == line.line_no)
                                   .values(unit_price=prices[key], amount=line.qty * prices[key]))
                    else:
                        db.execute(delete(OrderLine).where(OrderLine.order_id == order_id, OrderLine.line_no == line.line_no))
                        dropped += 1
                if not db.execute(select(OrderLine.line_no).where(OrderLine.order_id == order_id).limit(1)).first():
                    db.execute(delete(stage_ship).where(stage_ship.c.order_id == order_id))
                    db.execute(delete(CustomerOrder).where(CustomerOrder.order_id == order_id))
                repriced += 1

        # 다시 매긴 주문 중 이미 출고된 것: 그날 일별 판매 금액을 주문 금액 합으로
        db.execute(text(
            "update daily_sales d join (select l.item_code, l.kind_code, o.shipped_date, sum(l.amount) amt "
            "  from customer_order o join order_line l using (order_id) "
            "  where o.status = '출고' and o.shipped_date between :s and :e group by 1, 2, 3) x "
            "  on x.item_code = d.item_code and x.kind_code = d.kind_code and x.shipped_date = d.sales_date "
            "set d.sales_amount = x.amt"), {"s": min((s for _, s in current), default=START), "e": START})

        # 입고 로트: 시작일 시점 상태로, 뒤는 stage 로
        for r in lots:
            if r["auction_date"] > start_s:
                continue
            cur, disc, ddate = state[r["lot_id"]]
            db.execute(update(InventoryLot).where(InventoryLot.lot_id == r["lot_id"])
                       .values(current_qty=cur, discarded_qty=disc, discarded_date=ddate))
        later_lots = [r for r in lots if r["auction_date"] > start_s]
        if later_lots:
            db.execute(insert(stage_lot), [dict(
                lot_id=r["lot_id"], item_code=r["item_code"], kind_code=r["kind_code"], auction_date=r["auction_date"],
                expire_date=r["expire_date"], in_qty=int(r["in_qty"]), in_price=int(r["in_price"])) for r in later_lots])

        counts = {t.name: db.execute(select(text("count(*)")).select_from(t)).scalar() for t in stage_metadata.sorted_tables}
    print(f"시작일 {START}: 로트 상태 재계산(12-10 까지 CSV 와 일치 확인), 계약가로 다시 매긴 주문 {repriced}건(뺀 줄 {dropped}), "
          f"뒤 데이터 {counts}")


if __name__ == "__main__":
    main()
