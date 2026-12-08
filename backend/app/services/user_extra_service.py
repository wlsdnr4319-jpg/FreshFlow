"""거래처 품종별 구매 통계 (API 50), 품종 추가 요청 (API 51~54).

품종 추가 요청: 거래처는 '판매 가능한데 지금 계약에서 팔지 않는 품종'만 요청할 수 있다.
담당자가 반영하면 그 거래처의 진행 중 계약에 품종을 넣는다 (API 20 추가·재개와 같은 계산, 같은 트랜잭션).
"""
from collections import defaultdict
from datetime import date, datetime

from fastapi import HTTPException
from sqlalchemy import case, select, tuple_
from sqlalchemy.orm import Session, sessionmaker

from app.models import Client, CustomerOrder, ItemRequest, OrderLine, PriceContract, Product
from app.services.notification_service import create_notification
from app.schemas.user_extra import (
    ItemRequestCreate,
    ItemRequestDecision,
    ItemRequestOut,
    OrderStatItem,
    OrderStatMonth,
    OrderStats,
    RequestableItem,
)
from app.services.price_contract_service import (
    _add_or_resume,
    _contract,
    _contract_lines,
    _contract_setting,
    _contract_write,
    _eligible_products,
    _item_state,
    get_user_contract,
    sellable_product_keys,
)

MAX_STATS_DAYS = 366
LIST_LIMIT = 200


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": message})


# 50번. 품종별 구매 통계 (취소 제외)
def order_stats(db: Session, client_id: str, from_date: date, to_date: date) -> OrderStats:
    if from_date > to_date:
        raise _error(400, "BAD_REQUEST", "시작일이 종료일보다 늦습니다")
    if (to_date - from_date).days >= MAX_STATS_DAYS:
        raise _error(400, "BAD_REQUEST", f"기간은 {MAX_STATS_DAYS}일까지 볼 수 있습니다")
    rows = db.execute(
        select(CustomerOrder.order_id, CustomerOrder.order_date, OrderLine.item_code, OrderLine.kind_code,
               OrderLine.qty, OrderLine.amount)
        .join(OrderLine, OrderLine.order_id == CustomerOrder.order_id)
        .where(CustomerOrder.client_id == client_id, CustomerOrder.status != "취소",
               CustomerOrder.order_date.between(from_date, to_date))
        .order_by(CustomerOrder.order_date, CustomerOrder.order_id)
    ).all()

    by_key: dict[tuple[str, str], dict] = {}
    months: dict[str, int] = defaultdict(int)
    orders = set()
    for order_id, order_date, item, kind, qty, amount in rows:  # 날짜 오름차순이라 마지막 값이 최근 주문
        s = by_key.setdefault((item, kind), {"orders": set(), "qty": 0, "amount": 0})
        s["orders"].add(order_id)
        s["qty"] += qty
        s["amount"] += amount
        s["last_date"], s["last_qty"] = order_date, qty
        months[f"{order_date:%Y-%m}"] += amount
        orders.add(order_id)

    products = {
        (p.item_code, p.kind_code): p
        for p in db.scalars(select(Product).where(tuple_(Product.item_code, Product.kind_code).in_(list(by_key))))
    } if by_key else {}
    items = [
        OrderStatItem(
            item_code=item, kind_code=kind, item_name=products[(item, kind)].item_name,
            kind_name=products[(item, kind)].kind_name, category=products[(item, kind)].category,
            order_count=len(s["orders"]), total_qty=s["qty"], total_amount=s["amount"],
            last_date=s["last_date"], last_qty=s["last_qty"],
        )
        for (item, kind), s in by_key.items()
    ]
    items.sort(key=lambda i: (-i.total_amount, i.item_code, i.kind_code))
    return OrderStats(
        from_date=from_date, to_date=to_date, order_count=len(orders),
        total_amount=sum(s["amount"] for s in by_key.values()), items=items,
        months=[OrderStatMonth(month=m, amount=a) for m, a in sorted(months.items())],
    )


def _pending_keys(db: Session, client_id: str) -> set[tuple[str, str]]:
    return {tuple(r) for r in db.execute(select(ItemRequest.item_code, ItemRequest.kind_code).where(
        ItemRequest.client_id == client_id, ItemRequest.status == "요청"))}


def _requestable_keys(db: Session, client_id: str) -> list[tuple[str, str]]:
    today = _contract_setting(db).base_date
    selling = {(i.item_code, i.kind_code) for i in get_user_contract(db, client_id).items}
    return [key for key in sellable_product_keys(db, today) if key not in selling]


# 51번. 요청할 수 있는 품종: 판매 가능한데 지금 계약에서 팔지 않는 품종 (가격은 담당자가 정하므로 주지 않음)
def requestable_items(db: Session, client_id: str) -> list[RequestableItem]:
    keys = _requestable_keys(db, client_id)
    pending = _pending_keys(db, client_id)
    products = {(p.item_code, p.kind_code): p for p in db.scalars(select(Product))}
    return [
        RequestableItem(item_code=k[0], kind_code=k[1], item_name=products[k].item_name,
                        kind_name=products[k].kind_name, category=products[k].category, requested=k in pending)
        for k in keys
    ]


def _out(row: ItemRequest, client: Client, product: Product) -> ItemRequestOut:
    return ItemRequestOut(
        request_id=row.request_id, client_id=row.client_id, client_name=client.name,
        item_code=row.item_code, kind_code=row.kind_code, item_name=product.item_name,
        kind_name=product.kind_name, category=product.category, memo=row.memo, status=row.status,
        requested_at=row.requested_at, handled_at=row.handled_at, reply=row.reply,
    )


def _list(db: Session, *conditions) -> list[ItemRequestOut]:
    rows = db.execute(
        select(ItemRequest, Client, Product)
        .join(Client, Client.client_id == ItemRequest.client_id)
        .join(Product, (Product.item_code == ItemRequest.item_code) & (Product.kind_code == ItemRequest.kind_code))
        .where(*conditions)
        .order_by(case((ItemRequest.status == "요청", 0), else_=1), ItemRequest.request_id.desc())
        .limit(LIST_LIMIT)
    ).all()
    return [_out(*r) for r in rows]


# 52번. 내 요청 목록 (처리 전 먼저, 최근 것부터)
def list_my_requests(db: Session, client_id: str) -> list[ItemRequestOut]:
    return _list(db, ItemRequest.client_id == client_id)


# 53번. 품종 추가 요청
def create_request(sessions: sessionmaker, client_id: str, request: ItemRequestCreate) -> ItemRequestOut:
    key = request.item_code, request.kind_code
    with sessions.begin() as db:
        client = db.get(Client, client_id, with_for_update=True)  # 같은 거래처의 동시 요청을 줄 세운다
        if client is None or client.active != 1:
            raise _error(403, "ACCOUNT_INACTIVE", "사용 중지된 거래처입니다")
        if key not in _requestable_keys(db, client_id):
            raise _error(400, "NOT_REQUESTABLE", "이미 계약에 있거나 지금 공급할 수 없는 품종입니다")
        if key in _pending_keys(db, client_id):
            raise _error(409, "DUPLICATE_REQUEST", "이미 요청한 품종입니다. 담당자 확인을 기다려 주세요")
        today = _contract_setting(db).base_date
        row = ItemRequest(client_id=client_id, item_code=key[0], kind_code=key[1], memo=request.memo or None,
                          status="요청", requested_at=datetime.combine(today, datetime.now().time()))
        db.add(row)
        db.flush()
        product = db.get(Product, key)
        prod_label = (
            f"{product.item_name} ({product.kind_name})"
            if product and product.kind_name and product.kind_name != product.item_name
            else (product.item_name if product else f"{key[0]}/{key[1]}")
        )
        create_notification(
            db,
            target_role="admin",
            target_client_id=None,
            event_type="ITEM_REQUEST_CREATED",
            order_id=f"REQ-{row.request_id}",
            message=f"{client.name} 품종 추가 요청 ({prod_label})",
        )
        return _out(row, client, product)


# 54번 (admin). 요청 목록
def list_requests(db: Session, status: str | None) -> list[ItemRequestOut]:
    return _list(db, *([ItemRequest.status == status] if status else []))


# 54번 (admin). 반영 = 진행 중 계약에 추가(이미 판매 중이면 그대로), 거절 = 답만 남김
def decide_request(sessions: sessionmaker, request_id: int, decision: ItemRequestDecision,
                   admin_id: str) -> ItemRequestOut:
    with _contract_write(sessions) as db:
        setting = _contract_setting(db, lock=True)
        row = db.get(ItemRequest, request_id, with_for_update=True)
        if row is None:
            raise _error(404, "NOT_FOUND", "요청을 찾을 수 없습니다")
        if row.status != "요청":
            raise _error(409, "ALREADY_HANDLED", "이미 처리한 요청입니다")
        key = row.item_code, row.kind_code
        if decision.action == "반영":
            today = setting.base_date
            contract_id = db.scalar(select(PriceContract.contract_id).where(
                PriceContract.client_id == row.client_id, PriceContract.status == "확정",
                PriceContract.start_date <= today, PriceContract.end_date >= today,
            ).order_by(PriceContract.start_date.desc()).limit(1))
            if contract_id is None:
                raise _error(409, "NO_CURRENT_CONTRACT", "이 거래처의 진행 중 계약이 없습니다")
            contract = _contract(db, contract_id, lock=True)
            state, previous = _item_state(_contract_lines(db, contract_id), key, today)
            if state == "future":
                raise _error(409, "FUTURE_ITEM", "이 품종은 계약에 예약된 변경이 있습니다. 계약 화면에서 확인하세요")
            if state != "selling":
                _add_or_resume(db, contract, setting, key, previous, _eligible_products(db, setting),
                               unit_price=None, reason=f"거래처 요청 #{row.request_id}", admin_id=admin_id)
        row.status = decision.action
        row.reply = decision.reply or None
        row.handled_by = admin_id
        row.handled_at = datetime.combine(setting.base_date, datetime.now().time())
        db.flush()
        product = db.get(Product, key)
        prod_label = (
            f"{product.item_name} ({product.kind_name})"
            if product and product.kind_name and product.kind_name != product.item_name
            else (product.item_name if product else f"{key[0]}/{key[1]}")
        )
        if decision.action == "반영":
            msg = f"요청하신 '{prod_label}' 품종이 계약에 반영되었습니다."
            ev = "ITEM_REQUEST_APPROVED"
        else:
            msg = f"요청하신 '{prod_label}' 품종이 거절되었습니다." + (f" ({row.reply})" if row.reply else "")
            ev = "ITEM_REQUEST_REJECTED"
        create_notification(
            db,
            target_role="user",
            target_client_id=row.client_id,
            event_type=ev,
            order_id=f"REQ-{row.request_id}",
            message=msg,
        )
        return _out(row, db.get(Client, row.client_id), product)
