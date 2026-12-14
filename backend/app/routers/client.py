from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.routers.auth import get_rtr_session_factory
from app.routers.inbound import require_admin
from app.schemas.client import ClientCreate, ClientCreated, ClientListItem, ClientPasswordReset, ClientRecord, ClientUpdate
from app.services import client_service

router = APIRouter(
    prefix="/api/admin/clients", tags=["admin-clients"], dependencies=[Depends(require_admin)],
)
SessionFactory = Annotated[sessionmaker, Depends(get_rtr_session_factory)]


@router.get("")
def list_clients(
    db: Annotated[Session, Depends(get_db)],
    active: Annotated[int | None, Query(ge=0, le=1)] = None,
) -> list[ClientListItem]:
    return client_service.list_clients(db, active)


@router.post("", status_code=201)
def create_client(request: ClientCreate, sessions: SessionFactory) -> ClientCreated:
    return client_service.create_client(sessions, request)


@router.patch("/{client_id}")
def update_client(client_id: str, request: ClientUpdate, sessions: SessionFactory) -> ClientRecord:
    return client_service.update_client(sessions, client_id, request)


@router.put("/{client_id}/password", status_code=204)
def reset_password(client_id: str, request: ClientPasswordReset, sessions: SessionFactory) -> Response:
    client_service.reset_password(sessions, client_id, request)
    return Response(status_code=204)
