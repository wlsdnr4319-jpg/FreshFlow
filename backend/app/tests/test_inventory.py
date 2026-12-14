import asyncio
import json
import unittest
from datetime import date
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


class InventoryHTTPTest(unittest.TestCase):
    password = "isolated-test-password"
    signing_key = "inventory-http-test-signing-key-2026"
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
            ],
        )
        self.db = self.enterContext(Session(self.engine))
        self.db.add(
            Client(
                client_id="CL-001",
                name="거래처A",
                manager="담당자A",
                phone="010-0000-0000",
                address="서울",
                active=1,
                created_date=self.base_date,
            )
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
                Setting(id=1, contract_start=self.base_date, base_date=self.base_date),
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
                    item_code="152",
                    kind_code="01",
                    item_name="감자",
                    kind_name="수미(노지)",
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
                    confirmed_at=date(2026, 10, 19),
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

    def test_admin_auth_required_on_inventory_endpoints(self):
        status, body = self._request("GET", "/api/admin/inventory")
        self.assertEqual(status, 401)
        self.assertEqual(body["detail"]["code"], "UNAUTHORIZED")

        status, body = self._request("GET", "/api/admin/inventory", token=self.user_token)
        self.assertEqual(status, 403)
        self.assertEqual(body["detail"]["code"], "FORBIDDEN")

        status, body = self._request(
            "GET", "/api/admin/inventory/151/00", token=self.user_token
        )
        self.assertEqual(status, 403)
        self.assertEqual(body["detail"]["code"], "FORBIDDEN")

    def test_inventory_summary_calculations_and_filters(self):
        self.db.add_all(
            [
                # 151/00: expiring in 0 days (included in stock and expiring)
                InventoryLot(
                    lot_id="LOT-20261010-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 10),
                    expire_date=date(2026, 10, 30),
                    in_qty=100,
                    in_price=2800,
                    total_amount=280000,
                    current_qty=50,
                ),
                # 151/00: expiring in 2 days (included in stock and expiring)
                InventoryLot(
                    lot_id="LOT-20261011-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 11),
                    expire_date=date(2026, 11, 1),
                    in_qty=200,
                    in_price=2900,
                    total_amount=580000,
                    current_qty=100,
                ),
                # 151/00: expiring in 3 days (included in stock, NOT expiring)
                InventoryLot(
                    lot_id="LOT-20261012-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 12),
                    expire_date=date(2026, 11, 2),
                    in_qty=300,
                    in_price=3000,
                    total_amount=900000,
                    current_qty=200,
                ),
                # 151/00: expired lot (excluded)
                InventoryLot(
                    lot_id="LOT-20261001-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 1),
                    expire_date=date(2026, 10, 29),
                    in_qty=100,
                    in_price=2500,
                    total_amount=250000,
                    current_qty=40,
                ),
                # 151/00: future lot after base_date (excluded)
                InventoryLot(
                    lot_id="LOT-20261031-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 31),
                    expire_date=date(2026, 11, 21),
                    in_qty=500,
                    in_price=3100,
                    total_amount=1550000,
                    current_qty=500,
                ),
                # 152/01: small stock (50) with pending order larger than stock (120) -> available 0
                InventoryLot(
                    lot_id="LOT-20261029-000001",
                    item_code="152",
                    kind_code="01",
                    auction_date=date(2026, 10, 29),
                    expire_date=date(2026, 11, 19),
                    in_qty=50,
                    in_price=1800,
                    total_amount=90000,
                    current_qty=50,
                ),
                # 411/01: 0 remaining stock lot
                InventoryLot(
                    lot_id="LOT-20261025-000001",
                    item_code="411",
                    kind_code="01",
                    auction_date=date(2026, 10, 25),
                    expire_date=date(2026, 11, 2),
                    in_qty=80,
                    in_price=4000,
                    total_amount=320000,
                    current_qty=0,
                ),
                # Orders: 1 pending <= base_date, 1 shipped, 1 cancelled, 1 future pending
                CustomerOrder(
                    order_id="ORD-20261030-0001",
                    client_id="CL-001",
                    contract_id="CT-20261019-CL001",
                    order_date=date(2026, 10, 30),
                    status="접수",
                ),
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
                    client_id="CL-001",
                    contract_id="CT-20261019-CL001",
                    order_date=date(2026, 10, 29),
                    status="취소",
                ),
                CustomerOrder(
                    order_id="ORD-20261031-0001",
                    client_id="CL-001",
                    contract_id="CT-20261019-CL001",
                    order_date=date(2026, 10, 31),
                    status="접수",
                ),
                OrderLine(
                    order_id="ORD-20261030-0001",
                    line_no=1,
                    item_code="151",
                    kind_code="00",
                    qty=120,
                    unit_price=4120,
                    amount=494400,
                ),
                OrderLine(
                    order_id="ORD-20261030-0001",
                    line_no=2,
                    item_code="152",
                    kind_code="01",
                    qty=120,
                    unit_price=2350,
                    amount=282000,
                ),
                OrderLine(
                    order_id="ORD-20261029-0001",
                    line_no=1,
                    item_code="151",
                    kind_code="00",
                    qty=99,
                    unit_price=4120,
                    amount=407880,
                ),
                OrderLine(
                    order_id="ORD-20261029-0002",
                    line_no=1,
                    item_code="151",
                    kind_code="00",
                    qty=77,
                    unit_price=4120,
                    amount=317240,
                ),
                OrderLine(
                    order_id="ORD-20261031-0001",
                    line_no=1,
                    item_code="151",
                    kind_code="00",
                    qty=50,
                    unit_price=4120,
                    amount=206000,
                ),
            ]
        )
        self.db.commit()

        status, rows = self._request("GET", "/api/admin/inventory", token=self.admin_token)
        self.assertEqual(status, 200)
        self.assertEqual(len(rows), 3)

        sweet_potato, potato, apple = rows
        self.assertEqual(
            sweet_potato,
            {
                "item_code": "151",
                "kind_code": "00",
                "item_name": "고구마",
                "kind_name": "밤",
                "category": "서류",
                "stock_qty": 350,
                "pending_qty": 120,
                "available_qty": 230,
                "expiring_qty": 150,
                "lot_count": 3,
                "nearest_expire": "2026-10-30",
            },
        )
        self.assertEqual(potato["stock_qty"], 50)
        self.assertEqual(potato["pending_qty"], 120)
        self.assertEqual(potato["available_qty"], 0)
        self.assertEqual(
            apple,
            {
                "item_code": "411",
                "kind_code": "01",
                "item_name": "사과",
                "kind_name": "부사",
                "category": "과일",
                "stock_qty": 0,
                "pending_qty": 0,
                "available_qty": 0,
                "expiring_qty": 0,
                "lot_count": 0,
                "nearest_expire": None,
            },
        )

        # Category and keyword filters
        status, filtered = self._request(
            "GET",
            "/api/admin/inventory",
            token=self.admin_token,
            query_params={"category": "서류", "q": "고구마"},
        )
        self.assertEqual(status, 200)
        self.assertEqual([(r["item_code"], r["kind_code"]) for r in filtered], [("151", "00")])

    def test_product_inventory_lots_order_and_404(self):
        self.db.add_all(
            [
                InventoryLot(
                    lot_id="LOT-20261015-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 15),
                    expire_date=date(2026, 11, 5),
                    in_qty=400,
                    in_price=3000,
                    total_amount=1200000,
                    current_qty=250,
                ),
                InventoryLot(
                    lot_id="LOT-20261010-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 10),
                    expire_date=date(2026, 10, 30),
                    in_qty=100,
                    in_price=2800,
                    total_amount=280000,
                    current_qty=60,
                ),
                # Excluded: zero current_qty, expired, future
                InventoryLot(
                    lot_id="LOT-20261011-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 11),
                    expire_date=date(2026, 11, 1),
                    in_qty=100,
                    in_price=2850,
                    total_amount=285000,
                    current_qty=0,
                ),
                InventoryLot(
                    lot_id="LOT-20261001-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 1),
                    expire_date=date(2026, 10, 29),
                    in_qty=100,
                    in_price=2500,
                    total_amount=250000,
                    current_qty=30,
                ),
                InventoryLot(
                    lot_id="LOT-20261031-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 31),
                    expire_date=date(2026, 11, 21),
                    in_qty=200,
                    in_price=3100,
                    total_amount=620000,
                    current_qty=200,
                ),
            ]
        )
        self.db.commit()

        status, lots = self._request(
            "GET", "/api/admin/inventory/151/00", token=self.admin_token
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            lots,
            [
                {
                    "lot_id": "LOT-20261010-000001",
                    "auction_date": "2026-10-10",
                    "in_qty": 100,
                    "expire_date": "2026-10-30",
                    "days_left": 0,
                    "current_qty": 60,
                    "in_price": 2800,
                },
                {
                    "lot_id": "LOT-20261015-000001",
                    "auction_date": "2026-10-15",
                    "in_qty": 400,
                    "expire_date": "2026-11-05",
                    "days_left": 6,
                    "current_qty": 250,
                    "in_price": 3000,
                },
            ],
        )

        # Valid product with no active lots -> empty list
        status, empty_lots = self._request(
            "GET", "/api/admin/inventory/411/01", token=self.admin_token
        )
        self.assertEqual(status, 200)
        self.assertEqual(empty_lots, [])

        # Unknown product -> 404
        status, body = self._request(
            "GET", "/api/admin/inventory/999/00", token=self.admin_token
        )
        self.assertEqual(status, 404)
        self.assertEqual(body["detail"]["code"], "NOT_FOUND")
