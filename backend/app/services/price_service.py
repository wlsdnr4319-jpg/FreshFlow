from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import AuctionPrice, Product
from app.schemas.price import AuctionPriceItem, PriceHistory, ProductItem
from app.services.inbound_service import get_base_date


def list_products(db: Session, *, category: str | None, q: str | None) -> list[ProductItem]:
    stmt = select(Product).order_by(Product.item_code, Product.kind_code)
    if category is not None:
        stmt = stmt.where(Product.category == category)
    if q is not None:
        stmt = stmt.where(or_(Product.item_name.contains(q, autoescape=True), Product.kind_name.contains(q, autoescape=True)))
    return [ProductItem.model_validate(product) for product in db.scalars(stmt)]


def _window_start(end: date, days: int) -> date:
    return end - timedelta(days=min(days - 1, end.toordinal() - 1))


def price_averages(
    db: Session, item_code: str, kind_code: str, base_date: date,
) -> tuple[Decimal | None, Decimal | None]:
    """Return unrounded P7 (with fallback) and P3 for the business date."""
    matching = (
        AuctionPrice.item_code == item_code,
        AuctionPrice.kind_code == kind_code,
        AuctionPrice.price_date <= base_date,
    )
    p7, p3 = (
        _window_average(db, matching, _window_start(base_date, days)) for days in (7, 3)
    )
    if p7 is None:
        recent = db.scalar(
            select(AuctionPrice.price).where(*matching).order_by(AuctionPrice.price_date.desc()).limit(1)
        )
        p7 = Decimal(recent) if recent is not None else None
    return p7, p3


def _window_average(db: Session, matching: tuple, start: date) -> Decimal | None:
    total, count = db.execute(
        select(func.sum(AuctionPrice.price), func.count()).where(*matching, AuctionPrice.price_date >= start)
    ).one()
    return Decimal(total) / count if count else None


def _rounded_price(value: Decimal | None) -> int | None:
    return int(value.to_integral_value(rounding=ROUND_HALF_UP)) if value is not None else None


def get_price_history(
    db: Session, item_code: str, kind_code: str, from_date: date | None, to_date: date | None,
) -> PriceHistory:
    base_date = get_base_date(db)
    resolved_to = to_date or base_date
    resolved_from = from_date or _window_start(resolved_to, 30)
    if resolved_from > resolved_to:
        raise HTTPException(400, detail={"code": "BAD_DATE", "message": "시작일은 종료일보다 늦을 수 없습니다"})

    product = db.get(Product, (item_code, kind_code))
    if product is None:
        raise HTTPException(404, detail={"code": "NOT_FOUND", "message": "품종을 찾을 수 없습니다"})

    effective_to = min(resolved_to, base_date)
    stmt = select(AuctionPrice.price_date, AuctionPrice.price).where(
        AuctionPrice.item_code == item_code,
        AuctionPrice.kind_code == kind_code,
        AuctionPrice.price_date.between(resolved_from, effective_to),
    ).order_by(AuctionPrice.price_date)
    prices = [AuctionPriceItem(price_date=day, price=price) for day, price in db.execute(stmt)]
    p7, p3 = price_averages(db, item_code, kind_code, base_date)
    return PriceHistory(
        item_code=product.item_code,
        kind_code=product.kind_code,
        market=product.market,
        p7=_rounded_price(p7),
        p3=_rounded_price(p3),
        prices=prices,
    )
