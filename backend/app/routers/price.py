from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Security
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.inbound import bearer_scheme, require_admin
from app.schemas.price import PriceHistory, ProductItem
from app.services import auth_service, price_service


def require_account(
    db: Annotated[Session, Depends(get_db)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer_scheme)],
) -> None:
    auth_service.authenticate_token(db, credentials.credentials if credentials else None)


router = APIRouter(prefix="/api/products", tags=["products"], dependencies=[Depends(require_account)])
admin_router = APIRouter(
    prefix="/api/admin/products", tags=["admin-prices"], dependencies=[Depends(require_admin)],
)


@router.get("")
def list_products(
    db: Annotated[Session, Depends(get_db)],
    category: str | None = None,
    q: str | None = None,
) -> list[ProductItem]:
    return price_service.list_products(db, category=category, q=q)


@admin_router.get("/{item_code}/{kind_code}/prices")
def get_price_history(
    item_code: str,
    kind_code: str,
    db: Annotated[Session, Depends(get_db)],
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
) -> PriceHistory:
    return price_service.get_price_history(db, item_code, kind_code, from_date, to_date)
