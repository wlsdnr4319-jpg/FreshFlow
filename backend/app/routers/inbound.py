from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Security, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.inventory import (
    LotExpireUpdateRequest,
    LotItem,
    LotUploadResponse,
)
from app.schemas.user import Account as AccountResponse
from app.services import auth_service, inbound_service

bearer_scheme = HTTPBearer(auto_error=False)


def require_admin(
    db: Annotated[Session, Depends(get_db)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer_scheme)],
) -> AccountResponse:
    """Authenticate Bearer JWT and require the `admin` role."""
    token = credentials.credentials if credentials is not None else None
    return auth_service.authenticate_token(db, token, required_role="admin")


router = APIRouter(
    prefix="/api/admin/lots",
    tags=["admin-inbound"],
    dependencies=[Depends(require_admin)],
)


@router.post("/upload", status_code=201, response_model=LotUploadResponse)
async def upload_lots(
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
) -> LotUploadResponse:
    content = await file.read()
    return inbound_service.upload_lots_csv(db, content)


@router.get("", response_model=list[LotItem])
def list_lots(
    db: Annotated[Session, Depends(get_db)],
    item_code: str | None = None,
    kind_code: str | None = None,
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    remaining: bool = False,
    discarded: bool = False,
) -> list[LotItem]:
    return inbound_service.list_lots(
        db,
        item_code=item_code,
        kind_code=kind_code,
        from_date=from_date,
        to_date=to_date,
        remaining=remaining,
        discarded=discarded,
    )


@router.patch("/{lot_id}", response_model=LotItem)
def update_lot_expire_date(
    lot_id: str,
    request: LotExpireUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> LotItem:
    return inbound_service.update_lot_expire_date(db, lot_id, request)
