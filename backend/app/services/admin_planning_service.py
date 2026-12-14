from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import and_, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, aliased, sessionmaker

from app.models import (
    AuctionPrice, Client, CustomerOrder, InventoryLot,
    PriceContract, PriceContractLine, Product, Setting,
)
from app.models.price_alert_check import PriceAlertCheck
from app.models.price_forecast import PriceForecast
from app.models.sales_forecast import SalesForecast
from app.schemas import admin_planning as dto
from app.services.inbound_service import get_base_date
from app.services.inventory_service import EXPIRING_DAYS_THRESHOLD, get_inventory_summary
from app.services.setting_service import get_settings


MIN_RECORD_DAYS = 28
COVER_DAYS = 1


def _item(product):
    return {
        "item_code": product.item_code, "kind_code": product.kind_code,
        "item_name": product.item_name, "kind_name": product.kind_name,
    }


def _rate(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def _latest_snapshot(db: Session, model, today: date) -> date | None:
    return db.scalar(select(func.max(model.base_date)).where(model.base_date <= today))


def _unpredictable_clients(db: Session, today: date):
    first_order = func.min(CustomerOrder.order_date)
    stmt = (
        select(Client.client_id, Client.name, first_order)
        .outerjoin(CustomerOrder, and_(
            CustomerOrder.client_id == Client.client_id,
            CustomerOrder.status == "출고",
            CustomerOrder.shipped_date < today,
        ))
        .where(Client.active == 1, Client.created_date <= today)
        .group_by(Client.client_id, Client.name)
        .order_by(Client.client_id)
    )
    clients = []
    for client_id, name, first in db.execute(stmt):
        days = (today - first).days if first else 0
        if days < MIN_RECORD_DAYS:
            clients.append(dto.UnpredictableClient(
                client_id=client_id, name=name, record_days=days,
            ))
    return clients


def _sales_scope(snapshot: date, today: date, excluded: list[str]):
    return (
        SalesForecast.base_date == snapshot,
        SalesForecast.target_date > today,
        Client.active == 1,
        Client.created_date <= today,
        SalesForecast.client_id.not_in(excluded),
    )


def _price_alerts(
    db: Session,
    today: date,
    min_margin: Decimal,
    *,
    key: tuple[str, str, str, date] | None = None,
):
    price = AuctionPrice
    line = PriceContractLine
    recent = (
        select(price.item_code, price.kind_code,
               func.sum(price.price).label("total"), func.count().label("days"))
        .where(price.price_date.between(today - timedelta(days=2), today))
        .group_by(price.item_code, price.kind_code)
        .subquery()
    )

    # 가장 최근 적용 줄을 먼저 고른 뒤 판매 중인지 확인합니다.
    candidate = aliased(PriceContractLine)
    latest = (
        select(func.max(candidate.valid_from))
        .where(
            candidate.contract_id == line.contract_id,
            candidate.item_code == line.item_code,
            candidate.kind_code == line.kind_code,
            candidate.valid_from <= today,
        )
        .correlate(line)
        .scalar_subquery()
    )

    check = PriceAlertCheck
    stmt = (
        select(line, Product, Client.client_id, Client.name, recent.c.total, recent.c.days)
        .select_from(line)
        .join(PriceContract, PriceContract.contract_id == line.contract_id)
        .join(Client, Client.client_id == PriceContract.client_id)
        .join(Product, and_(Product.item_code == line.item_code, Product.kind_code == line.kind_code))
        .join(recent, and_(recent.c.item_code == line.item_code, recent.c.kind_code == line.kind_code))
        .outerjoin(check, and_(
            check.contract_id == line.contract_id,
            check.item_code == line.item_code,
            check.kind_code == line.kind_code,
            check.valid_from == line.valid_from,
        ))
        .where(
            Client.active == 1,
            PriceContract.status == "확정",
            PriceContract.start_date <= today,
            PriceContract.end_date >= today,
            line.valid_from == latest,
            line.is_active == 1,
            check.contract_id.is_(None),
            recent.c.total > 0,
            recent.c.total * (1 + min_margin) > line.unit_price * recent.c.days,
        )
        .order_by(line.contract_id, line.item_code, line.kind_code)
    )

    rows = []
    if key is not None:
        contract_id, item_code, kind_code, valid_from = key
        stmt = stmt.where(
            line.contract_id == contract_id,
            line.item_code == item_code,
            line.kind_code == kind_code,
            line.valid_from == valid_from,
        )
    for contract_line, product, client_id, client_name, total, days in db.execute(stmt):
        average = Decimal(total) / days
        rows.append(dto.PriceAlert(
            **_item(product), contract_id=contract_line.contract_id,
            client_id=client_id, client_name=client_name,
            valid_from=contract_line.valid_from, unit_price=contract_line.unit_price,
            recent3_price=int(average.to_integral_value(rounding=ROUND_HALF_UP)),
            margin_now=_rate(Decimal(contract_line.unit_price) / average - 1),
        ))
    return rows


# 35번. 알림 목록
def list_alerts(db: Session, alert_type: dto.AlertType | None):
    today = get_base_date(db)
    alerts: list[dto.Alert] = []

    if alert_type in (None, "expiry"):
        lot = InventoryLot
        stmt = (
            select(lot, Product)
            .join(Product, and_(Product.item_code == lot.item_code, Product.kind_code == lot.kind_code))
            .where(
                lot.auction_date <= today, lot.current_qty > 0,
                lot.expire_date.between(today, today + timedelta(days=EXPIRING_DAYS_THRESHOLD)),
            )
            .order_by(lot.expire_date, lot.lot_id)
        )
        for entry, product in db.execute(stmt):
            alerts.append(dto.ExpiryAlert(
                **_item(product), lot_id=entry.lot_id, expire_date=entry.expire_date,
                days_left=(entry.expire_date - today).days, current_qty=entry.current_qty,
            ))

    if alert_type in (None, "stock"):
        for item in get_inventory_summary(db):
            if item.pending_qty > item.stock_qty:
                alerts.append(dto.StockAlert(
                    **_item(item), available_qty=item.stock_qty,
                    need_qty=item.pending_qty - item.stock_qty,
                ))

    if alert_type in (None, "price"):
        alerts.extend(_price_alerts(db, today, get_settings(db).min_margin))

    if alert_type in (None, "contract"):
        stmt = (
            select(PriceContract.contract_id, PriceContract.client_id, Client.name, PriceContract.start_date)
            .join(Client, Client.client_id == PriceContract.client_id)
            .where(PriceContract.status == "초안", Client.active == 1, Client.created_date <= today)
            .order_by(PriceContract.start_date, PriceContract.contract_id)
        )
        alerts.extend(
            dto.DraftAlert(contract_id=key, client_id=client_id, client_name=name, start_date=start)
            for key, client_id, name, start in db.execute(stmt)
        )

    if alert_type in (None, "forecast"):
        alerts.extend(
            dto.ForecastAlert(
                client_id=client.client_id, client_name=client.name,
                record_days=client.record_days,
            )
            for client in _unpredictable_clients(db, today)
        )
    return alerts


# 36번. 시세 이탈 알림 확인
def confirm_price_alert(
    sessions: sessionmaker,
    request: dto.PriceAlertConfirm,
    account_id: str,
) -> None:
    key = (request.contract_id, request.item_code, request.kind_code, request.valid_from)

    try:
        with sessions.begin() as db:
            setting = db.get(Setting, 1, with_for_update=True)

            if db.get(PriceContractLine, key, with_for_update=True) is None:
                raise HTTPException(404, detail={
                    "code": "NOT_FOUND",
                    "message": "계약 줄을 찾을 수 없습니다",
                })

            if db.get(PriceAlertCheck, key, with_for_update=True) is not None:
                return

            if setting is None:
                raise HTTPException(503, detail={
                    "code": "SETTING_UNAVAILABLE",
                    "message": "기준 날짜가 설정되지 않았습니다",
                })

            if not _price_alerts(db, setting.base_date, setting.min_margin, key=key):
                raise HTTPException(404, detail={
                    "code": "NOT_FOUND",
                    "message": "현재 확인할 시세 이탈 알림이 없습니다",
                })

            db.add(PriceAlertCheck(**request.model_dump(), checked_by=account_id))

    except SQLAlchemyError:
        raise HTTPException(500, detail={
            "code": "PRICE_ALERT_WRITE_FAILED",
            "message": "알림 확인을 저장하지 못했습니다",
        }) from None
# 37번. 판매량 예측
def sales_forecast(db: Session, *, client_id, item_code, kind_code, group):
    today = get_base_date(db)
    model = SalesForecast
    snapshot = _latest_snapshot(db, model, today)
    clients = _unpredictable_clients(db, today)
    response = dto.SalesResponse(base_date=snapshot, unpredictable_clients=clients, rows=[])
    if snapshot is None:
        return response

    item_columns = (model.item_code, model.kind_code, model.target_date)
    filters = list(_sales_scope(snapshot, today, [client.client_id for client in clients]))
    for column, value in ((model.client_id, client_id), (model.item_code, item_code), (model.kind_code, kind_code)):
        if value:
            filters.append(column == value)

    if group == "item":
        stmt = select(*item_columns, func.sum(model.pred_qty).label("pred_qty")).group_by(*item_columns)
        row_type = dto.ItemSalesRow
    else:
        stmt = select(*item_columns, model.client_id, model.pred_qty).order_by(model.client_id)
        row_type = dto.ClientSalesRow

    stmt = (
        stmt.join(Client, Client.client_id == model.client_id)
        .where(*filters).order_by(*item_columns)
    )
    response.rows = [row_type(**row) for row in db.execute(stmt).mappings()]
    return response


# 38번. 도매가 예측
def price_forecast(db: Session, *, category, item_code, kind_code):
    today = get_base_date(db)
    model = PriceForecast
    snapshot = _latest_snapshot(db, model, today)
    if snapshot is None:
        return dto.PricesResponse(base_date=None, rows=[])

    last_price = (
        select(AuctionPrice.price)
        .where(
            AuctionPrice.item_code == model.item_code,
            AuctionPrice.kind_code == model.kind_code,
            AuctionPrice.price_date <= today,
        )
        .order_by(AuctionPrice.price_date.desc())
        .limit(1).correlate(model).scalar_subquery()
    )
    stmt = (
        select(model, Product, last_price.label("today_price"))
        .join(Product, and_(Product.item_code == model.item_code, Product.kind_code == model.kind_code))
        .where(model.base_date == snapshot)
        .order_by(model.item_code, model.kind_code)
    )
    for column, value in ((Product.category, category), (model.item_code, item_code), (model.kind_code, kind_code)):
        if value:
            stmt = stmt.where(column == value)

    rows = [
        dto.PriceForecastRow(
            **_item(product), today_price=current, pred_price=forecast.pred_price,
            change_rate=_rate(Decimal(forecast.pred_price) / current - 1) if current else None,
            use_model=forecast.use_model, volatile=forecast.volatile,
        )
        for forecast, product, current in db.execute(stmt)
    ]
    return dto.PricesResponse(base_date=snapshot, rows=rows)


# 39번. 발주량 추천
def recommendations(db: Session, *, category: str | None):
    settings = get_settings(db)
    today = settings.base_date
    model = SalesForecast
    snapshot = _latest_snapshot(db, model, today)
    excluded = [client.client_id for client in _unpredictable_clients(db, today)]
    response = dto.RecommendationsResponse(
        base_date=snapshot, cover_days=COVER_DAYS, safety_rate=float(settings.safety_rate),
        excluded_clients=excluded, rows=[],
    )
    if snapshot is None:
        return response

    predicted = {
        (item_code, kind_code): qty
        for item_code, kind_code, qty in db.execute(
            select(model.item_code, model.kind_code, func.sum(model.pred_qty))
            .join(Client, Client.client_id == model.client_id)
            .where(*_sales_scope(snapshot, today, excluded),
                   model.target_date <= today + timedelta(days=COVER_DAYS))
            .group_by(model.item_code, model.kind_code)
        )
    }
    if not predicted:
        return response

    lot = InventoryLot
    ending_today = {
        (item_code, kind_code): int(qty)
        for item_code, kind_code, qty in db.execute(
            select(lot.item_code, lot.kind_code, func.sum(lot.current_qty))
            .where(lot.auction_date <= today, lot.expire_date == today, lot.current_qty > 0)
            .group_by(lot.item_code, lot.kind_code)
        )
    }

    for item in get_inventory_summary(db, category=category):
        key = (item.item_code, item.kind_code)
        if key not in predicted:
            continue

        pred = predicted[key]
        expiring_after_pending = max(0, ending_today.get(key, 0) - item.pending_qty)
        available = item.stock_qty - item.pending_qty - expiring_after_pending

        safety = int((pred * settings.safety_rate).to_integral_value(rounding=ROUND_CEILING))
        order_qty = max(0, int((pred + safety - available).to_integral_value(rounding=ROUND_CEILING)))

        response.rows.append(dto.RecommendationRow(
            **_item(item), pred_qty=float(pred), available_qty=available,
            safety_qty=safety, recommend_qty=order_qty,
        ))
    return response