from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import RTR_ALLOWED_ORIGINS, RTR_ENV, RTR_LOOPBACK_HOSTS
from app.database import SessionLocal, get_db
from app.schemas.user import AccessTokenResponse, AccountMe, LoginRequest, LoginResponse
from app.services import auth_service, rtr_service


router = APIRouter(prefix="/api/auth", tags=["auth"])
bearer_scheme = HTTPBearer(auto_error=False)
REFRESH_COOKIE = "refresh_token"
REFRESH_COOKIE_PATH = "/api/auth"


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    detail: ErrorDetail


class ValidationErrorDetail(ErrorDetail):
    fields: dict[str, str]


class ValidationErrorResponse(BaseModel):
    detail: ValidationErrorDetail


def get_rtr_session_factory() -> sessionmaker:
    return SessionLocal


def require_csrf(
    request: Request,
    csrf: Annotated[str | None, Header(alias="X-CSRF-Protection")] = None,
) -> None:
    origins = request.headers.getlist("origin")
    if (
        len(origins) != 1 or origins[0] not in RTR_ALLOWED_ORIGINS
        or csrf != "1" or len(request.headers.getlist("x-csrf-protection")) != 1
    ):
        raise HTTPException(
            403, detail={"code": "CSRF_FAILED", "message": "요청 출처 또는 CSRF 헤더가 올바르지 않습니다"},
        )


def _secure_cookie(request: Request) -> bool:
    return not (
        RTR_ENV == "local"
        and request.url.scheme == "http"
        and request.url.hostname in RTR_LOOPBACK_HOSTS
        and request.client is not None
        and request.client.host in RTR_LOOPBACK_HOSTS
    )


def _set_refresh_cookie(request: Request, response: Response, issued: rtr_service.IssuedTokens) -> None:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    max_age = min(7200, max(0, int((issued.refresh_expires_at - now).total_seconds())))
    response.set_cookie(
        REFRESH_COOKIE, issued.refresh_token, max_age=max_age, path=REFRESH_COOKIE_PATH,
        httponly=True, secure=_secure_cookie(request), samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"


@router.post(
    "/login",
    dependencies=[Depends(require_csrf)],
    responses={
        401: {"model": ErrorResponse, "description": "Invalid credentials"},
        403: {"model": ErrorResponse, "description": "CSRF validation failed"},
        422: {"model": ValidationErrorResponse, "description": "Invalid request"},
    },
)
def login(
    request: Request,
    response: Response,
    body: LoginRequest,
    sessions: Annotated[sessionmaker, Depends(get_rtr_session_factory)],
) -> LoginResponse:
    issued = rtr_service.create_login_session(sessions, body)
    _set_refresh_cookie(request, response, issued)
    return LoginResponse(access_token=issued.access_token, expires_in=issued.expires_in, account=issued.account)


@router.post(
    "/refresh",
    dependencies=[Depends(require_csrf)],
    responses={
        401: {"model": ErrorResponse, "description": "Invalid refresh token or session"},
        403: {"model": ErrorResponse, "description": "Inactive client or CSRF validation failed"},
    },
)
def refresh(
    request: Request,
    response: Response,
    sessions: Annotated[sessionmaker, Depends(get_rtr_session_factory)],
    raw_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
) -> AccessTokenResponse:
    issued = rtr_service.rotate_refresh_token(sessions, raw_token)
    _set_refresh_cookie(request, response, issued)
    return AccessTokenResponse(access_token=issued.access_token, expires_in=issued.expires_in)


@router.post(
    "/logout",
    status_code=204,
    dependencies=[Depends(require_csrf)],
    responses={403: {"model": ErrorResponse, "description": "CSRF validation failed"}},
)
def logout(
    request: Request,
    sessions: Annotated[sessionmaker, Depends(get_rtr_session_factory)],
    raw_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
) -> Response:
    rtr_service.logout_session(sessions, raw_token)
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(
        REFRESH_COOKIE, path=REFRESH_COOKIE_PATH,
        httponly=True, secure=_secure_cookie(request), samesite="strict",
    )
    return response


@router.get(
    "/me",
    responses={
        401: {"model": ErrorResponse, "description": "Missing or invalid bearer token"},
        403: {"model": ErrorResponse, "description": "Inactive client"},
        503: {"model": ErrorResponse, "description": "Base date has not been configured"},
    },
)
def me(
    db: Annotated[Session, Depends(get_db)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer_scheme)],
) -> AccountMe:
    token = credentials.credentials if credentials is not None else None
    return auth_service.get_account_me(db, token)
