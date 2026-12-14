import asyncio
import json
import unittest
from datetime import date, datetime
from unittest.mock import patch
from urllib.parse import urlencode

from sqlalchemy import create_engine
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


class DashboardHTTPTest(unittest.TestCase):
    password = "isolated-test-password"
    signing_key = "dashboard-http-test-signing-key-2026"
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
                    created_date=date(2026, 1, 1),
                ),
                Client(
                    client_id="CL-002",
                    name="거래처B",
                    manager="담당자B",
                    phone="010-0000-0002",
                    address="부산",
                    active=1,
                    created_date=date(2026, 1, 1),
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
    ) -> tuple[int, dict | list]:
        headers = RTR_HEADERS.copy() if path == "/api/auth/login" else {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        body = b""
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"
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

    def test_admin_auth_required_on_dashboard(self):
        s1, b1 = self._request("GET", "/api/admin/dashboard")
        self.assertEqual(s1, 401)
        self.assertEqual(b1["detail"]["code"], "UNAUTHORIZED")

        s2, b2 = self._request("GET", "/api/admin/dashboard", token=self.user_token)
        self.assertEqual(s2, 403)
        self.assertEqual(b2["detail"]["code"], "FORBIDDEN")

    def test_dashboard_summary_weekly_monthly_and_client_ranking(self):
        self.db.add_all(
            [
                # Active stock: 151/00 = 100 (expiring in 2 days -> expiring_lots += 1), 411/01 = 50 (expiring in 5 days)
                InventoryLot(
                    lot_id="LOT-20261011-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 11),
                    expire_date=date(2026, 11, 1),
                    in_qty=100,
                    in_price=3000,
                    total_amount=300000,
                    current_qty=100,
                ),
                InventoryLot(
                    lot_id="LOT-20261027-000001",
                    item_code="411",
                    kind_code="01",
                    auction_date=date(2026, 10, 27),
                    expire_date=date(2026, 11, 4),
                    in_qty=50,
                    in_price=4000,
                    total_amount=200000,
                    current_qty=50,
                ),
                # Month discard lot in Oct 2026 (20 * 2500 = 50000)
                InventoryLot(
                    lot_id="LOT-20261005-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 5),
                    expire_date=date(2026, 10, 26),
                    in_qty=100,
                    in_price=2500,
                    total_amount=250000,
                    current_qty=0,
                    discarded_qty=20,
                    discarded_date=date(2026, 10, 27),
                ),
                # Prior month discard lot (Sept) -> excluded from summary month_discard_loss
                InventoryLot(
                    lot_id="LOT-20260901-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 9, 1),
                    expire_date=date(2026, 9, 22),
                    in_qty=50,
                    in_price=2000,
                    total_amount=100000,
                    current_qty=0,
                    discarded_qty=10,
                    discarded_date=date(2026, 9, 25),
                ),
                # Yesterday (2026-10-29) shipped orders: 2 orders (CL-001=400000, CL-002=600000)
                CustomerOrder(
                    order_id="ORD-20261029-0001",
                    client_id="CL-001",
                    contract_id="CT-20261019-CL001",
                    order_date=date(2026, 10, 29),
                    status="출고",
                    shipped_date=date(2026, 10, 29),
                ),
                CustomerOrder(
                    order_id="ORD-20261029-0002",
                    client_id="CL-002",
                    contract_id="CT-20261019-CL002",
                    order_date=date(2026, 10, 29),
                    status="출고",
                    shipped_date=date(2026, 10, 29),
                ),
                # Earlier shipped order in Sept (within 2026-09-01..2026-10-30, NOT yesterday)
                CustomerOrder(
                    order_id="ORD-20260915-0001",
                    client_id="CL-001",
                    contract_id="CT-20261019-CL001",
                    order_date=date(2026, 9, 15),
                    status="출고",
                    shipped_date=date(2026, 9, 15),
                ),
                # Pending orders: 1 enough stock (151/00 qty=80 <= 100), 1 short stock (411/01 qty=70 > 50)
                CustomerOrder(
                    order_id="ORD-20261030-0001",
                    client_id="CL-001",
                    contract_id="CT-20261019-CL001",
                    order_date=date(2026, 10, 30),
                    status="접수",
                ),
                CustomerOrder(
                    order_id="ORD-20261030-0002",
                    client_id="CL-002",
                    contract_id="CT-20261019-CL002",
                    order_date=date(2026, 10, 30),
                    status="접수",
                ),
                OrderLine(
                    order_id="ORD-20261029-0001",
                    line_no=1,
                    item_code="151",
                    kind_code="00",
                    qty=100,
                    unit_price=4000,
                    amount=400000,
                ),
                OrderLine(
                    order_id="ORD-20261029-0002",
                    line_no=1,
                    item_code="411",
                    kind_code="01",
                    qty=120,
                    unit_price=5000,
                    amount=600000,
                ),
                OrderLine(
                    order_id="ORD-20260915-0001",
                    line_no=1,
                    item_code="151",
                    kind_code="00",
                    qty=100,
                    unit_price=3000,
                    amount=300000,
                ),
                OrderLine(
                    order_id="ORD-20261030-0001",
                    line_no=1,
                    item_code="151",
                    kind_code="00",
                    qty=80,
                    unit_price=4000,
                    amount=320000,
                ),
                OrderLine(
                    order_id="ORD-20261030-0002",
                    line_no=1,
                    item_code="411",
                    kind_code="01",
                    qty=70,
                    unit_price=5000,
                    amount=350000,
                ),
                # DailySales in two weeks / two months
                DailySales(
                    item_code="151",
                    kind_code="00",
                    sales_date=date(2026, 9, 15),
                    sold_qty=100,
                    sales_amount=300000,
                    discarded_qty=0,
                    end_stock_qty=0,
                ),
                DailySales(
                    item_code="151",
                    kind_code="00",
                    sales_date=date(2026, 10, 29),
                    sold_qty=100,
                    sales_amount=400000,
                    discarded_qty=0,
                    end_stock_qty=100,
                ),
                DailySales(
                    item_code="411",
                    kind_code="01",
                    sales_date=date(2026, 10, 29),
                    sold_qty=120,
                    sales_amount=600000,
                    discarded_qty=0,
                    end_stock_qty=50,
                ),
            ]
        )
        self.db.commit()

        # Weekly + category (even if from=2026-09-01..2026-10-30, summary uses today=2026-10-30)
        status, weekly = self._request(
            "GET",
            "/api/admin/dashboard",
            token=self.admin_token,
            query_params={
                "from": "2026-09-01",
                "to": "2026-10-30",
                "unit": "week",
                "group": "category",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            weekly["summary"],
            {
                "yesterday_sales": 1000000,
                "yesterday_ship_count": 2,
                "month_discard_loss": 50000,
                "month_discard_lots": 1,
                "pending_orders": 2,
                "short_orders": 1,
                "expiring_lots": 1,
            },
        )
        # 2026-09-15 -> Monday 2026-09-14; 2026-10-29 -> Monday 2026-10-26
        self.assertEqual(
            weekly["sales"],
            [
                {
                    "period": "2026-09-14",
                    "key": "서류",
                    "sold_qty": 100,
                    "sales_amount": 300000,
                    "item_name": None,
                    "kind_name": None,
                },
                {
                    "period": "2026-10-26",
                    "key": "과일",
                    "sold_qty": 120,
                    "sales_amount": 600000,
                    "item_name": None,
                    "kind_name": None,
                },
                {
                    "period": "2026-10-26",
                    "key": "서류",
                    "sold_qty": 100,
                    "sales_amount": 400000,
                    "item_name": None,
                    "kind_name": None,
                },
            ],
        )
        # Client ranking: CL-001 (400k + 300k = 700k) > CL-002 (600k)
        self.assertEqual(
            weekly["clients"],
            [
                {"client_id": "CL-001", "name": "거래처A", "sales_amount": 700000},
                {"client_id": "CL-002", "name": "거래처B", "sales_amount": 600000},
            ],
        )

        # Monthly + item grouping
        status, monthly = self._request(
            "GET",
            "/api/admin/dashboard",
            token=self.admin_token,
            query_params={
                "from": "2026-09-01",
                "to": "2026-10-30",
                "unit": "month",
                "group": "item",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            monthly["sales"],
            [
                {
                    "period": "2026-09-01",
                    "key": "151-00",
                    "sold_qty": 100,
                    "sales_amount": 300000,
                    "item_name": "고구마",
                    "kind_name": "밤",
                },
                {
                    "period": "2026-10-01",
                    "key": "151-00",
                    "sold_qty": 100,
                    "sales_amount": 400000,
                    "item_name": "고구마",
                    "kind_name": "밤",
                },
                {
                    "period": "2026-10-01",
                    "key": "411-01",
                    "sold_qty": 120,
                    "sales_amount": 600000,
                    "item_name": "사과",
                    "kind_name": "부사",
                },
            ],
        )
