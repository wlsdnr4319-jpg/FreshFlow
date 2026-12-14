import asyncio
import json
import unittest
from datetime import date, timedelta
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
from app.models import Account, Client, DailySales, InventoryLot, Product, Setting
from app.tests.rtr_fixtures import RTR_HEADERS, configure_rtr_test


def _build_multipart_body(
    field_name: str, filename: str, content: bytes, content_type: str = "text/csv"
) -> tuple[bytes, str]:
    boundary = "----FreshFlowTestBoundary7d9f2a"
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
) -> tuple[int, dict]:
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


class InboundHTTPTest(unittest.TestCase):
    password = "isolated-test-password"
    signing_key = "inbound-http-test-signing-key-2026"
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
                InventoryLot.__table__,
                DailySales.__table__,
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

    def test_admin_auth_required_on_lots_endpoints(self):
        status, body = self._request("GET", "/api/admin/lots")
        self.assertEqual(status, 401)
        self.assertEqual(body["detail"]["code"], "UNAUTHORIZED")

        status, body = self._request("GET", "/api/admin/lots", token=self.user_token)
        self.assertEqual(status, 403)
        self.assertEqual(body["detail"]["code"], "FORBIDDEN")

        csv_bytes = b"item_code,kind_code,auction_date,in_qty,in_price\n151,00,2026-10-30,10,1000\n"
        status, body = self._request(
            "POST",
            "/api/admin/lots/upload",
            token=self.user_token,
            multipart=_build_multipart_body("file", "lots.csv", csv_bytes),
        )
        self.assertEqual(status, 403)
        self.assertEqual(body["detail"]["code"], "FORBIDDEN")

    def test_upload_lots_csv_success_and_sequential_lot_ids(self):
        csv_first = (
            "\ufeffitem_code,kind_code,auction_date,in_qty,in_price\n"
            "151,00,2026-10-30,900,3000\n"
            "152,01,2026-10-30,1300,1800\n"
        ).encode("utf-8")
        status, body = self._request(
            "POST",
            "/api/admin/lots/upload",
            token=self.admin_token,
            multipart=_build_multipart_body("file", "lots1.csv", csv_first),
        )
        self.assertEqual(status, 201)
        self.assertEqual(
            body,
            {
                "saved": 2,
                "lot_ids": ["LOT-20261030-000001", "LOT-20261030-000002"],
            },
        )

        # Second upload on the same auction_date should continue the sequence.
        csv_second = (
            "item_code,kind_code,auction_date,in_qty,in_price\n"
            "151,00,2026-10-30,100,3100\n"
        ).encode("utf-8")
        status, body = self._request(
            "POST",
            "/api/admin/lots/upload",
            token=self.admin_token,
            multipart=_build_multipart_body("file", "lots2.csv", csv_second),
        )
        self.assertEqual(status, 201)
        self.assertEqual(body, {"saved": 1, "lot_ids": ["LOT-20261030-000003"]})

        with Session(self.engine) as check_db:
            lot1 = check_db.get(InventoryLot, "LOT-20261030-000001")
            self.assertIsNotNone(lot1)
            self.assertEqual(lot1.kind_code, "00")
            self.assertEqual(lot1.expire_date, date(2026, 11, 20))
            self.assertEqual(lot1.total_amount, 2700000)
            self.assertEqual(lot1.current_qty, 900)

            daily_151 = check_db.get(DailySales, ("151", "00", date(2026, 10, 30)))
            self.assertIsNotNone(daily_151)
            self.assertEqual(daily_151.end_stock_qty, 1000)

    def test_upload_lots_csv_atomic_rollback_on_validation_errors(self):
        bad_csv = (
            "item_code,kind_code,auction_date,in_qty,in_price\n"
            "151,00,2026-10-30,900,3000\n"
            "999,00,2026-10-31,12.5,0\n"
        ).encode("utf-8")
        status, body = self._request(
            "POST",
            "/api/admin/lots/upload",
            token=self.admin_token,
            multipart=_build_multipart_body("file", "bad.csv", bad_csv),
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["detail"]["code"], "CSV_INVALID")
        self.assertEqual(body["detail"]["message"], "CSV에 오류가 있습니다")
        errors = body["detail"]["errors"]
        self.assertGreaterEqual(len(errors), 4)
        self.assertTrue(all(e["row"] == 3 for e in errors))

        with Session(self.engine) as check_db:
            lots = check_db.scalars(select(InventoryLot)).all()
            self.assertEqual(lots, [])

    def test_list_lots_filters_and_base_date_cap(self):
        self.db.add_all(
            [
                InventoryLot(
                    lot_id="LOT-20261029-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 29),
                    expire_date=date(2026, 11, 19),
                    in_qty=500,
                    in_price=2800,
                    total_amount=1400000,
                    current_qty=0,
                    discarded_qty=0,
                ),
                InventoryLot(
                    lot_id="LOT-20261030-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 30),
                    expire_date=date(2026, 11, 20),
                    in_qty=900,
                    in_price=3000,
                    total_amount=2700000,
                    current_qty=780,
                    discarded_qty=0,
                ),
                InventoryLot(
                    lot_id="LOT-20261030-000002",
                    item_code="152",
                    kind_code="01",
                    auction_date=date(2026, 10, 30),
                    expire_date=date(2026, 11, 20),
                    in_qty=400,
                    in_price=1900,
                    total_amount=760000,
                    current_qty=400,
                    discarded_qty=0,
                ),
                # Future lot after base_date (2026-10-30) must never appear.
                InventoryLot(
                    lot_id="LOT-20261102-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 11, 2),
                    expire_date=date(2026, 11, 23),
                    in_qty=300,
                    in_price=3100,
                    total_amount=930000,
                    current_qty=300,
                    discarded_qty=0,
                ),
            ]
        )
        self.db.commit()

        status, rows = self._request(
            "GET",
            "/api/admin/lots",
            token=self.admin_token,
            query_params={"to": "2026-11-10"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            [r["lot_id"] for r in rows],
            ["LOT-20261030-000002", "LOT-20261030-000001", "LOT-20261029-000001"],
        )

        status, rows = self._request(
            "GET",
            "/api/admin/lots",
            token=self.admin_token,
            query_params={"item_code": "151", "kind_code": "00", "remaining": "true"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["lot_id"], "LOT-20261030-000001")
        self.assertEqual(rows[0]["item_name"], "고구마")
        self.assertEqual(rows[0]["kind_name"], "밤")

        status, body = self._request(
            "GET",
            "/api/admin/lots",
            token=self.admin_token,
            query_params={"from": "2026-10-30", "to": "2026-10-20"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["detail"]["code"], "BAD_DATE")

    def test_list_lots_discarded_by_discard_date(self):
        def lot(lot_id, auction, discarded_qty, discarded_date):
            return InventoryLot(lot_id=lot_id, item_code="151", kind_code="00", auction_date=auction,
                                expire_date=auction + timedelta(days=5), in_qty=100, in_price=3000,
                                total_amount=300000, current_qty=0, discarded_qty=discarded_qty,
                                discarded_date=discarded_date)

        self.db.add_all([
            lot("LOT-20261001-000001", date(2026, 10, 1), 40, date(2026, 10, 7)),   # 입고는 기간 밖, 폐기는 안
            lot("LOT-20261020-000001", date(2026, 10, 20), 10, date(2026, 10, 26)),
            lot("LOT-20261021-000001", date(2026, 10, 21), 0, None),                 # 다 팔림
            lot("LOT-20260901-000001", date(2026, 9, 1), 5, date(2026, 9, 7)),      # 폐기도 기간 밖
        ])
        self.db.commit()

        status, rows = self._request(
            "GET", "/api/admin/lots", token=self.admin_token,
            query_params={"from": "2026-10-05", "to": "2026-10-30", "discarded": "true"},
        )
        self.assertEqual(status, 200)
        self.assertEqual([r["lot_id"] for r in rows], ["LOT-20261020-000001", "LOT-20261001-000001"])
        self.assertEqual(rows[1]["discarded_qty"], 40)

    def test_update_lot_expire_date_rules(self):
        self.db.add_all(
            [
                InventoryLot(
                    lot_id="LOT-20261030-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 30),
                    expire_date=date(2026, 11, 20),
                    in_qty=900,
                    in_price=3000,
                    total_amount=2700000,
                    current_qty=900,
                    discarded_qty=0,
                ),
                InventoryLot(
                    lot_id="LOT-20261020-000001",
                    item_code="151",
                    kind_code="00",
                    auction_date=date(2026, 10, 20),
                    expire_date=date(2026, 10, 29),
                    in_qty=100,
                    in_price=2500,
                    total_amount=250000,
                    current_qty=0,
                    discarded_qty=20,
                    discarded_date=date(2026, 10, 30),
                ),
            ]
        )
        self.db.commit()

        # Valid expire_date update
        status, body = self._request(
            "PATCH",
            "/api/admin/lots/LOT-20261030-000001",
            token=self.admin_token,
            json_body={"expire_date": "2026-11-18"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["expire_date"], "2026-11-18")

        # expire_date earlier than auction_date -> 400
        status, body = self._request(
            "PATCH",
            "/api/admin/lots/LOT-20261030-000001",
            token=self.admin_token,
            json_body={"expire_date": "2026-10-29"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["detail"]["code"], "BAD_DATE")

        # Already discarded lot -> 400
        status, body = self._request(
            "PATCH",
            "/api/admin/lots/LOT-20261020-000001",
            token=self.admin_token,
            json_body={"expire_date": "2026-11-10"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["detail"]["code"], "BAD_DATE")

        # Missing lot -> 404
        status, body = self._request(
            "PATCH",
            "/api/admin/lots/LOT-99999999-000001",
            token=self.admin_token,
            json_body={"expire_date": "2026-11-10"},
        )
        self.assertEqual(status, 404)
        self.assertEqual(body["detail"]["code"], "NOT_FOUND")
