from typing import Annotated

from fastapi import APIRouter, Depends, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.routers.auth import get_rtr_session_factory
from app.schemas.user import Account as AccountResponse
from app.services import auth_service, notification_service


router = APIRouter(prefix="/api/notifications", tags=["notifications"])
bearer_scheme = HTTPBearer(auto_error=False)


class NotificationReadRequest(BaseModel):
    notification_id: int | None = None


def require_authenticated_account(
    db: Annotated[Session, Depends(get_db)],
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Security(bearer_scheme),
    ],
) -> AccountResponse:
    token = credentials.credentials if credentials is not None else None
    return auth_service.authenticate_token(db, token)


@router.get("")
def list_my_notifications(
    db: Annotated[Session, Depends(get_db)],
    account: Annotated[AccountResponse, Depends(require_authenticated_account)],
) -> dict:
    return notification_service.list_notifications(db, account)


@router.post("/read")
def mark_my_notifications_read(
    account: Annotated[AccountResponse, Depends(require_authenticated_account)],
    sessions: Annotated[sessionmaker, Depends(get_rtr_session_factory)],
    body: NotificationReadRequest | None = None,
) -> dict:
    target_id = body.notification_id if body is not None else None
    return notification_service.mark_notifications_read(sessions, account, target_id)
