from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import and_, case, func, select, tuple_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    Client,
    CustomerOrder,
    DailySales,
    InventoryLot,
    OrderLine,
    Product,
    Setting,
)
from app.schemas.admin_order import (
    AdminOrderDetail,
    AdminOrderLine,
    AdminOrderListItem,
    LotPick,
    ShipOrderResponse,
    ShippedLot,
)
from app.schemas.order_detail import (
    OrderCancelResponse,
    OrderLineResponse,
    OrderStatus,
)
from app.services.inbound_service import get_base_date
from app.services.notification_service import create_notification
from app.services.order_detail_service import _order_error, _parse_order_date


def _stock_conditions(today: date):
    return (
        InventoryLot.auction_date <= today,
        InventoryLot.expire_date >= today,
        InventoryLot.current_qty > 0,
    )


# 22번. 전체 주문 목록
def list_orders(
    db: Session,
    *,
    from_value: str | None,
    to_value: str | None,
    client_id: str | None,
    status: OrderStatus | None,
) -> list[AdminOrderListItem]:
    start = _parse_order_date(from_value, "from")
    end = _parse_order_date(to_value, "to")

    if start is not None and end is not None and start > end:
        raise _order_error(
            400, "BAD_DATE", "시작일은 종료일보다 늦을 수 없습니다",
        )

    today = get_base_date(db)
    if from_value is None and to_value is None:
        start = today - timedelta(days=29)

    # 품종별 사용 가능 재고. 입고 건을 먼저 합산해 주문 금액 중복을 막습니다.
    stock = (
        select(
            InventoryLot.item_code,
            InventoryLot.kind_code,
            func.sum(InventoryLot.current_qty).label("qty"),
        )
        .where(*_stock_conditions(today))
        .group_by(InventoryLot.item_code, InventoryLot.kind_code)
        .subquery()
    )

    order = CustomerOrder
    line_is_short = case(
        (
            and_(
                order.status == "접수",
                OrderLine.qty > func.coalesce(stock.c.qty, 0),
            ),
            1,
        ),
        else_=0,
    )

    stmt = (
        select(
            order.order_id,
            order.order_date,
            order.status,
            order.shipped_date,
            order.client_id,
            Client.name.label("client_name"),
            func.coalesce(func.sum(OrderLine.amount), 0).label("total_amount"),
            func.count(OrderLine.line_no).label("line_count"),
            func.max(line_is_short).label("short"),
        )
        .join(Client, Client.client_id == order.client_id)
        .outerjoin(OrderLine, OrderLine.order_id == order.order_id)
        .outerjoin(
            stock,
            and_(
                stock.c.item_code == OrderLine.item_code,
                stock.c.kind_code == OrderLine.kind_code,
            ),
        )
        .where(order.order_date <= today)
        .group_by(
            order.order_id,
            order.order_date,
            order.status,
            order.shipped_date,
            order.client_id,
            Client.name,
        )
        .order_by(order.order_date.desc(), order.order_id.desc())
    )

    if start is not None:
        stmt = stmt.where(order.order_date >= start)
    if end is not None:
        stmt = stmt.where(order.order_date <= end)
    if client_id:
        stmt = stmt.where(order.client_id == client_id)
    if status:
        stmt = stmt.where(order.status == status)

    return [
        AdminOrderListItem.model_validate(row)
        for row in db.execute(stmt).mappings()
    ]


def _get_order(db: Session, order_id: str, today: date, *, lock: bool = False):
    stmt = select(CustomerOrder).where(
        CustomerOrder.order_id == order_id,
        CustomerOrder.order_date <= today,
    )

    if lock:
        stmt = stmt.with_for_update()

    order = db.scalar(stmt)
    if order is None:
        raise _order_error(404, "NOT_FOUND", "주문을 찾을 수 없습니다")

    return order


def _get_lines(db: Session, order_id: str) -> list[OrderLineResponse]:
    stmt = (
        select(
            OrderLine.line_no,
            OrderLine.item_code,
            OrderLine.kind_code,
            Product.item_name,
            Product.kind_name,
            OrderLine.qty,
            OrderLine.unit_price,
            OrderLine.amount,
        )
        .join(
            Product,
            and_(
                Product.item_code == OrderLine.item_code,
                Product.kind_code == OrderLine.kind_code,
            ),
        )
        .where(OrderLine.order_id == order_id)
        .order_by(OrderLine.line_no)
    )
    return [
        OrderLineResponse.model_validate(row)
        for row in db.execute(stmt).mappings()
    ]


def _lot_groups(
    db: Session,
    lines: list[OrderLineResponse],
    today: date,
    *,
    lock: bool,
):
    groups = defaultdict(list)
    keys = sorted({(line.item_code, line.kind_code) for line in lines})
    if not keys:
        return groups

    # 소비기한이 빠른 순. 같으면 입고일, 로트 번호 순으로 차감합니다.
    stmt = (
        select(InventoryLot)
        .where(
            tuple_(InventoryLot.item_code, InventoryLot.kind_code).in_(keys),
            *_stock_conditions(today),
        )
        .order_by(
            InventoryLot.item_code,
            InventoryLot.kind_code,
            InventoryLot.expire_date,
            InventoryLot.auction_date,
            InventoryLot.lot_id,
        )
    )

    if lock:
        stmt = stmt.with_for_update()

    for lot in db.scalars(stmt):
        groups[(lot.item_code, lot.kind_code)].append(lot)

    return groups


def _preview_line(
    line: OrderLineResponse,
    lots: list[InventoryLot],
    *,
    pending: bool,
) -> AdminOrderLine:
    stock_qty = sum(lot.current_qty for lot in lots)
    left = line.qty if pending else 0
    picks = []

    for lot in lots:
        if left <= 0:
            break

        take = min(left, lot.current_qty)
        picks.append(LotPick(
            lot_id=lot.lot_id,
            expire_date=lot.expire_date,
            qty=take,
        ))
        left -= take

    return AdminOrderLine(
        **line.model_dump(),
        stock_qty=stock_qty,
        short=left > 0,
        short_qty=left,
        picks=picks,
    )


# 23번. 관리자 주문 상세와 차감 미리보기
def get_order_detail(db: Session, order_id: str) -> AdminOrderDetail:
    today = get_base_date(db)
    order = _get_order(db, order_id, today)
    client_name = db.scalar(
        select(Client.name).where(Client.client_id == order.client_id)
    )
    lines = _get_lines(db, order_id)
    groups = _lot_groups(db, lines, today, lock=False)

    return AdminOrderDetail(
        order_id=order.order_id,
        client_id=order.client_id,
        client_name=client_name,
        order_date=order.order_date,
        status=order.status,
        total_amount=sum(line.amount for line in lines),
        lines=[
            _preview_line(
                line,
                groups[(line.item_code, line.kind_code)],
                pending=order.status == "접수",
            )
            for line in lines
        ],
    )


def _add_sales(
    db: Session,
    line: AdminOrderLine,
    today: date,
    remaining_stock: int,
) -> None:
    key = (line.item_code, line.kind_code, today)
    daily = db.get(DailySales, key, with_for_update=True)

    if daily is None:
        db.add(DailySales(
            item_code=line.item_code,
            kind_code=line.kind_code,
            sales_date=today,
            sold_qty=line.qty,
            sales_amount=line.amount,
            discarded_qty=0,
            end_stock_qty=remaining_stock,
        ))
        return

    daily.sold_qty += line.qty
    daily.sales_amount += line.amount
    daily.end_stock_qty = remaining_stock


# 24번. 출고
def ship_order(sessions: sessionmaker, order_id: str) -> ShipOrderResponse:
    try:
        with sessions.begin() as db:
            setting = db.get(Setting, 1, with_for_update=True)
            if setting is None:
                raise _order_error(
                    503, "SETTING_UNAVAILABLE", "기준 날짜가 설정되지 않았습니다",
                )

            today = setting.base_date
            order = _get_order(db, order_id, today, lock=True)

            if order.status == "출고":
                return ShipOrderResponse(
                    order_id=order.order_id,
                    status="출고",
                    shipped_date=order.shipped_date,
                    picked=[],
                )

            if order.status != "접수":
                raise _order_error(
                    409, "ORDER_STATE", "접수 상태 주문만 출고할 수 있습니다",
                )

            lines = _get_lines(db, order_id)
            if not lines or any(line.qty <= 0 for line in lines):
                raise _order_error(
                    409, "ORDER_STATE", "출고할 수 있는 주문 줄이 없습니다",
                )

            groups = _lot_groups(db, lines, today, lock=True)
            previews = [
                _preview_line(
                    line, groups[(line.item_code, line.kind_code)], pending=True,
                )
                for line in lines
            ]

            # 모든 품종이 충분할 때만 차감합니다. 부분 출고는 하지 않습니다.
            if any(line.short for line in previews):
                raise _order_error(
                    409, "INSUFFICIENT_STOCK", "재고가 부족해 주문을 출고할 수 없습니다",
                )

            picked = []

            for line in previews:
                lots = groups[(line.item_code, line.kind_code)]
                by_id = {lot.lot_id: lot for lot in lots}

                for pick in line.picks:
                    by_id[pick.lot_id].current_qty -= pick.qty
                    picked.append(ShippedLot(
                        item_code=line.item_code,
                        kind_code=line.kind_code,
                        lot_id=pick.lot_id,
                        qty=pick.qty,
                    ))

                # 마감 재고는 차감 후 사용 가능한 로트 잔량을 다시 합산합니다.
                remaining_stock = sum(lot.current_qty for lot in lots)
                _add_sales(db, line, today, remaining_stock)

            order.status = "출고"
            order.shipped_date = today

            create_notification(
                db,
                target_role="user",
                target_client_id=order.client_id,
                event_type="ORDER_SHIPPED",
                order_id=order.order_id,
                message=f"주문 {order.order_id}이(가) 출고 처리되었습니다.",
            )

            return ShipOrderResponse(
                order_id=order.order_id,
                status="출고",
                shipped_date=today,
                picked=picked,
            )

    except SQLAlchemyError:
        raise _order_error(
            500, "ORDER_WRITE_FAILED", "주문 출고를 저장하지 못했습니다",
        ) from None


# 25번. 관리자 주문 취소
def cancel_order(sessions: sessionmaker, order_id: str) -> OrderCancelResponse:
    try:
        with sessions.begin() as db:
            today = get_base_date(db)
            order = _get_order(db, order_id, today, lock=True)

            if order.status == "출고":
                raise _order_error(
                    409, "ORDER_STATE", "출고된 주문은 취소할 수 없습니다",
                )

            if order.status == "접수":
                order.status = "취소"
                create_notification(
                    db,
                    target_role="user",
                    target_client_id=order.client_id,
                    event_type="ORDER_CANCELLED",
                    order_id=order.order_id,
                    message=f"주문 {order.order_id}이(가) 관리자에 의해 취소되었습니다.",
                )

            return OrderCancelResponse(order_id=order.order_id, status="취소")

    except SQLAlchemyError:
        raise _order_error(
            500, "ORDER_WRITE_FAILED", "주문 취소를 저장하지 못했습니다",
        ) from None