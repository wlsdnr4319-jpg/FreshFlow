import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from datetime import date, timedelta
from decimal import Decimal as D
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import engine
from app.models import Account, AuctionPrice, Client, CustomerOrder, InventoryLot, OrderLine, PriceContract, PriceContractLine, Product, Setting
from app.schemas.client import ClientCreate
from app.services import client_service, price_contract_service as service

BASE = date(2026, 10, 30)
TEST_NAME = "\ud14c\uc2a4\ud2b8"


class PriceCalculationTest(unittest.TestCase):
    def calculate(self, **values):
        return service.calculate_recommended_price(**{
            "p7": D(2000), "pred_price": 2000, "buffer_rate": D(0), "use_model": 1,
            "volatile": 0, "base_margin": D(".25"), "margin_adj": D(0), "min_margin": D(".10"),
            **values,
        })

    def test_documented_examples(self):
        for p7, pred, expected in ((2000, 2000, 2500), (2000, 2400, 2750),
                                  (2000, 3000, 3300), (2400, 1500, 2640)):
            with self.subTest(p7=p7, pred=pred):
                result = self.calculate(p7=D(p7), pred_price=pred)
                self.assertEqual((result.suggested_price, result.unit_price), (expected, expected))

    def test_buffer_only_on_p2_and_adjusted_margin(self):
        result = self.calculate(p7=D(3000), pred_price=3100, buffer_rate=D(".05"), margin_adj=D(".03"))
        self.assertEqual((result.raw_base_cost, result.average_option, result.floor_option),
                         (D(3050), D("4003.20"), D(3410)))
        self.assertEqual(result.suggested_price, 4000)

    def test_baseline_keeps_buffer_and_volatility(self):
        result = self.calculate(pred_price=5000, use_model=0, volatile=1, buffer_rate=D(".30"))
        self.assertEqual((result.p2, result.pred_price, result.buffer_rate, result.volatile),
                         (D(2000), None, D(".30"), 1))
        self.assertEqual(result.suggested_price, 2880)

    def test_rounding_at_response_boundary(self):
        result = self.calculate(p7=D("1004.5"), pred_price=1005, base_margin=D(0), min_margin=D(0))
        self.assertEqual((result.recent_price, result.raw_base_cost, result.base_cost,
                          result.floor_option, result.suggested_price), (1005, D("1004.75"), 1005, D(1005), 1010))
        below = self.calculate(p7=D("1004.49999"), pred_price=1004, base_margin=D(0), min_margin=D(0))
        self.assertEqual((below.p7, below.suggested_price), (D("1004.49999"), 1000))

    def test_invalid_data(self):
        for values in (
            {"p7": D(0)}, {"p7": D(-1)}, {"p7": D("NaN")}, {"p7": D("Infinity")},
            {"p7": D(2_147_483_647), "pred_price": 2_147_483_647},
            {"p7": D(1), "pred_price": 1}, {"pred_price": 0}, {"pred_price": -1},
            {"pred_price": 2_147_483_648}, {"volatile": 2}, {"use_model": True},
            {"buffer_rate": D("1.01")}, {"buffer_rate": D("-.01")}, {"buffer_rate": D("NaN")},
            {"min_margin": D("-Infinity")}, {"base_margin": 0.25},
        ):
            with self.subTest(values=values), self.assertRaises(service.RecommendationError):
                self.calculate(**values)


class IsolatedContractMySQL:
    @classmethod
    def setUpClass(cls):
        url = engine.url
        if url.database != "produce_dev" or url.host not in ("localhost", "127.0.0.1", "::1", None):
            raise RuntimeError("Expected local MySQL connection settings")
        schema = f"produce_dev_contract_test_{uuid4().hex[:12]}"
        admin = create_engine(url.set(database=None), hide_parameters=True)
        with admin.begin() as conn:
            conn.exec_driver_sql(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        admin.dispose()
        cls.test_engine = create_engine(url.set(database=schema), hide_parameters=True)
        cls.addClassCleanup(cls.test_engine.dispose)
        with cls.test_engine.begin() as conn:
            if conn.exec_driver_sql("SELECT DATABASE()").scalar_one() != schema:
                raise RuntimeError("Unexpected test database")
            for model in (Client, Account, PriceContract, Product, AuctionPrice):
                model.__table__.create(conn)
        print(f"Isolated MySQL schema: {schema}")

@unittest.skipUnless(os.environ.get("FRESHFLOW_CONTRACT_MYSQL_TEST") == "1", "isolated MySQL not requested")
class PriceRecommendationMySQLTest(IsolatedContractMySQL, unittest.TestCase):
    def assert_code(self, code, action, *args):
        with self.assertRaises(service.RecommendationError) as caught:
            action(*args)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_contract_header_regression(self):
        with Session(self.test_engine) as db:
            client = Client(client_id="T_CL-010", name=TEST_NAME, manager=TEST_NAME, phone="0", address="Test",
                            active=1, created_date=BASE)
            db.add(client)
            db.flush()
            anchor = date(2026, 10, 26)
            self.assertEqual(service.current_contract_period(anchor, BASE), (anchor, date(2026, 11, 8)))
            header = service.add_initial_contract(db, client, anchor)
            db.flush()
            self.assertEqual((header.client_id, header.start_date, header.end_date),
                             (client.client_id, BASE, date(2026, 11, 8)))

    def test_sellability_forecast_dependencies_and_recommendations(self):
        from app.models.price_forecast import PriceForecast

        with Session(self.test_engine) as db:
            self.assert_code("INVENTORY_TABLE_UNAVAILABLE", service.sellable_product_keys, db, BASE)
            self.assert_code("FORECAST_TABLE_UNAVAILABLE", service.get_price_forecast, db, BASE, "T_001", "00")
        with self.test_engine.begin() as conn:
            InventoryLot.__table__.create(conn)
            PriceForecast.__table__.create(conn)
            CustomerOrder.__table__.create(conn)
            OrderLine.__table__.create(conn)
        setting = Setting(base_date=BASE, base_margin=D(".25"), min_margin=D(".10"))
        client = Client(margin_adj=D(".03"))
        with Session(self.test_engine) as db:
            for item in range(1, 10):
                db.add(Product(item_code=f"T_{item:03d}", kind_code="00", item_name=TEST_NAME, kind_name=TEST_NAME,
                               category="Test", unit="kg", shelf_days=7, market="Test", rank_code="01"))
            db.flush()
            for n, item, day, expiry, qty in (
                (1, "T_001", BASE, BASE, 1), (2, "T_001", BASE, BASE, 1),
                (3, "T_003", BASE, BASE, 1), (4, "T_004", BASE - timedelta(days=3), BASE - timedelta(days=1), 1),
                (5, "T_005", BASE, BASE, 0), (6, "T_006", BASE + timedelta(days=1), BASE + timedelta(days=2), 1),
                (7, "T_007", BASE, BASE, 1),
            ):
                db.add(InventoryLot(lot_id=f"T_LOT-{n}", item_code=item, kind_code="00", auction_date=day,
                                    expire_date=expiry, in_qty=1, current_qty=qty, in_price=100, total_amount=100))
            for item, delta in (("T_001", -8), ("T_002", -6), ("T_003", 0), ("T_008", 1), ("T_009", -7)):
                db.add(AuctionPrice(item_code=item, kind_code="00", price_date=BASE+timedelta(days=delta), price=2000))
            for item, delta, use in (("T_001", 0, 0), ("T_002", -1, 1), ("T_002", 1, 1), ("T_003", 0, 1)):
                db.add(PriceForecast(base_date=BASE+timedelta(days=delta), item_code=item, kind_code="00",
                                     pred_price=2400, buffer_rate=D(".30"), use_model=use, volatile=1,
                                     model_version="test"))
            db.commit()
            self.assertEqual(service.sellable_product_keys(db, BASE),
                             [("T_001","00"), ("T_002","00"), ("T_003","00"), ("T_007","00")])
            self.assert_code("AUCTION_PRICE_NOT_FOUND", service.recommend_product, db, setting, client, "T_007", "00")
            error = self.assert_code("FORECAST_NOT_FOUND", service.recommend_client_products, db, setting, client)
            self.assertEqual(error.product_key, ("T_002", "00"))
            db.add(PriceForecast(base_date=BASE, item_code="T_002", kind_code="00", pred_price=2400,
                                 buffer_rate=D(0), use_model=1, volatile=0, model_version="test"))
            db.commit()
            rows = service.recommend_client_products(db, setting, client)
            self.assertEqual([row.item_code for row in rows], ["T_001", "T_002", "T_003"])
            self.assertEqual([(row.price.p7, row.price.pred_price, row.price.buffer_rate) for row in rows],
                             [(D(2000), None, D(".30")), (D(2000), 2400, D(0)), (D(2000), 2400, D(".30"))])
            self.assertEqual(db.scalar(select(func.count()).select_from(PriceContract)), 0)


@unittest.skipUnless(os.environ.get("FRESHFLOW_CONTRACT_MYSQL_TEST") == "1", "isolated MySQL not requested")
class InitialDraftMySQLTest(IsolatedContractMySQL, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app.models.price_forecast import PriceForecast

        super().setUpClass()
        with cls.test_engine.begin() as conn:
            for model in (Setting, InventoryLot, PriceForecast, PriceContractLine, CustomerOrder, OrderLine):
                model.__table__.create(conn)
        cls.sessions = sessionmaker(cls.test_engine, autoflush=False)
        with cls.sessions.begin() as db:
            db.add(Setting(id=1, base_date=BASE, contract_start=date(2023, 11, 6)))
            for key in ("T_001", "T_002", "T_003", "T_004"):
                db.add(Product(item_code=key, kind_code="00", item_name=TEST_NAME, kind_name=TEST_NAME,
                               category="Test", unit="kg", shelf_days=7, market="Test", rank_code="01"))
            db.flush()
            for key, delta in (("T_001", 0), ("T_002", -8), ("T_004", -8)):
                db.add(AuctionPrice(item_code=key, kind_code="00", price_date=BASE + timedelta(days=delta), price=2000))
            for key in ("T_002", "T_002", "T_003"):
                db.add(InventoryLot(lot_id="T_" + uuid4().hex[:12], item_code=key, kind_code="00",
                                    auction_date=BASE, expire_date=BASE, in_qty=1, current_qty=1,
                                    in_price=100, total_amount=100))
            for key, use in (("T_001", 1), ("T_002", 0)):
                db.add(PriceForecast(base_date=BASE, item_code=key, kind_code="00", pred_price=2400,
                                     buffer_rate=D(".10"), use_model=use, volatile=1, model_version="test"))

    def request(self, login_id=None):
        return ClientCreate(name=TEST_NAME, manager=TEST_NAME, phone="0", address=TEST_NAME,
                            login_id=login_id or "t_" + uuid4().hex[:12],
                            password="isolated-contract-fixture", margin_adj=D(".03"))

    def counts(self):
        with self.sessions() as db:
            return tuple(db.scalar(select(func.count()).select_from(model))
                         for model in (Client, Account, PriceContract, PriceContractLine, CustomerOrder))

    def assert_registration_error(self, request, status, code):
        with self.assertRaises(HTTPException) as caught:
            client_service.create_client(self.sessions, request)
        self.assertEqual((caught.exception.status_code, caught.exception.detail["code"]), (status, code))

    def test_initial_draft_values_and_previous_rows(self):
        first = client_service.create_client(self.sessions, self.request())
        order_id = "T_" + uuid4().hex[:12]
        with self.sessions.begin() as db:
            db.add(CustomerOrder(order_id=order_id, client_id=first.client_id,
                                 contract_id=first.contract_id, order_date=BASE, status="\uc811\uc218"))
        before = self.counts()
        request = self.request()
        result = client_service.create_client(self.sessions, request)
        with self.sessions() as db:
            header = db.get(PriceContract, result.contract_id)
            account = db.scalar(select(Account).where(Account.login_id == request.login_id))
            self.assertEqual(account.client_id, result.client_id)
            self.assertEqual((header.start_date, header.end_date), (BASE, date(2026, 11, 1)))
            self.assertEqual((header.status, header.confirmed_by, header.confirmed_at), ("\ucd08\uc548", None, None))
            def lines(contract_id):
                rows = db.scalars(select(PriceContractLine).where(
                    PriceContractLine.contract_id == contract_id,
                ).order_by(PriceContractLine.item_code))
                return [(r.item_code, r.kind_code, r.valid_from, r.recent_price, r.pred_price, r.buffer_rate,
                         r.base_cost, r.suggested_price, r.unit_price, r.volatile, r.is_active, r.reason,
                         r.changed_by) for r in rows]
            expected = [
                ("T_001", "00", BASE, 2000, 2400, D(".10"), 2200, 2970, 2970, 1, 1, None, None),
                ("T_002", "00", BASE, 2000, None, D(".10"), 2000, 2690, 2690, 1, 1, None, None),
            ]
            self.assertEqual(lines(result.contract_id), expected)
            self.assertEqual(lines(first.contract_id), expected)
            order = db.get(CustomerOrder, order_id)
            self.assertEqual((order.client_id, order.contract_id, order.order_date, order.status),
                             (first.client_id, first.contract_id, BASE, "\uc811\uc218"))
            self.assertEqual(db.get(PriceContract, first.contract_id).status, "\ucd08\uc548")
        self.assertEqual(self.counts(), tuple(n + d for n, d in zip(before, (1, 1, 1, 2, 0))))

    def test_empty_draft_and_forecast_absence(self):
        def set_day(day):
            with self.sessions.begin() as db:
                db.get(Setting, 1).base_date = day
        before = self.counts()
        try:
            set_day(BASE + timedelta(days=1))
            self.assert_registration_error(self.request(), 503, "CONTRACT_RECOMMENDATION_UNAVAILABLE")
            self.assertEqual(self.counts(), before)
            set_day(BASE + timedelta(days=8))
            created = client_service.create_client(self.sessions, self.request())
            with self.sessions() as db:
                self.assertEqual(db.scalar(select(func.count()).select_from(PriceContractLine)
                    .where(PriceContractLine.contract_id == created.contract_id)), 0)
        finally:
            set_day(BASE)

    def test_rollbacks_after_flushed_line_and_integrity_failure(self):
        before = self.counts()
        original = client_service.add_draft_contract_lines
        def fail_after_flush(db, contract, setting, client):
            original(db, contract, setting, client)
            db.flush()
            raise SQLAlchemyError("injected isolated failure")
        def violate_key(db, contract, setting, client):
            original(db, contract, setting, client)
            db.flush()
            original(db, contract, setting, client)
        for fail in (fail_after_flush, violate_key):
            with self.subTest(failure=fail.__name__), patch.object(
                client_service, "add_draft_contract_lines", side_effect=fail,
            ):
                self.assert_registration_error(self.request(), 500, "CLIENT_WRITE_FAILED")
                self.assertEqual(self.counts(), before)

    def test_registration_with_missing_tables(self):
        from app.models.price_forecast import PriceForecast
        before = self.counts()
        for model in (InventoryLot, PriceForecast):
            with self.test_engine.begin() as db:
                db.exec_driver_sql(f"RENAME TABLE `{model.__tablename__}` TO `hidden_{model.__tablename__}`")
            try:
                self.assert_registration_error(self.request(), 503, "CONTRACT_RECOMMENDATION_UNAVAILABLE")
                self.assertEqual(self.counts(), before)
            finally:
                with self.test_engine.begin() as db:
                    db.exec_driver_sql(f"RENAME TABLE `hidden_{model.__tablename__}` TO `{model.__tablename__}`")

    def test_concurrent_registrations_and_duplicate_login(self):
        before = self.counts()
        for duplicate in (False, True):
            barrier = Barrier(2, timeout=10)
            requests = [self.request(), self.request()]
            if duplicate:
                requests[1] = requests[0]

            def register(request):
                with self.test_engine.connect() as conn:
                    connection_id = conn.exec_driver_sql("SELECT CONNECTION_ID()").scalar_one()
                    conn.rollback()
                    barrier.wait()
                    try:
                        return connection_id, client_service.create_client(sessionmaker(conn, autoflush=False), request)
                    except HTTPException as exc:
                        return connection_id, (exc.status_code, exc.detail["code"])

            with ThreadPoolExecutor(2) as workers:
                first, second = list(workers.map(register, requests))
            self.assertNotEqual(first[0], second[0])
            if duplicate:
                self.assertEqual([value for _, value in (first, second) if isinstance(value, tuple)],
                                 [(409, "LOGIN_ID_EXISTS")])
                self.assert_registration_error(requests[0], 409, "LOGIN_ID_EXISTS")
            else:
                self.assertNotEqual(first[1].client_id, second[1].client_id)
        self.assertEqual(self.counts(), tuple(n + d for n, d in zip(before, (3, 3, 3, 6, 0))))
