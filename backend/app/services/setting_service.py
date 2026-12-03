from datetime import date

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.models import Setting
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


def change_base_date(sessions: sessionmaker, request: BaseDateChange) -> BaseDateChangeResult:
    try:
        with sessions.begin() as db:
            discarded = stage_base_date_change(db, request)
            setting = _get_setting(db)
            drafts_created = stage_renewal_drafts(db, setting)
            return BaseDateChangeResult(**discarded.model_dump(), drafts_created=drafts_created)
    except RecommendationError as error:
        raise recommendation_http_error(error) from None
    except SQLAlchemyError:
        raise HTTPException(500, detail={
            "code": "SETTING_WRITE_FAILED",
            "message": "기준 날짜 변경을 저장하지 못했습니다",
        }) from None
