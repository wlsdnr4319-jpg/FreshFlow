"""거래처(user) 계약 내역·계약서 PDF·주문서 여러 건 PDF (API 46~49).

계약 줄은 price_contract_line 에 valid_from 으로 쌓인다. 품종마다 기준 시점(오늘, 끝난 계약은 끝난 날,
시작 전 계약은 시작일)까지의 가장 늦은 줄이 그 품종의 지금 값이고, 그 전 줄들이 기간 중 바뀐 기록이다.
거래처에는 계약가·판매 여부만 보여 주고 원가·예측·완충분 같은 내부 값은 주지 않는다.
"""
from datetime import date
from io import BytesIO
from os import environ
from pathlib import Path as FilePath
from xml.sax.saxutils import escape

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Client, PriceContract, PriceContractLine
from app.schemas.order_detail import OrderDetailResponse
from app.schemas.user_document import UserContractDetail, UserContractItem, UserContractPrice, UserContractSummary
from app.services.order_detail_service import get_my_order_detail
from app.services.price_contract_service import _contract_lines, _contract_setting

MAX_ORDERS_PER_PDF = 50


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": message})


def _state(contract: PriceContract, today: date) -> str:
    if contract.start_date > today:
        return "예정"
    return "종료" if contract.end_date < today else "진행 중"


def _as_of(contract: PriceContract, today: date) -> date:
    return min(max(today, contract.start_date), contract.end_date)


def _client(db: Session, client_id: str) -> Client:
    client = db.get(Client, client_id)
    if client is None or client.active != 1:
        raise _error(403, "ACCOUNT_INACTIVE", "사용 중지된 거래처입니다")
    return client


# 46번. 내 계약 목록 (확정한 계약만, 최근 것부터)
def list_my_contracts(db: Session, client_id: str) -> list[UserContractSummary]:
    _client(db, client_id)
    today = _contract_setting(db).base_date
    item_count = (
        select(func.count(func.distinct(func.concat(PriceContractLine.item_code, "-", PriceContractLine.kind_code))))
        .where(PriceContractLine.contract_id == PriceContract.contract_id)
        .scalar_subquery()
    )
    rows = db.execute(
        select(PriceContract, item_count)
        .where(PriceContract.client_id == client_id, PriceContract.status == "확정")
        .order_by(PriceContract.start_date.desc())
    ).all()
    return [
        UserContractSummary(
            contract_id=c.contract_id, start_date=c.start_date, end_date=c.end_date,
            state=_state(c, today), item_count=count,
        )
        for c, count in rows
    ]


# 47번. 내 계약 상세: 품종별 기준 시점 계약가 + 기간 중 바뀐 기록
def get_my_contract(db: Session, client_id: str, contract_id: str) -> UserContractDetail:
    client = _client(db, client_id)
    today = _contract_setting(db).base_date
    contract = db.get(PriceContract, contract_id)
    # 남의 계약·초안은 없는 것처럼 (번호로 존재 여부를 알 수 없게)
    if contract is None or contract.client_id != client_id or contract.status != "확정":
        raise _error(404, "NOT_FOUND", "계약을 찾을 수 없습니다")

    as_of = _as_of(contract, today)
    by_product: dict[tuple[str, str], list] = {}
    for line, product in _contract_lines(db, contract_id, through=as_of):  # valid_from 오름차순
        by_product.setdefault((line.item_code, line.kind_code), []).append((line, product))

    items = []
    for history in by_product.values():
        last, product = history[-1]
        items.append(UserContractItem(
            item_code=last.item_code, kind_code=last.kind_code, item_name=product.item_name,
            kind_name=product.kind_name, category=product.category,
            unit_price=last.unit_price, is_active=last.is_active,
            history=[UserContractPrice(valid_from=line.valid_from, unit_price=line.unit_price, is_active=line.is_active)
                     for line, _ in history],
        ))
    items.sort(key=lambda it: (it.category, it.item_name, it.kind_name))
    return UserContractDetail(
        contract_id=contract.contract_id, client_name=client.name, start_date=contract.start_date,
        end_date=contract.end_date, state=_state(contract, today), as_of=as_of, items=items,
    )


# ---------- PDF ----------
# 주문서 1건 PDF(7번, order_detail_service)와 같은 글꼴·표 모양. 그 함수는 1건만 만들어서 여기 따로 둔다
def _pdf_kit():
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, TableStyle
    except ImportError:
        raise _error(503, "PDF_UNAVAILABLE", "PDF 생성 환경을 확인해 주세요") from None

    default_font = FilePath(environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "malgun.ttf"
    font_path = FilePath(environ.get("ORDER_PDF_FONT") or default_font)
    if not font_path.is_file():
        raise _error(503, "PDF_FONT_UNAVAILABLE", "한글 PDF 글꼴을 찾을 수 없습니다")
    font = "OrderPdfKorean"  # 7번과 같은 이름 → 한 번만 등록
    if font not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(font, str(font_path)))

    body = ParagraphStyle("DocBody", fontName=font, fontSize=10, leading=15, wordWrap="CJK")
    small = ParagraphStyle("DocSmall", parent=body, fontSize=8.5, leading=12)
    title = ParagraphStyle("DocTitle", parent=body, fontSize=19, leading=27)

    def table(rows, widths, right=(1, -1)):  # right = 오른쪽 정렬할 열 범위 (숫자 열)
        t = LongTable(rows, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), font),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E7EEF5")),
            ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#CDD5DF")),
            ("ALIGN", (right[0], 0), (right[1], -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        return t

    def build(story) -> bytes:
        buffer = BytesIO()
        SimpleDocTemplate(buffer, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36).build(story)
        return buffer.getvalue()

    return dict(P=Paragraph, Spacer=Spacer, PageBreak=PageBreak, body=body, small=small, title=title, table=table, build=build)


def _order_story(k, order: OrderDetailResponse, client_name: str) -> list:
    rows = [["품종", "수량 (kg)", "계약가 (원/kg)", "금액 (원)"]]
    rows += [[k["P"](escape(f"{l.item_name} / {l.kind_name}"), k["body"]), f"{l.qty:,}", f"{l.unit_price:,}", f"{l.amount:,}"]
             for l in order.lines]
    return [
        k["P"]("주문서", k["title"]),
        k["P"](f"주문 번호 {escape(order.order_id)}<br/>거래처 {escape(client_name)}<br/>"
               f"주문일 {order.order_date:%Y-%m-%d}<br/>상태 {escape(order.status)}", k["body"]),
        k["Spacer"](1, 12),
        k["table"](rows, [195, 70, 105, 135]),
        k["Spacer"](1, 12),
        k["P"](f"총금액 {order.total_amount:,}원", k["body"]),
    ]


# 48번. 주문서 여러 건을 한 PDF 로 (주문마다 새 쪽, 고른 순서대로)
def my_orders_pdf(db: Session, client_id: str, order_ids: list[str]) -> bytes:
    client = _client(db, client_id)
    ids = list(dict.fromkeys(i.strip() for i in order_ids if i.strip()))  # 빈 값·중복 제거, 순서 유지
    if not ids:
        raise _error(422, "VALIDATION_ERROR", "주문 번호를 하나 이상 주세요")
    if len(ids) > MAX_ORDERS_PER_PDF:
        raise _error(422, "VALIDATION_ERROR", f"한 번에 {MAX_ORDERS_PER_PDF}건까지 받을 수 있습니다")
    orders = [get_my_order_detail(db=db, order_id=i, client_id=client_id) for i in ids]  # 남의 주문이면 404
    cancelled = [o.order_id for o in orders if o.status == "취소"]
    if cancelled:
        raise _error(409, "ORDER_STATE", f"취소된 주문은 PDF로 받을 수 없습니다: {', '.join(cancelled)}")

    k = _pdf_kit()
    story = []
    for n, order in enumerate(orders):
        if n:
            story.append(k["PageBreak"]())
        story += _order_story(k, order, client.name)
    return k["build"](story)


# 49번. 계약서 PDF: 품종별 계약가 (기준 시점 값, 판매 중단 표시, 기간 중 바뀐 기록)
def my_contract_pdf(db: Session, client_id: str, contract_id: str) -> bytes:
    c = get_my_contract(db, client_id, contract_id)
    k = _pdf_kit()
    rows = [["분류", "품종", "계약가 (원/kg)", "비고"]]
    for it in c.items:
        changes = [f"{h.valid_from:%m-%d} {'판매 중단' if not h.is_active else f'{h.unit_price:,}원'}" for h in it.history[1:]]
        note = ("판매 중단 · " if not it.is_active else "") + (("변경: " + ", ".join(changes)) if changes else "")
        rows.append([it.category, k["P"](escape(f"{it.item_name} / {it.kind_name}"), k["body"]),
                     "-" if not it.is_active else f"{it.unit_price:,}", k["P"](escape(note), k["small"])])
    active = sum(1 for it in c.items if it.is_active)
    story = [
        k["P"]("가격 계약서", k["title"]),
        k["P"](f"계약 번호 {escape(c.contract_id)}<br/>거래처 {escape(c.client_name)}<br/>"
               f"계약 기간 {c.start_date:%Y-%m-%d} ~ {c.end_date:%Y-%m-%d} ({c.state})<br/>"
               f"계약가 기준일 {c.as_of:%Y-%m-%d} · 판매 품종 {active}개", k["body"]),
        k["Spacer"](1, 12),
    ]
    if c.items:
        story.append(k["table"](rows, [55, 190, 95, 165], right=(2, 2)))
    else:
        story.append(k["P"]("이 계약에는 기록된 품종별 계약가가 없습니다.", k["body"]))
    story += [k["Spacer"](1, 12), k["P"]("계약가는 kg당 공급가이며, 계약 기간 중 바뀐 가격은 바뀐 날부터 적용됩니다.", k["small"])]
    return k["build"](story)
