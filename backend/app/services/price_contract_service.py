from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import TYPE_CHECKING

from fastapi import HTTPException
from sqlalchemy import and_, exists, func, inspect, select
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    AuctionPrice, Client, CustomerOrder, InventoryLot, OrderLine, PriceContract, PriceContractLine, Product, Setting,
)
from app.schemas.price_contract import (
    AddedContractItem,
    BulkContractItem,
    BulkContractResult,
    ContractCandidate,
    ContractChange,
    ContractDetail,
    ContractHeader,
    ContractItem,
    ContractLine,
    ContractStatus,
    DraftChanges,
    SkippedContractItem,
    UserContract,
)
from app.services.price_service import price_averages

if TYPE_CHECKING:
    from app.models.price_forecast import PriceForecast

CONTRACT_CYCLE_DAYS = 14
RENEWAL_DRAFT_LEAD_DAYS = 3
ORDER_HISTORY_DAYS = 28  # 계약 품종을 고를 때 보는 최근 주문 기간 (계약 2회분)


def current_contract_period(contract_start: date, base_date: date) -> tuple[date, date]:
    if base_date < contract_start:
        raise HTTPException(
            503,
            detail={"code": "SETTING_UNAVAILABLE", "message": "기준 날짜가 계약 주기 시작일보다 빠릅니다"},
        )
    elapsed = (base_date - contract_start).days
    start = contract_start + timedelta(days=elapsed // CONTRACT_CYCLE_DAYS * CONTRACT_CYCLE_DAYS)
    return start, start + timedelta(days=CONTRACT_CYCLE_DAYS - 1)


def _contract_id(client_id: str, start: date) -> str:
    return f"CT-{start:%Y%m%d}-{client_id.replace('-', '')}"


def add_initial_contract(db: Session, client: Client, contract_start: date) -> PriceContract:
    _, end = current_contract_period(contract_start, client.created_date)
    contract = PriceContract(
        contract_id=_contract_id(client.client_id, client.created_date),
        client_id=client.client_id,
        start_date=client.created_date,
        end_date=end,
        status="초안",
    )
    db.add(contract)
    return contract


class RecommendationError(ValueError):
    """A missing dependency or invalid input prevents a recommendation."""

    def __init__(self, code: str, product_key: tuple[str, str] | None = None):
        self.code = code
        self.product_key = product_key
        super().__init__(code, product_key)


@dataclass(frozen=True)
class PriceCalculation:
    p7: Decimal
    p2: Decimal
    applied_margin: Decimal
    raw_base_cost: Decimal
    average_option: Decimal
    floor_option: Decimal
    recent_price: int
    pred_price: int | None
    buffer_rate: Decimal
    base_cost: int
    suggested_price: int
    use_model: int
    volatile: int

    @property
    def unit_price(self) -> int:
        return self.suggested_price


@dataclass(frozen=True)
class ProductRecommendation:
    item_code: str
    kind_code: str
    price: PriceCalculation


def _finite(value: Decimal | int) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (Decimal, int)):
        raise RecommendationError("INVALID_CALCULATION_INPUT")
    result = Decimal(value)
    if not result.is_finite():
        raise RecommendationError("INVALID_CALCULATION_INPUT")
    return result


def _stored_price(value: Decimal, step: int = 1) -> int:
    rounded = (value / step).to_integral_value(rounding=ROUND_HALF_UP) * step
    if not 1 <= rounded <= 2_147_483_647:
        raise RecommendationError("PRICE_OUT_OF_RANGE")
    return int(rounded)


def calculate_recommended_price(
    *, p7: Decimal, pred_price: int, buffer_rate: Decimal, use_model: int, volatile: int,
    base_margin: Decimal, margin_adj: Decimal, min_margin: Decimal,
) -> PriceCalculation:
    if type(use_model) is not int or use_model not in (0, 1) or type(volatile) is not int or volatile not in (0, 1):
        raise RecommendationError("INVALID_FORECAST")
    if type(pred_price) is not int or not 1 <= pred_price <= 2_147_483_647:
        raise RecommendationError("INVALID_FORECAST")
    buffer = _finite(buffer_rate)
    if not 0 <= buffer <= 1:
        raise RecommendationError("INVALID_FORECAST")
    p7 = _finite(p7)
    if not 0 < p7 <= 2_147_483_647:
        raise RecommendationError("PRICE_OUT_OF_RANGE")
    p2 = Decimal(pred_price) if use_model else p7
    margin = _finite(base_margin) + _finite(margin_adj)
    cost = (p7 + p2) / 2
    average = (p7 + p2 * (1 + buffer)) / 2 * (1 + margin)
    floor = max(p7, p2) * (1 + _finite(min_margin))
    return PriceCalculation(
        p7=p7, p2=p2, applied_margin=margin, raw_base_cost=cost, average_option=average,
        floor_option=floor, recent_price=_stored_price(p7), pred_price=pred_price if use_model else None,
        buffer_rate=buffer, base_cost=_stored_price(cost), suggested_price=_stored_price(max(average, floor), 10),
        use_model=use_model, volatile=volatile,
    )


def _missing_mysql_table(error: DBAPIError) -> bool:
    return getattr(error.orig, "args", ())[:1] == (1146,)


def sellable_product_keys(db: Session, base_date: date) -> list[tuple[str, str]]:
    stock = exists().where(
        InventoryLot.item_code == Product.item_code,
        InventoryLot.kind_code == Product.kind_code,
        InventoryLot.current_qty > 0,
        InventoryLot.auction_date <= base_date,
        InventoryLot.expire_date >= base_date,
    )
    start = base_date - timedelta(days=min(6, base_date.toordinal() - 1))
    recent_price = exists().where(
        AuctionPrice.item_code == Product.item_code,
        AuctionPrice.kind_code == Product.kind_code,
        AuctionPrice.price_date.between(start, base_date),
    )
    stmt = select(Product.item_code, Product.kind_code).where(
        stock | recent_price,
    ).order_by(Product.item_code, Product.kind_code)
    try:
        return [(item, kind) for item, kind in db.execute(stmt)]
    except DBAPIError as error:
        if _missing_mysql_table(error) and not inspect(db.connection()).has_table(InventoryLot.__tablename__):
            raise RecommendationError("INVENTORY_TABLE_UNAVAILABLE") from error
        raise


def ordered_product_keys(db: Session, client_id: str | None, base_date: date) -> set[tuple[str, str]]:
    """최근 ORDER_HISTORY_DAYS 일 동안 취소되지 않은 주문에 나온 품종 (client_id=None 이면 전체 거래처)."""
    start = base_date - timedelta(days=ORDER_HISTORY_DAYS - 1)
    stmt = (
        select(OrderLine.item_code, OrderLine.kind_code).distinct()
        .join(CustomerOrder, CustomerOrder.order_id == OrderLine.order_id)
        .where(CustomerOrder.status != "취소", CustomerOrder.order_date.between(start, base_date))
    )
    if client_id is not None:
        stmt = stmt.where(CustomerOrder.client_id == client_id)
    return {(item, kind) for item, kind in db.execute(stmt)}


def contract_product_keys(db: Session, client_id: str, base_date: date) -> list[tuple[str, str]]:
    """새 계약에 넣을 품종: 판매 가능 품종 중 그 거래처가 최근에 주문한 것.

    주문 이력이 없는 신규 거래처는 전체 거래처의 최근 주문 품종, 주문이 아예 없으면 판매 가능 품종 전부.
    빠진 품종은 담당자가 '품종 추가'(후보 목록)로 넣는다.
    """
    sellable = sellable_product_keys(db, base_date)
    ordered = ordered_product_keys(db, client_id, base_date) or ordered_product_keys(db, None, base_date)
    return [key for key in sellable if key in ordered] if ordered else sellable


def get_price_forecast(db: Session, base_date: date, item_code: str, kind_code: str) -> "PriceForecast":
    # Keep forecast metadata out of unrelated imports until this query is used.
    from app.models.price_forecast import PriceForecast

    key = item_code, kind_code
    try:
        forecast = db.get(PriceForecast, (base_date, *key))
    except DBAPIError as error:
        if _missing_mysql_table(error):
            raise RecommendationError("FORECAST_TABLE_UNAVAILABLE", key) from error
        raise
    if forecast is None:
        raise RecommendationError("FORECAST_NOT_FOUND", key)
    return forecast


def recommend_product(
    db: Session, setting: Setting, client: Client, item_code: str, kind_code: str,
) -> ProductRecommendation:
    key = item_code, kind_code
    p7, _ = price_averages(db, *key, setting.base_date)
    if p7 is None:
        raise RecommendationError("AUCTION_PRICE_NOT_FOUND", key)
    forecast = get_price_forecast(db, setting.base_date, *key)
    try:
        price = calculate_recommended_price(
            p7=p7, pred_price=forecast.pred_price, buffer_rate=forecast.buffer_rate,
            use_model=forecast.use_model, volatile=forecast.volatile, base_margin=setting.base_margin,
            margin_adj=client.margin_adj, min_margin=setting.min_margin,
        )
    except RecommendationError as error:
        raise RecommendationError(error.code, key) from error
    return ProductRecommendation(*key, price)


def recommend_client_products(db: Session, setting: Setting, client: Client) -> list[ProductRecommendation]:
    recommendations = []
    for key in contract_product_keys(db, client.client_id, setting.base_date):
        try:
            recommendations.append(recommend_product(db, setting, client, *key))
        except RecommendationError as error:
            if error.code != "AUCTION_PRICE_NOT_FOUND":
                raise
    return recommendations


def add_draft_contract_lines(db: Session, contract: PriceContract, setting: Setting, client: Client) -> None:
    recommendations = recommend_client_products(db, setting, client)
    if not recommendations:
        # Do not mistake an unavailable forecast table for an eligible empty draft.
        from app.models.price_forecast import PriceForecast

        if not inspect(db.connection()).has_table(PriceForecast.__tablename__):
            raise RecommendationError("FORECAST_TABLE_UNAVAILABLE")
    db.add_all(
        PriceContractLine(
            contract_id=contract.contract_id, item_code=row.item_code, kind_code=row.kind_code,
            valid_from=contract.start_date, recent_price=row.price.recent_price,
            pred_price=row.price.pred_price, buffer_rate=row.price.buffer_rate, base_cost=row.price.base_cost,
            suggested_price=row.price.suggested_price, unit_price=row.price.unit_price, volatile=row.price.volatile,
            is_active=1, reason=None, changed_by=None,
        )
        for row in recommendations
    )


def _contract_error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": message})


def _contract_setting(db: Session, *, lock: bool = False) -> Setting:
    setting = db.get(Setting, 1, with_for_update=lock)
    if setting is None:
        raise _contract_error(503, "SETTING_UNAVAILABLE", "운영 설정이 없습니다")
    return setting


def _contract(db: Session, contract_id: str, *, lock: bool = False) -> PriceContract:
    contract = db.get(PriceContract, contract_id, with_for_update=lock)
    if contract is None:
        raise _contract_error(404, "NOT_FOUND", "계약을 찾을 수 없습니다")
    return contract


def _contract_lines(db: Session, contract_id: str, *, through: date | None = None):
    stmt = (
        select(PriceContractLine, Product)
        .join(Product, and_(Product.item_code == PriceContractLine.item_code,
                            Product.kind_code == PriceContractLine.kind_code))
        .where(PriceContractLine.contract_id == contract_id)
        .order_by(PriceContractLine.item_code, PriceContractLine.kind_code, PriceContractLine.valid_from)
    )
    if through is not None:
        stmt = stmt.where(PriceContractLine.valid_from <= through)
    return db.execute(stmt).all()


def _latest_by_product(rows, on_date: date):
    # The caller supplies rows in ascending valid_from order.
    return {(line.item_code, line.kind_code): (line, product)
            for line, product in rows if line.valid_from <= on_date}


def get_user_contract(db: Session, client_id: str | None) -> UserContract:
    today = _contract_setting(db).base_date
    contract = db.scalar(select(PriceContract).where(
        PriceContract.client_id == client_id, PriceContract.status == "확정",
        PriceContract.start_date <= today, PriceContract.end_date >= today,
    ).order_by(PriceContract.start_date.desc()).limit(1))
    if contract is None:
        return UserContract(contract_id=None, start_date=None, end_date=None, items=[])
    latest = _latest_by_product(_contract_lines(db, contract.contract_id, through=today), today)
    return UserContract(
        contract_id=contract.contract_id, start_date=contract.start_date, end_date=contract.end_date,
        items=[ContractItem(item_code=line.item_code, kind_code=line.kind_code, item_name=product.item_name,
                            kind_name=product.kind_name, category=product.category, unit_price=line.unit_price)
               for line, product in latest.values() if line.is_active],
    )


def _contract_header(contract: PriceContract, client: Client) -> ContractHeader:
    return ContractHeader(
        contract_id=contract.contract_id, client_id=client.client_id, client_name=client.name,
        start_date=contract.start_date, end_date=contract.end_date, status=contract.status,
        confirmed_by=contract.confirmed_by, confirmed_at=contract.confirmed_at,
    )


def list_contracts(
    db: Session, *, client_id: str | None, status: ContractStatus | None, on_date: date | None,
) -> list[ContractHeader]:
    stmt = select(PriceContract, Client).join(Client, Client.client_id == PriceContract.client_id)
    if client_id is not None:
        stmt = stmt.where(PriceContract.client_id == client_id)
    if status is not None:
        stmt = stmt.where(PriceContract.status == status)
    if on_date is not None:
        stmt = stmt.where(PriceContract.start_date <= on_date, PriceContract.end_date >= on_date)
    return [_contract_header(contract, client) for contract, client in db.execute(stmt)]


def _line_response(line: PriceContractLine, product: Product, *, current: bool) -> ContractLine:
    return ContractLine(
        item_code=line.item_code, kind_code=line.kind_code, item_name=product.item_name,
        kind_name=product.kind_name, valid_from=line.valid_from, recent_price=line.recent_price,
        pred_price=line.pred_price, buffer_rate=line.buffer_rate, base_cost=line.base_cost,
        suggested_price=line.suggested_price, unit_price=line.unit_price, volatile=line.volatile,
        is_active=line.is_active, reason=line.reason, changed_by=line.changed_by, current=current,
    )


def get_contract_detail(db: Session, contract_id: str) -> ContractDetail:
    contract = _contract(db, contract_id)
    setting = _contract_setting(db)
    today = setting.base_date
    client = db.get(Client, contract.client_id)
    rows = _contract_lines(db, contract_id)
    as_of = max(today, contract.start_date) if contract.status == "초안" else today
    latest = _latest_by_product(rows, as_of) if contract.start_date <= as_of <= contract.end_date else {}
    current_keys = {line for line, _ in latest.values()}
    return ContractDetail(
        **_contract_header(contract, client).model_dump(),
        margin=setting.base_margin + client.margin_adj,
        lines=[_line_response(line, product, current=line in current_keys) for line, product in rows],
    )

def recommendation_http_error(error: RecommendationError) -> HTTPException:
    if error.code in {"INVENTORY_TABLE_UNAVAILABLE", "FORECAST_TABLE_UNAVAILABLE", "FORECAST_NOT_FOUND"}:
        return _contract_error(503, "CONTRACT_RECOMMENDATION_UNAVAILABLE", "계약 추천가를 생성할 수 없습니다")
    return _contract_error(500, "CONTRACT_WRITE_FAILED", "계약 변경을 저장하지 못했습니다")


@contextmanager
def _contract_write(sessions: sessionmaker):
    try:
        with sessions.begin() as db:
            yield db
    except RecommendationError as error:
        raise recommendation_http_error(error) from None
    except SQLAlchemyError:
        raise _contract_error(500, "CONTRACT_WRITE_FAILED", "계약 변경을 저장하지 못했습니다") from None


def _in_contract_period(contract: PriceContract, today: date) -> bool:
    return contract.start_date <= today <= contract.end_date


def _require_current_contract(contract: PriceContract, today: date) -> None:
    if contract.status != "확정" or not _in_contract_period(contract, today):
        raise _contract_error(409, "CONTRACT_STATE", "계약 기간 내 확정 계약만 변경할 수 있습니다")


def _item_state(rows, key: tuple[str, str], today: date) -> tuple[str, PriceContractLine | None]:
    latest = _latest_by_product(rows, today).get(key)
    if latest is not None:
        line, _ = latest
        return ("selling" if line.is_active else "stopped"), line
    if any((line.item_code, line.kind_code) == key for line, _ in rows):
        return "future", None
    return "absent", None


def _unavailable_item() -> HTTPException:
    return _contract_error(400, "NOT_IN_CONTRACT", "추천가를 계산할 수 있는 판매 가능 품종이 아닙니다")


def _eligible_products(db: Session, setting: Setting) -> set[tuple[str, str]]:
    return set(sellable_product_keys(db, setting.base_date))


def _new_item_recommendation(
    db: Session, setting: Setting, client: Client, key: tuple[str, str], eligible: set[tuple[str, str]],
) -> PriceCalculation:
    if key not in eligible:
        raise _unavailable_item()
    try:
        return recommend_product(db, setting, client, *key).price
    except RecommendationError as error:
        if error.code == "AUCTION_PRICE_NOT_FOUND":
            raise _unavailable_item() from None
        raise


def _write_line(
    db: Session, contract: PriceContract, key: tuple[str, str], valid_from: date,
    basis: PriceCalculation | PriceContractLine, *, previous: PriceContractLine | None = None,
    unit_price: int, is_active: int = 1, reason: str | None = None, admin_id: str,
) -> PriceContractLine:
    line = previous
    if line is None or line.valid_from != valid_from:
        line = PriceContractLine(contract_id=contract.contract_id, item_code=key[0],
                                 kind_code=key[1], valid_from=valid_from)
        db.add(line)
    line.recent_price = basis.recent_price
    line.pred_price = basis.pred_price
    line.buffer_rate = basis.buffer_rate
    line.base_cost = basis.base_cost
    line.suggested_price = basis.suggested_price
    line.volatile = basis.volatile
    line.unit_price = unit_price
    line.is_active = is_active
    line.reason = reason
    line.changed_by = admin_id
    line.changed_at = func.now()
    return line


def _add_or_resume(
    db: Session, contract: PriceContract, setting: Setting, key: tuple[str, str],
    previous: PriceContractLine | None, eligible: set[tuple[str, str]], *,
    unit_price: int | None, reason: str, admin_id: str,
) -> PriceContractLine:
    price = _new_item_recommendation(db, setting, db.get(Client, contract.client_id), key, eligible)
    return _write_line(db, contract, key, setting.base_date, price, previous=previous,
                       unit_price=price.unit_price if unit_price is None else unit_price,
                       reason=reason, admin_id=admin_id)


def _future_item_error() -> HTTPException:
    return _contract_error(409, "CONTRACT_STATE", "미래 적용 줄이 있는 품종은 추가할 수 없습니다")


def change_contract(
    sessions: sessionmaker, contract_id: str, request: ContractChange, admin_id: str,
) -> ContractLine:
    with _contract_write(sessions) as db:
        setting = _contract_setting(db, lock=True)
        contract = _contract(db, contract_id, lock=True)
        today = setting.base_date
        _require_current_contract(contract, today)
        stop = request.is_active == 0
        if stop and request.unit_price is not None:
            raise _contract_error(400, "BAD_REQUEST", "판매 중단과 가격 변경을 함께 요청할 수 없습니다")
        product = db.get(Product, (request.item_code, request.kind_code))
        if product is None:
            raise _unavailable_item()
        key = product.item_code, product.kind_code
        state, previous = _item_state(_contract_lines(db, contract_id), key, today)
        if state == "future":
            raise _future_item_error()
        if stop or state == "selling":
            if previous is None:
                raise _contract_error(400, "NOT_IN_CONTRACT", "계약에 포함된 품종만 판매를 중단할 수 있습니다")
            unit_price = previous.unit_price if stop else request.unit_price
            if unit_price is None:
                raise _contract_error(400, "BAD_REQUEST", "가격 변경에는 계약가가 필요합니다")
            line = _write_line(db, contract, key, today, previous, previous=previous, unit_price=unit_price,
                               is_active=int(not stop), reason=request.reason, admin_id=admin_id)
        else:
            line = _add_or_resume(db, contract, setting, key, previous, _eligible_products(db, setting),
                                  unit_price=request.unit_price, reason=request.reason, admin_id=admin_id)
        db.flush()
        return _line_response(line, product, current=True)


def patch_draft_lines(
    sessions: sessionmaker, contract_id: str, request: DraftChanges, admin_id: str,
) -> list[ContractLine]:
    with _contract_write(sessions) as db:
        setting = _contract_setting(db, lock=True)
        contract = _contract(db, contract_id, lock=True)
        if contract.status != "초안":
            raise _contract_error(409, "CONTRACT_STATE", "초안 계약만 수정할 수 있습니다")
        by_key: dict[tuple[str, str], list[PriceContractLine]] = {}
        for line, _ in _contract_lines(db, contract_id):
            by_key.setdefault((line.item_code, line.kind_code), []).append(line)
        eligible = None
        seen = set()
        changed = []
        for change in request.lines:
            if change.remove and (change.add or change.unit_price is not None):
                raise _contract_error(400, "BAD_REQUEST", "삭제와 추가 또는 가격 변경을 함께 요청할 수 없습니다")
            product = db.get(Product, (change.item_code, change.kind_code))
            if product is None:
                raise _unavailable_item()
            key = product.item_code, product.kind_code
            previous = by_key.get(key)
            if key in seen or (change.add and previous):
                raise _contract_error(400, "DUPLICATE_ITEM", "품종이 중복되었습니다")
            seen.add(key)
            if change.add:
                if eligible is None:
                    eligible = _eligible_products(db, setting)
                price = _new_item_recommendation(db, setting, db.get(Client, contract.client_id), key, eligible)
                line = _write_line(db, contract, key, contract.start_date, price, admin_id=admin_id,
                                   unit_price=price.unit_price if change.unit_price is None else change.unit_price)
            elif not previous:
                raise _contract_error(400, "NOT_IN_CONTRACT", "초안에 포함되지 않은 품종입니다")
            elif change.remove:
                for line in previous:
                    db.delete(line)
                continue
            else:
                if change.unit_price is None:
                    raise _contract_error(400, "BAD_REQUEST", "가격 변경에는 계약가가 필요합니다")
                line = previous[-1]
                line.unit_price = change.unit_price
                line.changed_by = admin_id
                line.changed_at = func.now()
            changed.append((line, product))
        db.flush()
        as_of = max(setting.base_date, contract.start_date)
        latest = _latest_by_product(_contract_lines(db, contract_id), as_of) if as_of <= contract.end_date else {}
        return [_line_response(line, product, current=latest.get((line.item_code, line.kind_code), (None,))[0] is line)
                for line, product in changed]


def add_current_items(sessions: sessionmaker, request: BulkContractItem, admin_id: str) -> BulkContractResult:
    with _contract_write(sessions) as db:
        setting = _contract_setting(db, lock=True)
        today = setting.base_date
        contracts = db.scalars(
            select(PriceContract).join(Client, Client.client_id == PriceContract.client_id).where(
                Client.active == 1, PriceContract.status == "확정",
                PriceContract.start_date <= today, PriceContract.end_date >= today,
            ).order_by(PriceContract.contract_id).with_for_update()
        ).all()
        product = db.get(Product, (request.item_code, request.kind_code))
        if product is None:
            raise _unavailable_item()
        key = product.item_code, product.kind_code
        eligible = _eligible_products(db, setting)
        if key not in eligible or price_averages(db, *key, today)[0] is None:
            raise _unavailable_item()
        result = BulkContractResult(added=[], skipped=[])
        for contract in contracts:
            state, previous = _item_state(_contract_lines(db, contract.contract_id), key, today)
            if state == "selling":
                result.skipped.append(SkippedContractItem(contract_id=contract.contract_id, reason="이미 판매 중"))
                continue
            if state == "future":
                raise _future_item_error()
            line = _add_or_resume(db, contract, setting, key, previous, eligible,
                                  unit_price=None, reason=request.reason, admin_id=admin_id)
            result.added.append(AddedContractItem(contract_id=contract.contract_id, unit_price=line.unit_price,
                                                  resumed=state == "stopped"))
        return result


def list_candidates(db: Session, contract_id: str) -> list[ContractCandidate]:
    contract = _contract(db, contract_id)
    setting = _contract_setting(db)
    today = setting.base_date
    draft = contract.status == "초안"
    if not draft:
        _require_current_contract(contract, today)
    rows = _contract_lines(db, contract_id)
    included = {(line.item_code, line.kind_code) for line, _ in rows}
    client = db.get(Client, contract.client_id)
    candidates = []
    try:
        for key in sellable_product_keys(db, today):
            if draft and key in included:
                continue
            state, _ = _item_state(rows, key, today)
            if state in {"selling", "future"}:
                continue
            try:
                price = recommend_product(db, setting, client, *key).price
            except RecommendationError as error:
                if error.code == "AUCTION_PRICE_NOT_FOUND":
                    continue
                raise
            product = db.get(Product, key)
            candidates.append(ContractCandidate(
                item_code=key[0], kind_code=key[1], item_name=product.item_name, kind_name=product.kind_name,
                recent_price=price.recent_price, pred_price=price.pred_price, buffer_rate=price.buffer_rate,
                suggested_price=price.suggested_price, volatile=price.volatile, stopped=state == "stopped",
            ))
    except RecommendationError as error:
        raise recommendation_http_error(error) from None
    return candidates


def _overlap_conditions(start: date, end: date):
    return PriceContract.start_date <= end, PriceContract.end_date >= start


def confirm_contract(sessions: sessionmaker, contract_id: str, admin_id: str) -> ContractDetail:
    with _contract_write(sessions) as db:
        _contract_setting(db, lock=True)
        contract = _contract(db, contract_id, lock=True)
        if contract.status == "확정":
            return get_contract_detail(db, contract_id)

        client = db.get(Client, contract.client_id, with_for_update=True)
        if not client.active:
            raise _contract_error(400, "BAD_REQUEST", "사용 중지 거래처의 계약은 확정할 수 없습니다")
        if not db.scalar(select(exists().where(PriceContractLine.contract_id == contract.contract_id))):
            raise _contract_error(400, "BAD_REQUEST", "계약 줄이 없는 초안은 확정할 수 없습니다")
        overlaps = db.scalar(select(exists().where(
            PriceContract.client_id == contract.client_id,
            PriceContract.contract_id != contract.contract_id,
            *_overlap_conditions(contract.start_date, contract.end_date),
        )))
        if overlaps:
            raise _contract_error(409, "CONTRACT_OVERLAP", "같은 거래처의 계약 기간이 겹칩니다")

        contract.status = "확정"
        contract.confirmed_by = admin_id
        contract.confirmed_at = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        db.flush()
        return get_contract_detail(db, contract_id)


def stage_renewal_drafts(db: Session, setting: Setting) -> int:
    """Stage next-cycle drafts using the caller's locked, target-date setting.

    The caller holds the singleton setting lock and stages any lot disposal first.
    """
    today = setting.base_date
    _, current_end = current_contract_period(setting.contract_start, today)
    start = current_end + timedelta(days=1)
    if (start - today).days > RENEWAL_DRAFT_LEAD_DAYS:
        return 0
    end = start + timedelta(days=CONTRACT_CYCLE_DAYS - 1)

    overlaps = defaultdict(list)
    for contract in db.scalars(
        select(PriceContract).where(*_overlap_conditions(start, end))
        .order_by(PriceContract.contract_id).with_for_update()
    ):
        overlaps[contract.client_id].append(contract)
    clients = db.scalars(
        select(Client).where(Client.active == 1).order_by(Client.client_id)
        .with_for_update().execution_options(populate_existing=True)
    ).all()
    pending = []
    for client in clients:
        existing = overlaps[client.client_id]
        if any((row.start_date, row.end_date) != (start, end) for row in existing):
            raise _contract_error(409, "CONTRACT_OVERLAP", "같은 거래처의 계약 기간이 겹칩니다")
        if not existing:
            pending.append(client)

    for client in pending:
        contract = PriceContract(
            contract_id=_contract_id(client.client_id, start), client_id=client.client_id,
            start_date=start, end_date=end, status="초안", confirmed_by=None, confirmed_at=None,
        )
        db.add(contract)
        db.flush()
        add_draft_contract_lines(db, contract, setting, client)
        db.flush()
    return len(pending)
