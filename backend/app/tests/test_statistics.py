import asyncio
import json
import unittest
from datetime import date, datetime
from unittest.mock import patch
from urllib.parse import urlencode

from sqlalchemy import create_engine, select
from sqlalchemy.dialects.mysql import TINYINT
from sqlalchemy.ext.compiler import compiles, deregister
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core import security
from app.database import Base
from app.main import app
from app.models import (
    Account,
    Client,
    CustomerOrder,
    DailySales,
    InventoryLot,
    OrderLine,
    PriceContract,
    Product,
    Setting,
)
from app.tests.rtr_fixtures import RTR_HEADERS, configure_rtr_test


def _build_multipart_body(
    field_name: str, filename: str, content: bytes, content_type: str = "text/csv"
) -> tuple[bytes, str]:
    boundary = "----FreshFlowStatsBoundary9a3b1c"
    body = b"".join(
        [
            f"--{boundary}\r\n".encode("ascii"),
            (
                f'Content-Disposition: form-data; name="{field_name}"; '
                f'filename="{filename}"\r\n'
            ).encode("utf-8"),
            f"Content-Type: {content_type}\r\n\r\n".encode("ascii"),
            content,
            f"\r\n--{boundary}--\r\n".encode("ascii"),
        ]
    )
    return body, f"multipart/form-data; boundary={boundary}"


async def _call_asgi(
    method: str,
    path: str,
    *,
    query_params: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    body: bytes = b"",
) -> tuple[int, dict | list]:
    query_string = urlencode(query_params or {}).encode("ascii")
    raw_headers: list[tuple[bytes, bytes]] = []
    for k, v in (headers or {}).items():
        raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    if body and not any(k == b"content-length" for k, _ in raw_headers):
        raw_headers.append((b"content-length", str(len(body)).encode("ascii")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": query_string,
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    request_sent = False
    status_code = 500
    response_chunks: list[bytes] = []

    async def receive():
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
        elif message["type"] == "http.response.body":
            response_chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    raw_body = b"".join(response_chunks)
    parsed = json.loads(raw_body.decode("utf-8")) if raw_body else {}
    return status_code, parsed


class StatisticsHTTPTest(unittest.TestCase):
    password = "isolated-test-password"
    signing_key = "stats-http-test-signing-key-2026"
    base_date = date(2026, 10, 30)

    @classmethod
    def setUpClass(cls):
        cls.password_hash = security.hash_password(cls.password)

    def setUp(self):
        compiles(TINYINT, "sqlite")(lambda *_args, **_kwargs: "INTEGER")
        self.addCleanup(deregister, TINYINT)
        self.engine = create_engine(
            "sqlite://",
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(
            self.engine,
            tables=[
                Client.__table__,
                Account.__table__,
                Setting.__table__,
                Product.__table__,
                PriceContract.__table__,
                CustomerOrder.__table__,
                OrderLine.__table__,
                InventoryLot.__table__,
                DailySales.__table__,
            ],
        )
        self.db = self.enterContext(Session(self.engine))
        self.db.add_all(
            [
                Client(
                    client_id="CL-001",
                    name="거래처A",
                    manager="담당자A",
                    phone="010-0000-0001",
                    address="서울",
                    active=1,
                    created_date=date(2024, 1, 1),
                ),
                Client(
                    client_id="CL-002",
                    name="거래처B",
                    manager="담당자B",
                    phone="010-0000-0002",
                    address="부산",
                    active=1,
                    created_date=date(2024, 1, 1),
                ),
            ]
        )
        self.db.flush()
        self.db.add_all(
            [
                Account(
                    account_id="AD-001",
                    login_id="admin",
                    password_hash=self.password_hash,
                    name="관리자",
                    role="admin",
                ),
                Account(
                    account_id="US-001",
                    login_id="user",
                    password_hash=self.password_hash,
                    name="거래처담당",
                    role="user",
                    client_id="CL-001",
                ),
                Setting(id=1, contract_start=date(2023, 11, 6), base_date=self.base_date),
                Product(
                    item_code="151",
                    kind_code="00",
                    item_name="고구마",
                    kind_name="밤",
                    category="서류",
                    unit="kg",
                    shelf_days=21,
                    market="가락도매",
                    rank_code="04",
                ),
                Product(
                    item_code="411",
                    kind_code="01",
                    item_name="사과",
                    kind_name="부사",
                    category="과일",
                    unit="kg",
                    shelf_days=8,
                    market="가락도매",
                    rank_code="04",
                ),
                PriceContract(
                    contract_id="CT-20261019-CL001",
                    client_id="CL-001",
                    start_date=date(2026, 10, 19),
                    end_date=date(2026, 11, 1),
                    status="확정",
                    confirmed_by="AD-001",
                    confirmed_at=datetime(2026, 10, 19, 9, 0, 0),
                ),
                PriceContract(
                    contract_id="CT-20261019-CL002",
                    client_id="CL-002",
                    start_date=date(2026, 10, 19),
                    end_date=date(2026, 11, 1),
                    status="확정",
                    confirmed_by="AD-001",
                    confirmed_at=datetime(2026, 10, 19, 9, 0, 0),
                ),
                PriceContract(
                    contract_id="CT-20240226-CL001",
                    client_id="CL-001",
                    start_date=date(2024, 2, 26),
                    end_date=date(2024, 3, 10),
                    status="확정",
                    confirmed_by="AD-001",
                    confirmed_at=datetime(2024, 2, 26, 9, 0, 0),
                ),
            ]
        )
        self.db.commit()

        configure_rtr_test(self, app, self.engine)
        self.enterContext(
            patch.multiple(
                security,
                JWT_SECRET_KEY=self.signing_key,
                JWT_ALGORITHM="HS256",
                JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60,
            )
        )

        self.admin_token = self._login("admin")
        self.user_token = self._login("user")

    def _request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        query_params: dict[str, str] | None = None,
        json_body: dict | None = None,
        multipart: tuple[bytes, str] | None = None,
    ) -> tuple[int, dict | list]:
        headers = RTR_HEADERS.copy() if path == "/api/auth/login" else {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        body = b""
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif multipart is not None:
            body, content_type = multipart
            headers["Content-Type"] = content_type
        return asyncio.run(
            _call_asgi(
                method,
                path,
                query_params=query_params,
                headers=headers,
                body=body,
            )
        )

    def _login(self, login_id: str) -> str:
        status, payload = self._request(
            "POST",
            "/api/auth/login",
            json_body={"login_id": login_id, "password": self.password},
        )
        self.assertEqual(status, 200)
        return payload["access_token"]

    def test_admin_auth_required_on_statistics_endpoints(self):
        endpoints = [
            ("GET", "/api/admin/reports/sales", {"from": "2026-10-01", "to": "2026-10-30"}),
            ("GET", "/api/admin/reports/discard-loss", {"from": "2026-10-01", "to": "2026-10-30"}),
            ("GET", "/api/admin/reports/contract-profit", {"from": "2026-10-01", "to": "2026-10-30"}),
        ]
        for method, path, params in endpoints:
            s1, b1 = self._request(method, path, query_params=params)
            self.assertEqual(s1, 401)
            self.assertEqual(b1["detail"]["code"], "UNAUTHORIZED")

            s2, b2 = self._request(method, path, token=self.user_token, query_params=params)
            self.assertEqual(s2, 403)
            self.assertEqual(b2["detail"]["code"], "FORBIDDEN")

        s3, b3 = self._request(
            "POST",
            "/api/admin/order-history/upload",
            token=self.user_token,
            multipart=_build_multipart_body("file", "hist.csv", b"client_id\n"),
        )
        self.assertEqual(s3, 403)
        self.assertEqual(b3["detail"]["code"], "FORBIDDEN")

    def test_sales_report_rounding_null_rate_and_base_date_cap(self):
        self.db.add_all(
            [
                DailySales(
                    item_code="151",
                    kind_code="00",
                    sales_date=date(2026, 10, 29),
                    sold_qty=200,
                    sales_amount=800000,
                    discarded_qty=3,
                    end_stock_qty=500,
                ),
                # Future after base_date (must be ignored even if to=2026-11-10)
                DailySales(
                    item_code="151",
                    kind_code="00",
                    sales_date=date(2026, 11, 1),
                    sold_qty=999,
                    sales_amount=999000,
                    discarded_qty=10,
                    end_stock_qty=0,
                ),
                # 411/01 has sales/discard with 0 inbound -> discard_rate = None
                DailySales(
                    item_code="411",
                    kind_code="01",
                    sales_date=date(2026, 10, 28),
                    sold_qty=50,
                    sales_amount=250000,
                    discarded_qty=5,
                    end_stock_qty=0,
                ),
                InventoryLot(
                    lot_id="LOT-20261028-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 28),
                    expire_date=date(2026, 11, 18),
                    in_qty=8000,
                    in_price=3000,
                    total_amount=24000000,
                    current_qty=7797,
                    discarded_qty=3,
                    discarded_date=date(2026, 10, 29),
                ),
            ]
        )
        self.db.commit()

        # 3 / 8000 = 0.000375 -> ROUND_HALF_UP to 4 decimals = 0.0004
        # total: 8 / 8000 = 0.001
        status, body = self._request(
            "GET",
            "/api/admin/reports/sales",
            token=self.admin_token,
            query_params={"from": "2026-10-01", "to": "2026-11-10"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(body["rows"]), 2)
        self.assertEqual(body["rows"][0]["discard_rate"], 0.0004)
        self.assertEqual(body["rows"][0]["in_qty"], 8000)
        self.assertEqual(body["rows"][1]["in_qty"], 0)
        self.assertIsNone(body["rows"][1]["discard_rate"])
        self.assertEqual(
            body["total"],
            {
                "sold_qty": 250,
                "sales_amount": 1050000,
                "discarded_qty": 8,
                "in_qty": 8000,
                "discard_rate": 0.001,
            },
        )

        # Category filter
        status, filtered = self._request(
            "GET",
            "/api/admin/reports/sales",
            token=self.admin_token,
            query_params={"from": "2026-10-01", "to": "2026-10-30", "category": "서류"},
        )
        self.assertEqual(status, 200)
        self.assertEqual([r["item_code"] for r in filtered["rows"]], ["151"])

        # Invalid range
        status, err = self._request(
            "GET",
            "/api/admin/reports/sales",
            token=self.admin_token,
            query_params={"from": "2026-10-30", "to": "2026-10-01"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(err["detail"]["code"], "BAD_DATE")

    def test_discard_loss_report(self):
        self.db.add_all(
            [
                InventoryLot(
                    lot_id="LOT-20261010-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 10),
                    expire_date=date(2026, 10, 28),
                    in_qty=100,
                    in_price=3000,
                    total_amount=300000,
                    current_qty=0,
                    discarded_qty=20,
                    discarded_date=date(2026, 10, 29),
                ),
                InventoryLot(
                    lot_id="LOT-20261015-000001",
                    item_code="411",
                    kind_code="01",
                    auction_date=date(2026, 10, 15),
                    expire_date=date(2026, 10, 23),
                    in_qty=50,
                    in_price=4000,
                    total_amount=200000,
                    current_qty=0,
                    discarded_qty=25,
                    discarded_date=date(2026, 10, 25),
                ),
                # Future discarded_date after base_date -> excluded
                InventoryLot(
                    lot_id="LOT-20261020-000001",
                    item_code="411",
                    kind_code="01",
                    auction_date=date(2026, 10, 20),
                    expire_date=date(2026, 10, 31),
                    in_qty=50,
                    in_price=5000,
                    total_amount=250000,
                    current_qty=0,
                    discarded_qty=10,
                    discarded_date=date(2026, 11, 1),
                ),
            ]
        )
        self.db.commit()

        status, body = self._request(
            "GET",
            "/api/admin/reports/discard-loss",
            token=self.admin_token,
            query_params={"from": "2026-10-01", "to": "2026-11-10"},
        )
        self.assertEqual(status, 200)
        # 411/01 (100000) > 151/00 (60000)
        self.assertEqual([r["item_code"] for r in body["rows"]], ["411", "151"])
        self.assertEqual(body["rows"][0]["loss_amount"], 100000)
        self.assertEqual(body["rows"][1]["loss_amount"], 60000)
        self.assertEqual(body["total"], {"discarded_qty": 45, "loss_amount": 160000})

    def test_contract_profit_report_and_client_filter(self):
        self.db.add_all(
            [
                InventoryLot(
                    lot_id="LOT-20261020-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 20),
                    expire_date=date(2026, 11, 10),
                    in_qty=100,
                    in_price=3000,
                    total_amount=300000,
                    current_qty=100,
                ),
                InventoryLot(
                    lot_id="LOT-20261021-000001",
                    item_code="411",
                    kind_code="01",
                    auction_date=date(2026, 10, 21),
                    expire_date=date(2026, 10, 29),
                    in_qty=50,
                    in_price=4000,
                    total_amount=200000,
                    current_qty=50,
                ),
                CustomerOrder(
                    order_id="ORD-20261025-0001",
                    client_id="CL-001",
                    contract_id="CT-20261019-CL001",
                    order_date=date(2026, 10, 25),
                    status="출고",
                    shipped_date=date(2026, 10, 25),
                ),
                CustomerOrder(
                    order_id="ORD-20261026-0001",
                    client_id="CL-002",
                    contract_id="CT-20261019-CL002",
                    order_date=date(2026, 10, 26),
                    status="출고",
                    shipped_date=date(2026, 10, 26),
                ),
                OrderLine(
                    order_id="ORD-20261025-0001",
                    line_no=1,
                    item_code="151",
                    kind_code="00",
                    qty=60,
                    unit_price=3900,
                    amount=234000,
                ),
                OrderLine(
                    order_id="ORD-20261026-0001",
                    line_no=1,
                    item_code="151",
                    kind_code="00",
                    qty=40,
                    unit_price=4100,
                    amount=164000,
                ),
            ]
        )
        self.db.commit()

        # All clients: 151/00 avg contract = (234000+164000)/100 = 3980, avg in = 3000 -> margin 0.3267
        # 411/01 has 0 shipped -> avg_contract_price=None, margin_rate=None
        status, body = self._request(
            "GET",
            "/api/admin/reports/contract-profit",
            token=self.admin_token,
            query_params={"from": "2026-10-19", "to": "2026-10-30"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(body["rows"]), 2)
        self.assertEqual(body["rows"][0]["avg_contract_price"], 3980)
        self.assertEqual(body["rows"][0]["avg_in_price"], 3000)
        self.assertEqual(body["rows"][0]["margin_rate"], 0.3267)
        self.assertIsNone(body["rows"][1]["avg_contract_price"])
        self.assertIsNone(body["rows"][1]["margin_rate"])

        # Filter by CL-001 -> only 151/00 shipped by CL-001 (3900 vs 3000 -> 0.3)
        status, cl_body = self._request(
            "GET",
            "/api/admin/reports/contract-profit",
            token=self.admin_token,
            query_params={
                "from": "2026-10-19",
                "to": "2026-10-30",
                "client_id": "CL-001",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(cl_body["rows"]), 1)
        self.assertEqual(cl_body["rows"][0]["avg_contract_price"], 3900)
        self.assertEqual(cl_body["rows"][0]["margin_rate"], 0.3)
        self.assertEqual(
            cl_body["total"],
            {
                "avg_contract_price": 3900,
                "avg_in_price": 3000,
                "margin_rate": 0.3,
            },
        )

    def test_upload_order_history_csv_grouping_validation_and_side_effects(self):
        # Seed pre-existing lot & daily_sales to ensure REQ-28 does NOT alter them
        self.db.add(
            InventoryLot(
                lot_id="LOT-20261030-000001",
                item_code="151",
                kind_code="00",
                auction_date=date(2026, 10, 30),
                expire_date=date(2026, 11, 20),
                in_qty=500,
                in_price=3000,
                total_amount=1500000,
                current_qty=500,
            )
        )
        self.db.add(
            DailySales(
                item_code="151",
                kind_code="00",
                sales_date=date(2024, 3, 4),
                sold_qty=0,
                sales_amount=0,
                discarded_qty=0,
                end_stock_qty=100,
            )
        )
        self.db.commit()

        # Invalid CSV: missing contract date + duplicate line -> atomic rollback
        bad_csv = (
            "client_id,order_date,item_code,kind_code,qty,unit_price\n"
            "CL-001,2024-03-04,151,00,110,3900\n"
            "CL-001,2024-03-04,151,00,20,3900\n"
            "CL-001,2024-01-01,151,00,10,3500\n"
        ).encode("utf-8")
        status, err = self._request(
            "POST",
            "/api/admin/order-history/upload",
            token=self.admin_token,
            multipart=_build_multipart_body("file", "bad_hist.csv", bad_csv),
        )
        self.assertEqual(status, 400)
        self.assertEqual(err["detail"]["code"], "CSV_INVALID")
        self.assertEqual(len(err["detail"]["errors"]), 2)
        with Session(self.engine) as check_db:
            self.assertEqual(check_db.scalars(select(CustomerOrder)).all(), [])

        # Valid CSV: 2 lines for CL-001 on 2024-03-04 + 1 line for CL-001 on 2026-10-29
        good_csv = (
            "\ufeffclient_id,order_date,item_code,kind_code,qty,unit_price\n"
            "CL-001,2024-03-04,151,00,110,3900\n"
            "CL-001,2024-03-04,411,01,50,4200\n"
            "CL-001,2026-10-29,151,00,30,4100\n"
        ).encode("utf-8")
        status, body = self._request(
            "POST",
            "/api/admin/order-history/upload",
            token=self.admin_token,
            multipart=_build_multipart_body("file", "good_hist.csv", good_csv),
        )
        self.assertEqual(status, 201)
        self.assertEqual(
            body,
            {
                "saved": 2,
                "saved_lines": 3,
                "order_ids": ["ORD-20240304-0001", "ORD-20261029-0001"],
            },
        )

        with Session(self.engine) as check_db:
            ord1 = check_db.get(CustomerOrder, "ORD-20240304-0001")
            self.assertIsNotNone(ord1)
            self.assertEqual(ord1.status, "출고")
            self.assertEqual(ord1.shipped_date, date(2024, 3, 4))
            self.assertEqual(ord1.contract_id, "CT-20240226-CL001")

            lines = check_db.scalars(
                select(OrderLine)
                .where(OrderLine.order_id == "ORD-20240304-0001")
                .order_by(OrderLine.line_no.asc())
            ).all()
            self.assertEqual(len(lines), 2)
            self.assertEqual(lines[0].amount, 429000)
            self.assertEqual(lines[1].amount, 210000)

            # Verify inventory_lot and daily_sales were NOT altered
            lot = check_db.get(InventoryLot, "LOT-20261030-000001")
            self.assertEqual(lot.current_qty, 500)
            daily = check_db.get(DailySales, ("151", "00", date(2024, 3, 4)))
            self.assertEqual(daily.sold_qty, 0)
            self.assertEqual(daily.end_stock_qty, 100)
