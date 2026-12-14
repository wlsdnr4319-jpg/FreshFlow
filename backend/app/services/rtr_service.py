"""Transactional RTR services. Existing authentication routes are wired separately."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import (
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
    JWT_REFRESH_TOKEN_EXPIRE_MINUTES,
    JWT_SESSION_MAX_MINUTES,
)
from app.core.security import create_access_token, decode_access_token, verify_password
from app.models import Account, AuthSession, Client, RefreshToken
from app.schemas.user import Account as AccountResponse
from app.schemas.user import LoginRequest
from app.services.auth_service import _account_response


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str = field(repr=False)
    refresh_token: str = field(repr=False)
    expires_in: int
    refresh_expires_at: datetime
    account: AccountResponse


def _utc_now() -> datetime:
    # MySQL DATETIME(6) stores a timezone-naive UTC value.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail={"code": "UNAUTHORIZED", "message": "인증이 만료되었거나 유효하지 않습니다. 다시 로그인해 주세요."},
        headers={"WWW-Authenticate": "Bearer"},
    )


def _invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail={"code": "INVALID_CREDENTIALS", "message": "아이디 또는 비밀번호가 맞지 않습니다"},
    )


def _active(account: Account, client: Client | None) -> bool:
    return account.role == "admin" or (
        account.role == "user" and client is not None and client.active == 1
    )


def _require_active(account: Account, client: Client | None) -> None:
    if not _active(account, client):
        raise HTTPException(
            status_code=403,
            detail={"code": "ACCOUNT_INACTIVE", "message": "사용 중지된 거래처입니다"},
        )


def _lock_account(db: Session, account_id: str, client_id: str | None):
    client = db.get(Client, client_id, with_for_update=True, populate_existing=True) if client_id is not None else None
    account = db.get(Account, account_id, with_for_update=True, populate_existing=True)
    if account is None or account.client_id != client_id:
        return None
    return account, client


def _issue_tokens(db, account, client, auth_session, generation, now) -> IssuedTokens:
    raw_refresh_token = token_urlsafe(32)
    expires_at = min(
        now + timedelta(minutes=JWT_REFRESH_TOKEN_EXPIRE_MINUTES),
        auth_session.absolute_expires_at,
    )
    db.add(RefreshToken(
        session_id=auth_session.session_id,
        generation=generation,
        token_hash=sha256(raw_refresh_token.encode("ascii")).digest(),
        issued_at=now,
        expires_at=expires_at,
    ))
    claims = {
        "sub": account.account_id,
        "role": account.role,
        "sid": str(UUID(bytes=auth_session.session_id)),
        "token_use": "access",
    }
    if account.role == "user":
        claims["client_id"] = account.client_id
    return IssuedTokens(
        access_token=create_access_token(claims),
        refresh_token=raw_refresh_token,
        expires_in=JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_expires_at=expires_at,
        account=_account_response(account, client),
    )


def create_login_session(sessions: sessionmaker, request: LoginRequest) -> IssuedTokens:
    with sessions.begin() as db:
        candidate = db.execute(
            select(Account.account_id, Account.client_id, Account.password_hash)
            .where(Account.login_id == request.login_id)
        ).one_or_none()
        if candidate is None or not verify_password(request.password, candidate.password_hash):
            raise _invalid_credentials()
        locked = _lock_account(db, candidate.account_id, candidate.client_id)
        if locked is None:
            raise _invalid_credentials()
        account, client = locked
        if account.password_hash != candidate.password_hash or not _active(account, client):
            raise _invalid_credentials()

        now = _utc_now()
        auth_session = AuthSession(
            session_id=uuid4().bytes,
            account_id=account.account_id,
            created_at=now,
            absolute_expires_at=now + timedelta(minutes=JWT_SESSION_MAX_MINUTES),
        )
        db.add(auth_session)
        db.flush()
        issued = _issue_tokens(db, account, client, auth_session, 1, now)
    return issued


def _lock_refresh_context(db: Session, raw_token: str | None):
    if not raw_token or not re.fullmatch(r"[A-Za-z0-9_-]{43}", raw_token):
        return None
    digest = sha256(raw_token.encode("ascii")).digest()
    located = db.execute(
        select(RefreshToken.token_id, AuthSession.session_id, Account.account_id, Account.client_id)
        .join(AuthSession, RefreshToken.session_id == AuthSession.session_id)
        .join(Account, AuthSession.account_id == Account.account_id)
        .where(RefreshToken.token_hash == digest)
    ).one_or_none()
    if located is None:
        return None

    locked = _lock_account(db, located.account_id, located.client_id)
    if locked is None:
        return None
    account, client = locked
    auth_session = db.get(AuthSession, located.session_id, with_for_update=True, populate_existing=True)
    if auth_session is None or auth_session.account_id != account.account_id:
        return None
    token = db.get(RefreshToken, located.token_id, with_for_update=True, populate_existing=True)
    if token is None or token.session_id != auth_session.session_id or token.token_hash != digest:
        return None
    return account, client, auth_session, token


def _is_live(auth_session: AuthSession, now: datetime) -> bool:
    return auth_session.revoked_at is None and now < auth_session.absolute_expires_at


def _revoke(auth_session: AuthSession, now: datetime, reason: str) -> None:
    auth_session.revoked_at = now
    auth_session.revocation_reason = reason


def rotate_refresh_token(sessions: sessionmaker, raw_token: str | None) -> IssuedTokens:
    issued = None
    with sessions.begin() as db:
        context = _lock_refresh_context(db, raw_token)
        if context is None:
            raise _unauthorized()
        account, client, auth_session, token = context
        # The specification currently gives inactive clients priority over session errors.
        _require_active(account, client)
        now = _utc_now()
        if not _is_live(auth_session, now):
            raise _unauthorized()
        if token.used_at is not None:
            _revoke(auth_session, now, "token_reuse")
        elif now >= token.expires_at:
            raise _unauthorized()
        else:
            token.used_at = now
            auth_session.last_refreshed_at = now
            issued = _issue_tokens(db, account, client, auth_session, token.generation + 1, now)

    # In the reuse case the transaction has committed the revocation before the 401.
    if issued is None:
        raise _unauthorized()
    return issued


def authenticate_session_token(
    db: Session, token: str | None, required_role: Literal["admin", "user"] | None = None,
) -> AccountResponse:
    try:
        claims = decode_access_token(token) if token else None
        if not claims or claims.get("token_use") != "access":
            raise _unauthorized()
        sid = claims.get("sid")
        if not isinstance(sid, str) or len(sid) != 36:
            raise _unauthorized()
        session_id = UUID(sid).bytes
    except (TypeError, ValueError, OverflowError):
        raise _unauthorized() from None

    result = db.execute(
        select(Account, Client, AuthSession)
        .join(AuthSession, AuthSession.account_id == Account.account_id)
        .outerjoin(Client, Client.client_id == Account.client_id)
        .where(AuthSession.session_id == session_id, Account.account_id == claims["sub"])
        .execution_options(populate_existing=True)
    ).one_or_none()
    if result is None:
        raise _unauthorized()
    account, client, auth_session = result
    if (claims["sub"] != account.account_id or claims.get("role") != account.role
            or claims.get("client_id") != account.client_id):
        raise _unauthorized()
    _require_active(account, client)
    if not _is_live(auth_session, _utc_now()):
        raise _unauthorized()
    if required_role is not None and account.role != required_role:
        raise HTTPException(403, detail={"code": "FORBIDDEN", "message": "접근 권한이 없습니다"})
    return _account_response(account, client)


def logout_session(sessions: sessionmaker, raw_token: str | None) -> None:
    with sessions.begin() as db:
        context = _lock_refresh_context(db, raw_token)
        if context is not None:
            _, _, auth_session, _ = context
            now = _utc_now()
            if _is_live(auth_session, now):
                _revoke(auth_session, now, "logout")


def revoke_account_sessions(
    db: Session, account_id: str, reason: Literal["client_disabled", "password_reset"],
) -> int:
    """Join the caller's transaction. Lock the client first when changing client state."""
    if reason not in ("client_disabled", "password_reset"):
        raise ValueError("Unsupported bulk revocation reason")
    if db.get(Account, account_id, with_for_update=True) is None:
        return 0
    sessions = db.scalars(
        select(AuthSession)
        .where(AuthSession.account_id == account_id, AuthSession.revoked_at.is_(None))
        .order_by(AuthSession.session_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    now = _utc_now()
    for auth_session in sessions:
        _revoke(auth_session, now, reason)
    return len(sessions)
