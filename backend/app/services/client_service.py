import re

from fastapi import HTTPException
from sqlalchemy import and_, case, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from app.models import Account, Client, CustomerOrder, Setting
from app.schemas.client import ClientCreate, ClientCreated, ClientListItem, ClientPasswordReset, ClientRecord, ClientUpdate
from app.services.price_contract_service import RecommendationError, add_draft_contract_lines, add_initial_contract
from app.services.rtr_service import revoke_account_sessions


def _get_setting(db: Session, *, lock: bool = False) -> Setting:
    setting = db.get(Setting, 1, with_for_update=lock)
    if setting is None:
        raise HTTPException(503, detail={"code": "SETTING_UNAVAILABLE", "message": "운영 설정이 없습니다"})
    return setting


def _client_record(client: Client, login_id: str | None) -> ClientRecord:
    return ClientRecord(
        client_id=client.client_id, name=client.name, login_id=login_id,
        margin_adj=client.margin_adj, active=client.active, created_date=client.created_date,
    )


def _mysql_error_number(error: SQLAlchemyError):
    args = getattr(error.orig, "args", ()) if hasattr(error, "orig") else ()
    return args[0] if args else None


def list_clients(db: Session, active: int | None = None) -> list[ClientListItem]:
    setting = _get_setting(db)
    order_history = (
        select(
            CustomerOrder.client_id,
            func.min(CustomerOrder.order_date).label("first_order_date"),
            func.count(case((CustomerOrder.status != "취소", CustomerOrder.order_id))).label("order_count"),
        )
        .where(CustomerOrder.order_date <= setting.base_date)
        .group_by(CustomerOrder.client_id)
        .subquery()
    )
    stmt = (
        select(Client, Account.login_id, order_history.c.first_order_date,
               func.coalesce(order_history.c.order_count, 0))
        .outerjoin(Account, and_(Account.client_id == Client.client_id, Account.role == "user"))
        .outerjoin(order_history, order_history.c.client_id == Client.client_id)
        .order_by(Client.client_id)
    )
    if active is not None:
        stmt = stmt.where(Client.active == active)
    try:
        rows = db.execute(stmt).all()
    except SQLAlchemyError as exc:
        if _mysql_error_number(exc) == 1146:
            raise HTTPException(
                503, detail={"code": "ORDER_HISTORY_UNAVAILABLE", "message": "거래처 주문 이력을 조회할 수 없습니다"},
            ) from None
        raise
    return [
        ClientListItem(
            **_client_record(client, login_id).model_dump(),
            applied_margin=setting.base_margin + client.margin_adj,
            manager=client.manager, phone=client.phone, address=client.address,
            order_count=order_count, first_order_date=first_order,
            record_days=(setting.base_date - first_order).days if first_order is not None else 0,
        )
        for client, login_id, first_order, order_count in rows
    ]


def _next_id(db: Session, column, prefix: str, maximum: int) -> str:
    pattern = re.compile(rf"{prefix}-([0-9]+)", re.IGNORECASE)
    highest = 0
    # Only production-format IDs advance the sequence. FOR UPDATE reads the current rows.
    for current in db.scalars(select(column).where(column.like(f"{prefix}-%")).with_for_update()):
        match = pattern.fullmatch(current)
        if match:
            highest = max(highest, int(match[1]))
    if highest >= maximum:
        raise HTTPException(409, detail={"code": "ID_UNAVAILABLE", "message": "새 식별자를 발급할 수 없습니다"})
    return f"{prefix}-{highest + 1:03d}"


def _login_exists(db: Session, login_id: str) -> bool:
    return db.scalar(select(Account.account_id).where(Account.login_id == login_id)) is not None


def _duplicate_login() -> HTTPException:
    return HTTPException(409, detail={"code": "LOGIN_ID_EXISTS", "message": "이미 사용 중인 로그인 아이디입니다"})


def _write_failed() -> HTTPException:
    return HTTPException(500, detail={"code": "CLIENT_WRITE_FAILED", "message": "거래처 변경을 저장하지 못했습니다"})


def create_client(sessions: sessionmaker, request: ClientCreate) -> ClientCreated:
    password_hash = hash_password(request.password.get_secret_value())
    try:
        with sessions.begin() as db:
            # The singleton setting row serializes allocations even when no CL-/US- rows exist.
            setting = _get_setting(db, lock=True)
            if _login_exists(db, request.login_id):
                raise _duplicate_login()
            client = Client(
                client_id=_next_id(db, Client.client_id, "CL", 999_999),
                name=request.name, manager=request.manager, phone=request.phone,
                address=request.address, margin_adj=request.margin_adj, active=1,
                created_date=setting.base_date,
            )
            account_id = _next_id(db, Account.account_id, "US", 9_999_999)
            db.add(client)
            db.flush()
            db.add(Account(
                account_id=account_id, client_id=client.client_id, login_id=request.login_id,
                name=request.manager, role="user", password_hash=password_hash,
            ))
            contract = add_initial_contract(db, client, setting.contract_start)
            db.flush()
            add_draft_contract_lines(db, contract, setting, client)
            db.flush()
            result = ClientCreated(
                **_client_record(client, request.login_id).model_dump(), contract_id=contract.contract_id,
            )
        return result
    except RecommendationError as exc:
        if exc.code in {"INVENTORY_TABLE_UNAVAILABLE", "FORECAST_TABLE_UNAVAILABLE", "FORECAST_NOT_FOUND"}:
            raise HTTPException(
                503, detail={"code": "CONTRACT_RECOMMENDATION_UNAVAILABLE", "message": "최초 계약 추천가를 생성할 수 없습니다"},
            ) from None
        raise _write_failed() from None
    except IntegrityError as exc:
        if _mysql_error_number(exc) == 1062:
            with sessions() as db:
                if _login_exists(db, request.login_id):
                    raise _duplicate_login() from None
        raise _write_failed() from None
    except SQLAlchemyError:
        raise _write_failed() from None


def _lock_client_account(db: Session, client_id: str) -> tuple[Client, Account | None]:
    client = db.get(Client, client_id, with_for_update=True)
    if client is None:
        raise HTTPException(404, detail={"code": "NOT_FOUND", "message": "거래처를 찾을 수 없습니다"})
    account = db.scalar(
        select(Account).where(Account.client_id == client.client_id, Account.role == "user").with_for_update()
    )
    return client, account


def update_client(sessions: sessionmaker, client_id: str, request: ClientUpdate) -> ClientRecord:
    changes = request.model_dump(exclude_unset=True)
    try:
        with sessions.begin() as db:
            client, account = _lock_client_account(db, client_id)
            for key, value in changes.items():
                setattr(client, key, value)
            if account is not None:
                if "manager" in changes:
                    account.name = client.manager
                if changes.get("active") == 0:
                    revoke_account_sessions(db, account.account_id, "client_disabled")
            result = _client_record(client, account.login_id if account is not None else None)
        return result
    except SQLAlchemyError:
        raise _write_failed() from None


def reset_password(sessions: sessionmaker, client_id: str, request: ClientPasswordReset) -> None:
    password_hash = hash_password(request.new_password.get_secret_value())
    try:
        with sessions.begin() as db:
            _, account = _lock_client_account(db, client_id)
            if account is None:
                raise HTTPException(404, detail={"code": "NOT_FOUND", "message": "거래처 계정을 찾을 수 없습니다"})
            account.password_hash = password_hash
            revoke_account_sessions(db, account.account_id, "password_reset")
    except SQLAlchemyError:
        raise _write_failed() from None
