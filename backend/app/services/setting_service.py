from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import and_, func, insert, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.models import AuctionPrice, Client, CustomerOrder, OrderLine, Setting
from app.models.price_forecast import PriceForecast
from app.models.sales_forecast import SalesForecast
from app.schemas.setting import (
    BaseDateChange, BaseDateChangeResult, BaseDateDiscardResult, SettingResponse, SettingUpdate,
)
from app.services.inventory_discard_service import discard_expired_lots
from app.services.price_contract_service import (
    CONTRACT_CYCLE_DAYS, RecommendationError, recommendation_http_error, stage_renewal_drafts,
)


DEMO_END_DATE = date(2026, 12, 10)


def _get_setting(db: Session, *, lock: bool = False) -> Setting:
    setting = db.get(Setting, 1, with_for_update=lock)
    if setting is None:
        raise HTTPException(503, detail={"code": "SETTING_UNAVAILABLE", "message": "운영 설정이 없습니다"})
    return setting


def _response(setting: Setting) -> SettingResponse:
    return SettingResponse(
        base_margin=setting.base_margin,
        min_margin=setting.min_margin,
        safety_rate=setting.safety_rate,
        contract_start=setting.contract_start,
        contract_cycle_days=CONTRACT_CYCLE_DAYS,
        base_date=setting.base_date,
    )


def get_settings(db: Session) -> SettingResponse:
    return _response(_get_setting(db))


def update_settings(sessions: sessionmaker, request: SettingUpdate) -> SettingResponse:
    changes = request.model_dump(exclude_unset=True)
    try:
        with sessions.begin() as db:
            setting = _get_setting(db, lock=True)
            for name, value in changes.items():
                setattr(setting, name, value)
            result = _response(setting)
        return result
    except SQLAlchemyError:
        raise HTTPException(
            500,
            detail={"code": "SETTING_WRITE_FAILED", "message": "운영 설정을 저장하지 못했습니다"},
        ) from None


def stage_base_date_change(db: Session, request: BaseDateChange) -> BaseDateDiscardResult:
    """Stage date and discard changes without committing the caller's transaction."""
    setting = _get_setting(db, lock=True)
    target = request.base_date
    if target < setting.base_date:
        raise HTTPException(400, detail={"code": "BAD_DATE", "message": "기준 날짜를 이전으로 되돌릴 수 없습니다"})
    if target > DEMO_END_DATE:
        raise HTTPException(400, detail={"code": "BAD_DATE", "message": "시연 종료일을 초과할 수 없습니다"})
    lots, quantity = discard_expired_lots(db, target)
    setting.base_date = target
    return BaseDateDiscardResult(base_date=target, lots_discarded=lots, discarded_qty=quantity)


def _ensure_forecasts_for_date(db: Session, target: date) -> None:
    """Ensure price_forecast and sales_forecast snapshots exist for the new base_date."""
    if db.scalar(select(func.count(PriceForecast.item_code)).where(PriceForecast.base_date == target)) == 0:
        p7_rows = db.execute(
            select(AuctionPrice.item_code, AuctionPrice.kind_code, func.avg(AuctionPrice.price))
            .where(AuctionPrice.price_date > target - timedelta(days=7), AuctionPrice.price_date <= target)
            .group_by(AuctionPrice.item_code, AuctionPrice.kind_code)
        ).all()
        if p7_rows:
            db.execute(
                insert(PriceForecast),
                [
                    dict(
                        base_date=target,
                        item_code=item_code,
                        kind_code=kind_code,
                        pred_price=round(avg),
                        buffer_rate=Decimal("0"),
                        use_model=0,
                        volatile=0,
                        model_version="auto-p7",
                    )
                    for item_code, kind_code, avg in p7_rows
                ],
            )

    if db.scalar(select(func.count(SalesForecast.item_code)).where(SalesForecast.base_date == target)) == 0:
        eligible_rows = db.execute(
            select(Client.client_id, func.min(CustomerOrder.order_date))
            .join(
                CustomerOrder,
                and_(
                    CustomerOrder.client_id == Client.client_id,
                    CustomerOrder.status == "출고",
                    CustomerOrder.shipped_date < target,
                ),
            )
            .where(Client.active == 1, Client.created_date <= target)
            .group_by(Client.client_id)
        ).all()
        eligible_clients = [
            cid for cid, first_order in eligible_rows if first_order is not None and (target - first_order).days >= 28
        ]
        if eligible_clients:
            qty_rows = db.execute(
                select(
                    CustomerOrder.client_id,
                    OrderLine.item_code,
                    OrderLine.kind_code,
                    func.sum(OrderLine.qty),
                )
                .join(OrderLine, OrderLine.order_id == CustomerOrder.order_id)
                .where(
                    CustomerOrder.client_id.in_(eligible_clients),
                    CustomerOrder.status != "취소",
                    CustomerOrder.order_date > target - timedelta(days=28),
                    CustomerOrder.order_date <= target,
                )
                .group_by(CustomerOrder.client_id, OrderLine.item_code, OrderLine.kind_code)
            ).all()
            if qty_rows:
                sales_rows = [
                    dict(
                        base_date=target,
                        item_code=item_code,
                        kind_code=kind_code,
                        client_id=client_id,
                        target_date=target + timedelta(days=d),
                        pred_qty=(Decimal(total) / 28).quantize(Decimal("0.01")),
                    )
                    for client_id, item_code, kind_code, total in qty_rows
                    for d in range(1, 8)
                ]
                for start in range(0, len(sales_rows), 1000):
                    db.execute(insert(SalesForecast), sales_rows[start : start + 1000])


def change_base_date(sessions: sessionmaker, request: BaseDateChange) -> BaseDateChangeResult:
    from app.services import demo_replay_service  # 시연 DB 면 사이 날짜 데이터를 하루씩 들인다

    try:
        with sessions() as db:
            replay = demo_replay_service.enabled(db)
        if replay:
            return demo_replay_service.advance(sessions, request.base_date)
        with sessions.begin() as db:
            discarded = stage_base_date_change(db, request)
            setting = _get_setting(db)
            # 갱신 초안 추천가가 새 기준일의 예측값을 쓰므로 예측값을 먼저 만든다
            _ensure_forecasts_for_date(db, discarded.base_date)
            drafts_created = stage_renewal_drafts(db, setting)
            return BaseDateChangeResult(**discarded.model_dump(), drafts_created=drafts_created)
    except RecommendationError as error:
        raise recommendation_http_error(error) from None
    except SQLAlchemyError:
        raise HTTPException(500, detail={
            "code": "SETTING_WRITE_FAILED",
            "message": "기준 날짜 변경을 저장하지 못했습니다",
        }) from None
