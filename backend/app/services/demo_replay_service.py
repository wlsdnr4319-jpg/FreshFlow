"""시연 DB 날짜 진행: 기준일을 넘길 때 그 사이 날짜의 시연 데이터(data_demo)를 하루씩 들여온다.

시연 DB(dev_db/build_demo_db.py)는 시작 기준일(11-16)까지만 본 테이블에 넣고, 그 뒤 데이터는
demo_stage_* 테이블에 넣어 둔다. 기준일을 D → T 로 옮기면 D+1 ~ T 를 하루씩:
  1. 그날 경락가를 본 테이블로 옮기고 기준일을 그날로 (폐기·예측값·갱신 초안은 원래 기준일 이동 코드)
  2. 그날 시작하는 계약 초안을 자동 확정
  3. 그날 경매 입고 로트, 그날 주문(계약가로 다시 계산)을 넣음
  4. 그날 출고할 주문을 실제 출고 코드(선입선출 차감·일별 판매)로 출고
  5. 재고가 있는 품종의 그날 일별 행을 채움
demo_stage_* 테이블이 없는 DB(개발·운영)에서는 아무것도 하지 않는다.
"""
import json
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import (
    Column, Date, Integer, MetaData, String, Table, Text, delete, func, inspect, insert, select, tuple_,
)
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    Account, AuctionPrice, Client, CustomerOrder, DailySales, InventoryLot, OrderLine, PriceContract,
)
from app.schemas.setting import BaseDateChange, BaseDateChangeResult

# 본 모델(Base)과 따로 둔다: create_all 로 운영 DB 에 생기지 않게
stage_metadata = MetaData()
stage_price = Table(
    "demo_stage_price", stage_metadata,
    Column("item_code", String(6), primary_key=True),
    Column("kind_code", String(2), primary_key=True),
    Column("price_date", Date, primary_key=True),
    Column("price", Integer, nullable=False),
)
stage_lot = Table(
    "demo_stage_lot", stage_metadata,
    Column("lot_id", String(20), primary_key=True),
    Column("item_code", String(6), nullable=False),
    Column("kind_code", String(2), nullable=False),
    Column("auction_date", Date, nullable=False, index=True),
    Column("expire_date", Date, nullable=False),
    Column("in_qty", Integer, nullable=False),
    Column("in_price", Integer, nullable=False),
)
stage_order = Table(  # 아직 안 들인 주문 (한 행 = 주문 줄)
    "demo_stage_order", stage_metadata,
    Column("order_id", String(20), primary_key=True),
    Column("line_no", Integer, primary_key=True),
    Column("client_id", String(10), nullable=False),
    Column("order_date", Date, nullable=False, index=True),
    Column("status", String(4), nullable=False),  # 데이터상 최종 상태: 출고·접수·취소
    Column("ship_date", Date, nullable=True),
    Column("item_code", String(6), nullable=False),
    Column("kind_code", String(2), nullable=False),
    Column("qty", Integer, nullable=False),
)
stage_client = Table(  # 시작일 뒤에 등록되는 거래처 (거래처·계정 행 그대로)
    "demo_stage_client", stage_metadata,
    Column("client_id", String(10), primary_key=True),
    Column("created_date", Date, nullable=False),
    Column("client_row", Text, nullable=False),
    Column("account_row", Text, nullable=True),
)
stage_ship = Table(  # 들인 주문 중 데이터상 출고일이 아직 안 온 것
    "demo_stage_ship", stage_metadata,
    Column("order_id", String(20), primary_key=True),
    Column("ship_date", Date, nullable=False, index=True),
)


def enabled(db: Session) -> bool:
    return inspect(db.connection()).has_table(stage_ship.name)


def _admin_id(db: Session) -> str | None:
    return db.scalar(select(Account.account_id).where(Account.role == "admin").order_by(Account.account_id).limit(1))


def _enter_day(db: Session, day: date) -> tuple[int, int, int]:
    """그날 경락가를 옮기고 기준일을 그날로. (폐기 로트 수, 폐기량, 만든 초안 수)"""
    from app.services import setting_service  # setting_service 가 이 모듈을 부르므로 늦게 불러온다
    from app.services.price_contract_service import stage_renewal_drafts

    rows = db.execute(select(stage_price).where(stage_price.c.price_date <= day)).mappings().all()
    if rows:
        db.execute(insert(AuctionPrice), [dict(r) for r in rows])
        db.execute(delete(stage_price).where(stage_price.c.price_date <= day))
    discarded = setting_service.stage_base_date_change(db, BaseDateChange(base_date=day))
    setting_service._ensure_forecasts_for_date(db, day)  # 초안 추천가가 그날 예측값을 쓴다
    setting = setting_service._get_setting(db)
    drafts = stage_renewal_drafts(db, setting)
    _add_new_clients(db, day, setting)
    return discarded.lots_discarded, discarded.discarded_qty, drafts


def _add_new_clients(db: Session, day: date, setting) -> None:
    """그날 등록되는 거래처: 거래처 등록(API 10)과 같이 첫 계약 초안까지 만든다 (그날 자동 확정됨)."""
    from app.services.price_contract_service import add_draft_contract_lines, add_initial_contract

    for row in db.execute(select(stage_client).where(stage_client.c.created_date <= day)).mappings().all():
        db.execute(insert(Client.__table__).values(**json.loads(row["client_row"])))
        if row["account_row"]:
            db.execute(insert(Account.__table__).values(**json.loads(row["account_row"])))
        client = db.get(Client, row["client_id"])
        contract = add_initial_contract(db, client, setting.contract_start)
        db.flush()
        add_draft_contract_lines(db, contract, setting, client)
    db.execute(delete(stage_client).where(stage_client.c.created_date <= day))


def _contract_prices(db: Session, client_id: str) -> tuple[str | None, dict[tuple[str, str], int]]:
    from app.services.price_contract_service import get_user_contract

    contract = get_user_contract(db, client_id)
    return contract.contract_id, {(i.item_code, i.kind_code): i.unit_price for i in contract.items}


def _add_lots_and_orders(db: Session, day: date) -> tuple[int, int, int]:
    """그날 입고 로트와 주문을 넣는다. (로트 수, 주문 수, 계약에 없어 뺀 주문 줄 수)"""
    from app.services.order_detail_service import _next_order_id

    lots = db.execute(select(stage_lot).where(stage_lot.c.auction_date <= day)).mappings().all()
    if lots:
        db.execute(insert(InventoryLot), [
            dict(r, total_amount=r["in_qty"] * r["in_price"], current_qty=r["in_qty"], discarded_qty=0) for r in lots
        ])
        db.execute(delete(stage_lot).where(stage_lot.c.auction_date <= day))

    rows = db.execute(
        select(stage_order).where(stage_order.c.order_date <= day)
        .order_by(stage_order.c.order_id, stage_order.c.line_no)
    ).mappings().all()
    orders: dict[str, list] = {}
    for r in rows:
        orders.setdefault(r["order_id"], []).append(r)
    added = dropped = 0
    prices_by_client: dict[str, tuple] = {}
    for csv_id, lines in orders.items():
        head = lines[0]
        if head["client_id"] not in prices_by_client:
            prices_by_client[head["client_id"]] = _contract_prices(db, head["client_id"])
        contract_id, prices = prices_by_client[head["client_id"]]
        kept = [l for l in lines if (l["item_code"], l["kind_code"]) in prices]  # 계약가로 다시 매긴다
        dropped += len(lines) - len(kept)
        if contract_id is None or not kept:
            continue
        order_id = csv_id if db.get(CustomerOrder, csv_id) is None else _next_order_id(db, day)
        db.add(CustomerOrder(order_id=order_id, client_id=head["client_id"], contract_id=contract_id,
                             order_date=day, status="취소" if head["status"] == "취소" else "접수"))
        db.flush()
        db.add_all(
            OrderLine(order_id=order_id, line_no=n, item_code=l["item_code"], kind_code=l["kind_code"], qty=l["qty"],
                      unit_price=prices[(l["item_code"], l["kind_code"])],
                      amount=l["qty"] * prices[(l["item_code"], l["kind_code"])])
            for n, l in enumerate(kept, start=1)
        )
        if head["status"] == "출고" and head["ship_date"] is not None:
            db.execute(insert(stage_ship).values(order_id=order_id, ship_date=head["ship_date"]))
        added += 1
    if rows:
        db.execute(delete(stage_order).where(stage_order.c.order_date <= day))
    return len(lots), added, dropped


def _fill_daily_rows(db: Session, day: date) -> None:
    """재고가 있는 품종인데 그날 일별 행이 없으면 판매 0 으로 만든다 (그래프·예측이 빈 날 없이 읽게)."""
    stocks = db.execute(
        select(InventoryLot.item_code, InventoryLot.kind_code, func.sum(InventoryLot.current_qty))
        .where(InventoryLot.auction_date <= day, InventoryLot.expire_date >= day)
        .group_by(InventoryLot.item_code, InventoryLot.kind_code)
    ).all()
    have = {tuple(r) for r in db.execute(
        select(DailySales.item_code, DailySales.kind_code).where(DailySales.sales_date == day))}
    new = [dict(item_code=i, kind_code=k, sales_date=day, sold_qty=0, sales_amount=0, discarded_qty=0,
                end_stock_qty=int(q or 0)) for i, k, q in stocks if (i, k) not in have]
    if new:
        db.execute(insert(DailySales), new)


def advance(sessions: sessionmaker, target: date) -> BaseDateChangeResult:
    from app.services.admin_order_service import ship_order
    from app.services.price_contract_service import confirm_contract

    from app.services.setting_service import DEMO_END_DATE, _get_setting

    if target > DEMO_END_DATE:  # 하루씩 들이다 중간에 멈추지 않게 먼저 막는다
        raise HTTPException(400, detail={"code": "BAD_DATE", "message": "시연 종료일을 초과할 수 없습니다"})
    with sessions() as db:
        current = _get_setting(db).base_date
        admin_id = _admin_id(db)
    # 이전 날짜·시연 끝 넘김 검사는 첫날의 stage_base_date_change 가 한다
    days = [current + timedelta(days=n) for n in range(1, (target - current).days + 1)] or [target]

    total = dict(lots_discarded=0, discarded_qty=0, drafts_created=0, contracts_confirmed=0,
                 lots_added=0, orders_added=0, orders_shipped=0, ship_failed=0)
    for day in days:
        with sessions.begin() as db:
            lots, qty, drafts = _enter_day(db, day)
        total["lots_discarded"] += lots
        total["discarded_qty"] += qty
        total["drafts_created"] += drafts

        # (가) 그날 시작하는 계약이 아직 초안이면 자동 확정 (멈춰서 보여 주려면 시작 전날까지만 넘긴다)
        with sessions() as db:
            due = db.scalars(select(PriceContract.contract_id).where(
                PriceContract.status == "초안", PriceContract.start_date <= day)).all()
        for contract_id in due:
            confirm_contract(sessions, contract_id, admin_id)
            total["contracts_confirmed"] += 1

        with sessions.begin() as db:
            lots_added, orders_added, _ = _add_lots_and_orders(db, day)
        total["lots_added"] += lots_added
        total["orders_added"] += orders_added

        with sessions() as db:
            due_ship = db.execute(
                select(stage_ship.c.order_id, CustomerOrder.status)
                .join(CustomerOrder, CustomerOrder.order_id == stage_ship.c.order_id, isouter=True)
                .where(stage_ship.c.ship_date <= day).order_by(stage_ship.c.order_id)
            ).all()
        for order_id, status in due_ship:
            if status == "접수":
                try:
                    ship_order(sessions, order_id)
                    total["orders_shipped"] += 1
                except HTTPException:
                    total["ship_failed"] += 1  # 재고 부족 등: 접수로 남겨 화면에서 처리
        if due_ship:
            with sessions.begin() as db:
                db.execute(delete(stage_ship).where(
                    tuple_(stage_ship.c.order_id).in_([(o,) for o, _ in due_ship])))

        with sessions.begin() as db:
            _fill_daily_rows(db, day)

    return BaseDateChangeResult(base_date=target, **total)
