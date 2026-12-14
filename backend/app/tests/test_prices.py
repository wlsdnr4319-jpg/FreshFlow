import json
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import jwt
from sqlalchemy import select

from app.core import security
from app.models import AuctionPrice, Client, Product, Setting
from app.models.price_forecast import PriceForecast
from app.services import price_service, rtr_service
from app.tests import test_settings as fixtures

PRODUCTS = "/api/products"
HISTORY = "/api/admin/products/001/00/prices"
BASE_DATE = date(2026, 10, 30)


class PriceAPITest(fixtures.SettingsAPITest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with cls.sessions.begin() as db:
            for item, name, kind, category in (
                ("001", "Sweet potato", "Chestnut", "Roots"),
                ("002", "Literal%_", "Special", "Roots"),
                ("003", "Pear", "Early", "Fruit"),
            ):
                db.add(Product(item_code=item, kind_code="00", item_name=name, kind_name=kind,
                               category=category, unit="kg", shelf_days=10, market="Test", rank_code="01"))
            db.flush()
            db.add(PriceForecast(base_date=BASE_DATE, item_code="001", kind_code="00", pred_price=101,
                                 buffer_rate=Decimal("0"), use_model=1, volatile=0, model_version="test"))
            for item, day, price in (
                ("001", date(2026, 9, 30), 50),
                ("001", date(2026, 10, 1), 60),
                ("001", date(2026, 10, 24), 101),
                ("001", date(2026, 10, 28), 100),
                ("001", BASE_DATE, 101),
                ("001", date(2026, 10, 31), 10000),
                ("002", date(2026, 10, 1), 321),
                ("003", date(2026, 10, 31), 999),
            ):
                db.add(AuctionPrice(item_code=item, kind_code="00", price_date=day, price=price))

    def read_json(self, path, token):
        status, _, raw = self.http("GET", path, token=token)
        self.assertEqual(status, 200)
        return json.loads(raw)

    def test_product_search_and_response(self):
        token = self.admin_token()
        with self.sessions() as db:
            all_codes = list(db.scalars(select(Product.item_code).order_by(Product.item_code, Product.kind_code)))
        for query, ids in (
            ("", all_codes), ("?category=Roots", ["001", "002"]),
            ("?q=potato", ["001"]), ("?q=Chest", ["001"]), ("?category=Fruit&q=Chest", []),
            ("?category=Roots&q=Chest", ["001"]), ("?q=missing", []), ("?q=%25", ["002"]),
            ("?q=_", ["002"]),
        ):
            with self.subTest(query=query):
                rows = self.read_json(PRODUCTS + query, token)
                self.assertEqual([row["item_code"] for row in rows], ids)
                for row in rows:
                    self.assertEqual(row["kind_code"], "00")
                    self.assertEqual(set(row), {
                        "item_code", "kind_code", "item_name", "kind_name", "category", "unit", "shelf_days",
                    })

    def test_price_history_bounds_and_independent_averages(self):
        token = self.admin_token()
        for query, dates in (
            ("", ["2026-10-01", "2026-10-24", "2026-10-28", "2026-10-30"]),
            ("?from=2026-10-28&to=2026-11-03", ["2026-10-28", "2026-10-30"]),
            ("?from=2026-10-30", ["2026-10-30"]),
            ("?to=2026-10-01", ["2026-09-30", "2026-10-01"]),
            ("?from=2026-10-25&to=2026-10-26", []),
            ("?from=2026-11-01&to=2026-11-03", []),
        ):
            with self.subTest(query=query):
                data = self.read_json(HISTORY + query, token)
                self.assertEqual(data, {
                    "item_code": "001", "kind_code": "00", "market": "Test", "p7": 101, "p3": 101,
                    "prices": [{"price_date": day, "price": {
                        "2026-09-30": 50, "2026-10-01": 60, "2026-10-24": 101,
                        "2026-10-28": 100, "2026-10-30": 101,
                    }[day]} for day in dates],
                })
        with self.sessions() as db:
            p7, p3 = price_service.price_averages(db, "001", "00", BASE_DATE)
            self.assertEqual(p7, Decimal(302) / 3)
            self.assertEqual(p3, Decimal("100.5"))

    def test_price_fallback_and_future_only_product(self):
        token = self.admin_token()
        for item, p7 in (("002", 321), ("003", None)):
            data = self.read_json(HISTORY.replace("001", item), token)
            self.assertEqual((data["p7"], data["p3"]), (p7, None))

    def test_price_errors(self):
        token = self.admin_token()
        for path, status, code in (
            (HISTORY + "?from=2026-10-30&to=2026-10-29", 400, "BAD_DATE"),
            (HISTORY + "?from=invalid", 422, "VALIDATION_ERROR"),
            (HISTORY.replace("001", "998"), 404, "NOT_FOUND"),
        ):
            self.assert_http_error(self.http("GET", path, token=token), status, code)
        with self.sessions.begin() as db:
            db.delete(db.get(Setting, 1))
        self.assert_http_error(self.http("GET", HISTORY, token=token), 503, "SETTING_UNAVAILABLE")

    def test_price_permissions(self):
        admin, cookie = self.http_login(self.admin)
        user, _ = self.http_login(self.user)
        token = admin["access_token"]
        self.assertEqual(self.read_json(PRODUCTS, user["access_token"]), self.read_json(PRODUCTS, token))
        self.assert_http_error(self.http("GET", HISTORY, token=user["access_token"]), 403, "FORBIDDEN")
        with self.sessions.begin() as db:
            db.get(Client, self.client_id).active = 0
        self.assert_http_error(self.http("GET", PRODUCTS, token=user["access_token"]), 403, "ACCOUNT_INACTIVE")
        legacy = security.create_access_token({"sub": self.admin_id, "role": "admin"})
        claims = security.decode_access_token(token)
        expired_jwt = jwt.encode(
            {**claims, "iat": claims["iat"] - 7200, "exp": claims["exp"] - 7200},
            security.JWT_SECRET_KEY, algorithm="HS256",
        )
        for route in (PRODUCTS, HISTORY):
            for invalid in (None, legacy, expired_jwt):
                self.assert_http_error(self.http("GET", route, token=invalid), 401, "UNAUTHORIZED")
            with patch.object(rtr_service, "_utc_now", return_value=rtr_service._utc_now() + timedelta(hours=4)):
                self.assert_http_error(self.http("GET", route, token=token), 401, "UNAUTHORIZED")
        rtr_service.logout_session(self.sessions, cookie.value)
        for route in (PRODUCTS, HISTORY):
            self.assert_http_error(self.http("GET", route, token=token), 401, "UNAUTHORIZED")

    def test_price_openapi(self):
        spec = self.read_json("/openapi.json", None)
        paths = spec["paths"]
        products = paths[PRODUCTS]["get"]
        history = paths["/api/admin/products/{item_code}/{kind_code}/prices"]["get"]
        self.assertEqual({p["name"] for p in products["parameters"]}, {"category", "q"})
        self.assertEqual({p["name"] for p in history["parameters"]}, {"item_code", "kind_code", "from", "to"})
        for operation in (products, history):
            self.assertTrue(operation["security"])
        response = history["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
        fields = spec["components"]["schemas"][response.rsplit("/", 1)[-1]]["properties"]
        for field in ("p7", "p3"):
            self.assertEqual({option["type"] for option in fields[field]["anyOf"]}, {"integer", "null"})
