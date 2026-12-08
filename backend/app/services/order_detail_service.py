from fastapi import HTTPException
from pydantic import ValidationError
from datetime import date, timedelta
from sqlalchemy import and_, select, func
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from io import BytesIO
from os import environ
from pathlib import Path as FilePath
from xml.sax.saxutils import escape
from app.models import (
    Client,
    CustomerOrder,
    OrderLine,
    Product,
    PriceContractLine,
    Setting,
)
from app.schemas.order_detail import (
    OrderDetailResponse,
    OrderLineResponse,
    OrderCancelResponse,
    OrderCreateRequest,
    OrderCreateResponse,
    OrderListItem,
    OrderStatus,
)
from app.services.inbound_service import get_base_date
from app.services.notification_service import create_notification
from app.services.price_contract_service import get_user_contract

def get_my_order_detail(
    db: Session,
    order_id: str,
    client_id: str,
) -> OrderDetailResponse:
    try:
        # 1. 거래처 활성 상태 확인
        active = db.scalar(
            select(Client.active)
            .where(Client.client_id == client_id)
        )

        if active != 1:
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "ACCOUNT_INACTIVE",
                    "message": "사용 중지된 거래처입니다",
                },
            )

        # 2. 업무 기준 날짜 조회
        base_date = db.scalar(
            select(Setting.base_date)
            .where(Setting.id == 1)
        )

        if base_date is None:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "SETTING_UNAVAILABLE",
                    "message": "기준 날짜가 설정되지 않았습니다",
                },
            )

        # 3. 로그인한 거래처의 기준일 이하 주문만 조회
        order = db.execute(
            select(
                CustomerOrder.order_id,
                CustomerOrder.contract_id,
                CustomerOrder.order_date,
                CustomerOrder.status,
                CustomerOrder.shipped_date,
            )
            .where(
                CustomerOrder.order_id == order_id,
                CustomerOrder.client_id == client_id,
                CustomerOrder.order_date <= base_date,
            )
        ).mappings().one_or_none()

        # 없는 주문, 다른 거래처 주문, 기준일 이후 주문은 동일하게 처리
        if order is None:
            raise HTTPException(
                status_code=404,
                detail={
                    "code": "NOT_FOUND",
                    "message": "주문을 찾을 수 없습니다.",
                },
            )

        # 4. 주문 줄과 품목·품종 이름 조회
        rows = db.execute(
            select(
                OrderLine.line_no,
                OrderLine.item_code,
                OrderLine.kind_code,
                Product.item_name,
                Product.kind_name,
                OrderLine.qty,
                OrderLine.unit_price,
                OrderLine.amount,
            )
            .select_from(OrderLine)
            .outerjoin(
                Product,
                and_(
                    Product.item_code == OrderLine.item_code,
                    Product.kind_code == OrderLine.kind_code,
                ),
            )
            .where(OrderLine.order_id == order["order_id"])
            .order_by(OrderLine.line_no)
        ).mappings().all()

        # 5. 조회 결과를 응답 스키마로 검증
        lines = [
            OrderLineResponse.model_validate(row)
            for row in rows
        ]

        # 현재 계약가로 재계산하지 않고 주문 당시 저장된 금액을 합산
        total_amount = sum(line.amount for line in lines)

        return OrderDetailResponse(
            **order,
            total_amount=total_amount,
            lines=lines,
        )

    except ValidationError:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "ORDER_DATA_INVALID",
                "message": (
                    "주문 데이터가 올바르지 않습니다. "
                    "관리자에게 문의해 주세요."
                ),
            },
        ) from None

    except SQLAlchemyError:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "ORDER_DETAIL_UNAVAILABLE",
                "message": (
                    "주문 상세를 조회할 수 없습니다. "
                    "잠시 후 다시 시도해 주세요."
                ),
            },
        ) from None
        # 여러 함수에서 동일한 형식으로 오류를 반환하기 위해 사용
def _order_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )

# 날짜변환 및 검증함수
def _parse_order_date(value: str | None, field: str) -> date | None:
    if not value:
        return None

    try:
        #문자열을 날짜 객체로 변환
        return date.fromisoformat(value)
    # 존재하지 않는 날짜나 잘못된 날짜 형식이면 오류 발생
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "VALIDATION_ERROR",
                "message": "입력값을 확인해 주세요",
                "fields": {field: "올바른 날짜를 입력해 주세요"},
            },
        ) from None


# 5번. 내 주문 목록 조회
def list_my_orders(
    db: Session,
    client_id: str,
    *,
    from_value: str | None,
    to_value: str | None,
    status: OrderStatus | None,
) -> list[OrderListItem]:
    # 1. 날짜 문자열 변환 및 검증
    start = _parse_order_date(from_value, "from")
    end = _parse_order_date(to_value, "to")
    
    # 시작일과 종료일이 모두 입력되어 있고
    # 시작일이 종료일보다 늦다면 잘못된 조회 기간으로 판단
    if start is not None and end is not None and start > end:
        raise _order_error(400, "BAD_DATE", "시작일은 종료일보다 늦을 수 없습니다")
# 2. 프로젝트 기준 날짜 확인
# 기준 날짜를 포함한 최근 30일의 주문을 조회
    today = get_base_date(db)
    if from_value is None and to_value is None:
        start = today - timedelta(days=29)

 # 3. 조회할 테이블 지정
    order = CustomerOrder
    stmt = (
        select(
            order.order_id,
            order.order_date,
            order.status,
            order.shipped_date,
            func.coalesce(func.sum(OrderLine.amount), 0).label("total_amount"),
            func.count(OrderLine.line_no).label("line_count"),
        )
        .outerjoin(OrderLine, OrderLine.order_id == order.order_id)
        .where(
            order.client_id == client_id,
            order.order_date <= today,
        )
        .group_by(order.order_id, order.order_date, order.status, order.shipped_date)
        .order_by(order.order_date.desc(), order.order_id.desc())
    )
#  사용자가 입력한 조건만 추가

 # 시작일이 있다면 시작일 이후의 주문만 조회
    if start is not None:
        stmt = stmt.where(order.order_date >= start)
# 종료일이 있다면 종료일까지의 주문만 조회
    if end is not None:
        stmt = stmt.where(order.order_date <= end)
# 주문 상태가 있다면 해당 상태의 주문만 조회
    if status is not None:
        stmt = stmt.where(order.status == status)

    return [OrderListItem.model_validate(row) for row in db.execute(stmt).mappings()]

# 주문 번호 자동 생성 함수
def _next_order_id(db: Session, today: date) -> str:
    prefix = f"ORD-{today:%Y%m%d}-"
    last_id = db.scalar(
        select(func.max(CustomerOrder.order_id))
        .where(CustomerOrder.order_id.like(f"{prefix}____"))
    )

    seq = int(last_id[-4:]) + 1 if last_id is not None else 1
    if seq > 9999:
        raise _order_error(409, "ORDER_STATE", "기준 날짜의 주문 번호를 더 발급할 수 없습니다")

    return f"{prefix}{seq:04d}"

# 주문 불가능한 품종의 오류 확인 함수
def _unavailable_item_error(
    db: Session,
    contract_id: str,
    today: date,
    item_code: str,
    kind_code: str,
) -> HTTPException:
    product = db.get(Product, (item_code, kind_code))
 #  오류 메시지에 사용할 상품명 생성
    name = (
        f"{product.item_name} {product.kind_name}"
        if product is not None
        else f"{item_code}/{kind_code}"
    )

    # 3번 계약 조회는 판매 중인 품종만 반환합니다.
    # 빠진 품종이 계약에 없었는지, 판매 중단됐는지 구분합니다.
    latest_active = db.scalar(
        select(PriceContractLine.is_active)
        .where(
            PriceContractLine.contract_id == contract_id,
            PriceContractLine.item_code == item_code,
            PriceContractLine.kind_code == kind_code,
            PriceContractLine.valid_from <= today,
        )
        .order_by(PriceContractLine.valid_from.desc())
        .limit(1)
    )
 # 4. 판매 중단 여부 판단
    if latest_active == 0:
        return _order_error(400, "SALES_STOPPED", f"{name} 품종은 판매가 중단됐습니다")

    return _order_error(400, "NOT_IN_CONTRACT", f"{name} 품종은 계약에 없습니다")


# 4번. 주문하기
def create_my_order(
    sessions: sessionmaker,
    client_id: str,
    request: OrderCreateRequest,
) -> OrderCreateResponse:
    try:
        with sessions.begin() as db:
            # 새 주문 요청끼리 같은 번호를 계산하지 않도록 설정 행을 잠급니다.
            setting = db.get(Setting, 1, with_for_update=True)
            if setting is None:
                raise _order_error(
                    503, "SETTING_UNAVAILABLE", "기준 날짜가 설정되지 않았습니다",
                )
            today = setting.base_date

            # 화면에 표시되는 3번 계약 조회와 같은 품종·가격을 씁니다.
            contract = get_user_contract(db, client_id)
            contract_id = contract.contract_id
            if contract_id is None:
                raise _order_error(
                    400, "NO_CONTRACT", "확정된 계약이 없어 주문할 수 없습니다",
                )

            items = {(item.item_code, item.kind_code): item for item in contract.items}
            seen = set()
            lines = []

            for line_no, line in enumerate(request.lines, start=1):
                key = (line.item_code, line.kind_code)
                item = items.get(key)

                if item is None:
                    raise _unavailable_item_error(db, contract_id, today, *key)

                if key in seen:
                    raise _order_error(
                        400,
                        "DUPLICATE_ITEM",
                        f"{item.item_name} {item.kind_name} 품종이 중복됐습니다",
                    )

                seen.add(key)
                lines.append(OrderLineResponse(
                    line_no=line_no,
                    item_code=item.item_code,
                    kind_code=item.kind_code,
                    item_name=item.item_name,
                    kind_name=item.kind_name,
                    qty=line.qty,
                    unit_price=item.unit_price,
                    amount=line.qty * item.unit_price,
                ))

            order_id = _next_order_id(db, today)
            db.add(CustomerOrder(
                order_id=order_id,
                client_id=client_id,
                contract_id=contract_id,
                order_date=today,
                status="접수",
            ))

            # 주문 줄의 FK가 가리킬 주문 행을 같은 트랜잭션에서 먼저 저장합니다.
            try:
                db.flush()
            except IntegrityError as exc:
                if getattr(exc.orig, "args", ())[:1] == (1062,):
                    raise _order_error(
                        409, "ORDER_STATE", "주문 번호가 겹쳤습니다. 다시 시도해 주세요",
                    ) from None
                raise

            db.add_all([
                OrderLine(
                    order_id=order_id,
                    line_no=line.line_no,
                    item_code=line.item_code,
                    kind_code=line.kind_code,
                    qty=line.qty,
                    unit_price=line.unit_price,
                    amount=line.amount,
                )
                for line in lines
            ])

            client_name = (
                db.scalar(select(Client.name).where(Client.client_id == client_id))
                or client_id
            )
            first_item = lines[0].item_name
            extra = f" 외 {len(lines) - 1}건" if len(lines) > 1 else ""
            create_notification(
                db,
                target_role="admin",
                target_client_id=None,
                event_type="ORDER_CREATED",
                order_id=order_id,
                message=f"{client_name} 새 주문 접수 ({order_id} · {first_item}{extra})",
            )

            result = OrderCreateResponse(
                order_id=order_id,
                contract_id=contract_id,
                order_date=today,
                status="접수",
                total_amount=sum(line.amount for line in lines),
                lines=lines,
            )

        return result
    except SQLAlchemyError:
        raise _order_error(500, "ORDER_WRITE_FAILED", "주문을 저장하지 못했습니다") from None


# 8번. 사용자 주문 취소
def cancel_my_order(
    sessions: sessionmaker,
    client_id: str,
    order_id: str,
) -> OrderCancelResponse:
    try:
        with sessions.begin() as db:
            today = get_base_date(db)
            order = db.scalar(
                select(CustomerOrder)
                .where(
                    CustomerOrder.order_id == order_id,
                    CustomerOrder.client_id == client_id,
                    CustomerOrder.order_date <= today,
                )
                .with_for_update()
            )

            if order is None:
                raise _order_error(404, "NOT_FOUND", "주문을 찾을 수 없습니다")

            if order.status == "출고":
                raise _order_error(409, "ORDER_STATE", "출고된 주문은 취소할 수 없습니다")

            if order.status == "접수":
                order.status = "취소"

            result = OrderCancelResponse(order_id=order.order_id, status="취소")

        return result
    except SQLAlchemyError:
        raise _order_error(
            500, "ORDER_WRITE_FAILED", "주문 취소를 저장하지 못했습니다",
        ) from None
def get_my_order_pdf(db: Session, order_id: str, client_id: str) -> tuple[str, bytes]:
    order = get_my_order_detail(db=db, order_id=order_id, client_id=client_id)

    if order.status == "취소":
        raise _order_error(409, "ORDER_STATE", "취소된 주문은 PDF로 받을 수 없습니다")

    client_name = db.scalar(select(Client.name).where(Client.client_id == client_id))
    if client_name is None:
        raise _order_error(404, "NOT_FOUND", "거래처를 찾을 수 없습니다")

    return order.order_id, _render_order_pdf(order, client_name)


def _render_order_pdf(order: OrderDetailResponse, client_name: str) -> bytes:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle
    except ImportError:
        raise _order_error(503, "PDF_UNAVAILABLE", "PDF 생성 환경을 확인해 주세요") from None

    default_font = FilePath(environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "malgun.ttf"
    font_path = FilePath(environ.get("ORDER_PDF_FONT") or default_font)
    if not font_path.is_file():
        raise _order_error(503, "PDF_FONT_UNAVAILABLE", "한글 PDF 글꼴을 찾을 수 없습니다")

    font_name = "OrderPdfKorean"
    if font_name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(font_name, str(font_path)))

    body = ParagraphStyle(
        "OrderPdfBody", fontName=font_name, fontSize=10, leading=15, wordWrap="CJK"
    )
    title = ParagraphStyle("OrderPdfTitle", parent=body, fontSize=19, leading=27)

    rows = [["품종", "수량 (kg)", "계약가 (원/kg)", "금액 (원)"]]
    for line in order.lines:
        name = escape(f"{line.item_name} / {line.kind_name}")
        rows.append([
            Paragraph(name, body),
            f"{line.qty:,}", f"{line.unit_price:,}", f"{line.amount:,}",
        ])

    table = LongTable(rows, colWidths=[195, 70, 105, 135], repeatRows=1)
    table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font_name),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E7EEF5")),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#CDD5DF")),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=36, rightMargin=36,
        topMargin=36, bottomMargin=36,
    )
    doc.build([
        Paragraph("주문서", title),
        Paragraph(
            f"주문 번호 {escape(order.order_id)}<br/>"
            f"거래처 {escape(client_name)}<br/>"
            f"주문일 {order.order_date:%Y-%m-%d}<br/>"
            f"상태 {escape(order.status)}", body,
        ),
        Spacer(1, 12),
        table,
        Spacer(1, 12),
        Paragraph(f"총금액 {order.total_amount:,}원", body),
    ])
    return buffer.getvalue()