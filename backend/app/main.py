# main.py

from types import UnionType
from typing import Union, get_args, get_origin

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel
from sqlalchemy import text

from app.core.config import RTR_ALLOWED_ORIGINS
from app.database import engine
from app.routers.auth import router as auth_router
from app.routers.client import router as client_router
from app.routers.dashboard import router as dashboard_router
from app.routers.inbound import router as inbound_router
from app.routers.inventory import router as inventory_router
from app.routers.notification import router as notification_router

from app.routers.price import admin_router as admin_price_router
from app.routers.price import router as product_router
from app.routers.price_contract import admin_router as admin_contract_router
from app.routers.price_contract import router as user_contract_router
from app.routers.setting import router as setting_router
from app.routers.statistics import router as statistics_router
from app.routers.user_order_detail import router as order_detail_router
from app.routers.user_document import router as user_document_router
from app.routers.user_extra import admin_router as admin_item_request_router
from app.routers.user_extra import router as user_extra_router
from app.routers.admin_order import router as admin_order_router
from app.routers.admin_planning import router as admin_planning_router
# ==============================
# FastAPI 서버 설정
# ==============================

app = FastAPI(
    title="청과물 재고·발주 관리 시스템",
    description="Backend API",
    version="0.1.0"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(RTR_ALLOWED_ORIGINS),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Protection"],
)
app.include_router(auth_router)
app.include_router(client_router)
app.include_router(setting_router)
app.include_router(product_router)
app.include_router(admin_price_router)
app.include_router(user_contract_router)
app.include_router(admin_contract_router)
app.include_router(inbound_router)
app.include_router(inventory_router)
app.include_router(statistics_router)
app.include_router(dashboard_router)
app.include_router(order_detail_router)
app.include_router(user_document_router)
app.include_router(user_extra_router)
app.include_router(admin_item_request_router)
app.include_router(admin_order_router)
app.include_router(admin_planning_router)
app.include_router(notification_router)

def _declared_field_path(annotation, location: tuple) -> str:
    """Keep declared names and list indexes, excluding client-supplied keys."""
    if not location:
        return ""

    part, *rest = location
    origin = get_origin(annotation)
    if origin in (Union, UnionType):
        return max(
            (_declared_field_path(option, location) for option in get_args(annotation)),
            key=len,
            default="",
        )
    if origin is list and isinstance(part, int) and part >= 0:
        suffix = _declared_field_path(get_args(annotation)[0], tuple(rest))
        return f"[{part}]{suffix}"

    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        for name, field in annotation.model_fields.items():
            if part in (name, field.alias, field.validation_alias) and isinstance(part, str):
                return f".{part}" + _declared_field_path(field.annotation, tuple(rest))
    return ""


def _validation_field(request: Request, location: tuple) -> str:
    route = request.scope.get("route")
    if not isinstance(route, APIRoute) or len(location) < 2:
        return "request"

    source, name, *rest = location
    if source not in ("body", "query", "path", "header", "cookie"):
        return "request"

    dependants = [route.dependant]
    params = []
    while dependants:
        dependant = dependants.pop()
        params.extend(getattr(dependant, f"{source}_params"))
        dependants.extend(dependant.dependencies)
    for param in params:
        if name in (param.name, param.alias):
            suffix = _declared_field_path(param.field_info.annotation, tuple(rest))
            return f"{name}{suffix}"

    if source == "body" and len(params) == 1:
        path = _declared_field_path(params[0].field_info.annotation, (name, *rest))
        return path.removeprefix(".") or "request"

    return "request"


@app.exception_handler(RequestValidationError)
async def request_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = {}
    for error in exc.errors():
        field = "request" if error["type"] == "json_invalid" else _validation_field(request, error["loc"])
        fields[field] = (
            "필수 입력값입니다" if error["type"] == "missing" else "입력 형식을 확인해 주세요"
        )

    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "code": "VALIDATION_ERROR",
                "message": "입력값을 확인해 주세요",
                "fields": fields,
            }
        },
    )


# ==============================
# 서버 작동 확인
# ==============================

@app.get("/")
def root():
    return{
        "message":"Backend API Server Running"
    }
    
# ==============================
# 서버 상태 확인
# ==============================    

@app.get("/health")
def health_check():
    return{
        "status":"healthy"
    }
    
# ==============================
# 데이터베이스 연결 확인
# ==============================

@app.get("/health/db")
def database_health_check():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
        
    return{
        "status": "healthy",
        "database": "connected"
    }
    
