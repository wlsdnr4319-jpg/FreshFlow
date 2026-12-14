from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.user_order_detail import require_user_client_id
from app.schemas.user_document import UserContractDetail, UserContractSummary
from app.services import user_document_service as service

# 46~49번: 거래처 계약 내역·계약서 PDF·주문서 여러 건 PDF
router = APIRouter(prefix="/api/user", tags=["user-documents"])
ClientId = Annotated[str, Depends(require_user_client_id)]
ContractId = Annotated[str, Path(min_length=1, max_length=30)]
PDF_RESPONSES = {200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}}


def _pdf(content: bytes, filename: str) -> Response:
    name = quote(filename, safe="")
    return Response(
        content=content, media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=\"{name}\"; filename*=UTF-8''{name}",
                 "Cache-Control": "private, no-store"},
    )


@router.get("/contracts")
def list_my_contracts(db: Annotated[Session, Depends(get_db)], client_id: ClientId) -> list[UserContractSummary]:
    return service.list_my_contracts(db, client_id)


@router.get("/contracts/{contract_id}")
def get_my_contract(contract_id: ContractId, db: Annotated[Session, Depends(get_db)], client_id: ClientId) -> UserContractDetail:
    return service.get_my_contract(db, client_id, contract_id)


@router.get("/contracts/{contract_id}/pdf", response_class=Response, responses=PDF_RESPONSES)
def my_contract_pdf(contract_id: ContractId, db: Annotated[Session, Depends(get_db)], client_id: ClientId) -> Response:
    return _pdf(service.my_contract_pdf(db, client_id, contract_id), f"계약서_{contract_id}.pdf")


# /api/user/orders/{order_id} 와 겹치지 않게 orders 밖에 둔다
@router.get("/order-pdfs", response_class=Response, responses=PDF_RESPONSES)
def my_orders_pdf(
    db: Annotated[Session, Depends(get_db)], client_id: ClientId,
    ids: Annotated[str, Query(min_length=1, max_length=1100, description="주문 번호를 쉼표로 (최대 50건)")],
) -> Response:
    order_ids = ids.split(",")
    content = service.my_orders_pdf(db, client_id, order_ids)
    return _pdf(content, f"주문서_{len(set(i.strip() for i in order_ids if i.strip()))}건.pdf")
