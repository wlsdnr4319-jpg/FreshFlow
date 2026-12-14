import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.models import Account, AuctionPrice, AuthSession, RefreshToken, Client, CustomerOrder, DailySales, OrderLine, InventoryLot, PriceContract, PriceContractLine, Product, Setting
from app.models.price_forecast import PriceForecast
from app.schemas.setting import BaseDateChange
from app.schemas.user import LoginRequest
from app.tests import test_clients as http_fixture
from app.services import price_contract_service as service
from app.services.setting_service import stage_base_date_change
from app.tests import test_price_contract_calculation as fixtures

BASE = date(2026, 10, 30)
START = date(2026, 11, 2)
END = date(2026, 11, 15)
KEY = ("T_001", "00")
NAME = fixtures.TEST_NAME
DRAFT = "\ucd08\uc548"
CONFIRMED = "\ud655\uc815"


@unittest.skipUnless(os.getenv("FRESHFLOW_CONTRACT_MYSQL_TEST") == "1", "isolated MySQL not requested")
class RenewalDraftTest(fixtures.IsolatedContractMySQL, unittest.TestCase):
    http = http_fixture.ClientAPITest.http
    http_login = http_fixture.ClientAPITest.http_login
    refresh_cookie = http_fixture.ClientAPITest.refresh_cookie
    assert_http_error = http_fixture.ClientAPITest.assert_http_error
    password = "isolated-base-date-http-fixture"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with cls.test_engine.begin() as conn:
            for model in (Setting, InventoryLot, DailySales, PriceForecast, PriceContractLine, AuthSession, RefreshToken,
                          CustomerOrder, OrderLine):
                model.__table__.create(conn)
        cls.sessions = sessionmaker(cls.test_engine, autoflush=False)
        with cls.sessions.begin() as db:
            db.add(Setting(id=1, base_date=BASE, contract_start=date(2023, 11, 6)))
            for code in ("T_001", "T_002", "T_003"):
                db.add(Client(client_id=code, name=NAME, manager=NAME, phone="0", address=NAME,
                              active=int(code != "T_003"), created_date=BASE,
                              margin_adj=Decimal(".03") if code == "T_002" else Decimal(0)))
            db.add(Product(item_code=KEY[0], kind_code=KEY[1], item_name=NAME, kind_name=NAME,
                           category="Test", unit="kg", shelf_days=7, market="Test", rank_code="01"))
            db.flush()
            db.add(Account(account_id="T_ADMIN", login_id="t_admin", name=NAME, role="admin",
                           password_hash=hash_password(cls.password)))
            db.add(Account(account_id="T_DATE_US", login_id="t_date_user", name=NAME, role="user",
                           client_id="T_001", password_hash=hash_password(cls.password)))
    def setUp(self):
        with self.sessions.begin() as db:
            for model in (PriceContractLine, PriceContract, PriceForecast, AuctionPrice, DailySales, InventoryLot):
                db.execute(delete(model))
            db.get(Setting, 1).base_date = BASE-timedelta(days=1)

    def stage(self, db, day):
        stage_base_date_change(db, BaseDateChange(base_date=day))
        return service.stage_renewal_drafts(db, db.get(Setting, 1))

    def generate(self, day):
        with self.sessions.begin() as db:
            return self.stage(db, day)

    def test_four_days_out_and_three_days_on_same_date(self):
        self.assertEqual(self.generate(BASE-timedelta(days=1)),0)
        with self.sessions.begin() as db:
            db.get(Setting, 1).base_date = BASE
        self.assertEqual(self.generate(BASE),2)
        self.assertEqual(self.generate(BASE),0)
        with self.sessions() as db:
            rows = db.scalars(select(PriceContract).order_by(PriceContract.client_id)).all()
            self.assertEqual([row.client_id for row in rows],["T_001","T_002"])
            for row in rows:
                self.assertEqual((row.start_date,row.end_date,row.status,row.confirmed_by,row.confirmed_at),
                                 (START,END,DRAFT,None,None))
                self.assertEqual(row.contract_id, f"CT-20261102-{row.client_id}")

    def test_two_or_one_day_catchup(self):
        for offset in (1,2):
            with self.subTest(offset=offset):
                with self.sessions.begin() as db:
                    db.execute(delete(PriceContract))
                    db.get(Setting,1).base_date = BASE
                self.assertEqual(self.generate(BASE+timedelta(days=offset)),2)

    def test_jump_does_not_backfill_or_truncate(self):
        self.assertEqual(self.generate(date(2026,11,27)),2)
        with self.sessions() as db:
            periods = set(db.execute(select(PriceContract.start_date,PriceContract.end_date)).all())
            self.assertEqual(periods,{(date(2026,11,30),date(2026,12,13))})
        self.assertEqual(self.generate(date(2026,12,10)),0)

    def test_matching_confirmed_preserved_and_partially_missing_created(self):
        with self.sessions.begin() as db:
            db.add(PriceContract(contract_id="T_EXIST",client_id="T_001",start_date=START,end_date=END,
                                 status=CONFIRMED,confirmed_by="T_ADMIN",confirmed_at=datetime(2026,10,30,9)))
            db.flush()
            db.add(PriceContractLine(contract_id="T_EXIST",item_code=KEY[0],kind_code=KEY[1],valid_from=START,
                                     recent_price=1000,pred_price=None,base_cost=1000,suggested_price=1300,
                                     unit_price=1400,is_active=1,reason="fixture"))
        self.assertEqual(self.generate(BASE),1)
        self.assertEqual(self.generate(BASE),0)
        with self.sessions() as db:
            old = db.get(PriceContract,"T_EXIST")
            self.assertEqual((old.status,old.confirmed_by,old.confirmed_at),(CONFIRMED,"T_ADMIN",datetime(2026,10,30,9)))
            line = db.get(PriceContractLine,("T_EXIST",*KEY,START))
            self.assertEqual((line.unit_price,line.suggested_price,line.reason),(1400,1300,"fixture"))

    def test_overlap_rejected_at_inclusive_boundary(self):
        with self.sessions.begin() as db:
            db.add(PriceContract(contract_id="T_OVERLAP",client_id="T_002",start_date=END,end_date=END,status=DRAFT))
        with self.assertRaises(HTTPException) as err:
            self.generate(BASE)
        self.assertEqual((err.exception.status_code,err.exception.detail["code"]),(409,"CONTRACT_OVERLAP"))
        with self.sessions() as db:
            self.assertEqual(db.scalars(select(PriceContract.contract_id)).all(),["T_OVERLAP"])

    def forecast_and_price(self, day, *, forecast=True):
        with self.sessions.begin() as db:
            db.add(AuctionPrice(item_code=KEY[0],kind_code=KEY[1],price_date=day,price=2000))
            if forecast:
                db.add(PriceForecast(base_date=day,item_code=KEY[0],kind_code=KEY[1],pred_price=2400,
                                     buffer_rate=Decimal(0),use_model=1,volatile=1,model_version="test"))

    def test_target_date_prices_margins_and_future_rows(self):
        self.forecast_and_price(BASE)
        self.forecast_and_price(BASE+timedelta(days=1))
        with self.sessions.begin() as db:
            db.get(AuctionPrice,(*KEY,BASE+timedelta(days=1))).price = 9000
        self.assertEqual(self.generate(BASE),2)
        with self.sessions() as db:
            rows = db.scalars(select(PriceContractLine).order_by(PriceContractLine.contract_id)).all()
            self.assertEqual([(r.valid_from,r.recent_price,r.pred_price,r.base_cost,r.suggested_price,r.unit_price,r.volatile)
                              for r in rows],[(START,2000,2400,2200,2750,2750,1),(START,2000,2400,2200,2820,2820,1)])

    def test_expired_and_future_stock_do_not_make_sellable(self):
        self.forecast_and_price(BASE-timedelta(days=8),forecast=False)
        with self.sessions.begin() as db:
            for name,arrival,expiry in (("T_EXPIRED",BASE-timedelta(days=8),BASE-timedelta(days=1)),
                                        ("T_FUTURE",BASE+timedelta(days=1),BASE+timedelta(days=7))):
                db.add(InventoryLot(lot_id=name,item_code=KEY[0],kind_code=KEY[1],auction_date=arrival,
                                    expire_date=expiry,in_qty=9,in_price=100,total_amount=900,current_qty=9))
        self.assertEqual(self.generate(BASE),2)
        with self.sessions() as db:
            self.assertEqual(db.get(InventoryLot,"T_EXPIRED").current_qty,0)
            self.assertEqual(db.get(InventoryLot,"T_FUTURE").current_qty,9)
            self.assertEqual(db.scalar(select(func.count()).select_from(PriceContractLine)),0)

    def test_prior_forecast_not_used_and_failure_after_first_draft_rolls_back(self):
        self.forecast_and_price(BASE-timedelta(days=1))
        with self.assertRaises(service.RecommendationError) as err:
            self.generate(BASE)
        self.assertEqual(err.exception.code,"FORECAST_NOT_FOUND")

        self.forecast_and_price(BASE)
        original = service.add_draft_contract_lines

        def fail_second(db, contract, setting, client):
            if client.client_id == "T_002":
                self.assertEqual(db.scalar(select(func.count()).select_from(PriceContractLine)),1)
                db.delete(db.get(PriceForecast,(BASE,*KEY)))
                db.flush()
            original(db,contract,setting,client)

        with patch.object(service,"add_draft_contract_lines",side_effect=fail_second):
            with self.assertRaises(service.RecommendationError) as err:
                self.generate(BASE)
        self.assertEqual(err.exception.code,"FORECAST_NOT_FOUND")
        with self.sessions() as db:
            self.assertEqual(db.get(Setting,1).base_date,BASE-timedelta(days=1))
            self.assertEqual(db.scalar(select(func.count()).select_from(PriceContract)),0)
            self.assertEqual(db.scalar(select(func.count()).select_from(PriceContractLine)),0)
            self.assertIsNotNone(db.get(PriceForecast,(BASE,*KEY)))

    def test_independent_connections_do_not_create_duplicates(self):
        barrier = Barrier(2,timeout=10)

        def generate(_):
            with self.test_engine.connect() as conn:
                connection_id = conn.exec_driver_sql("SELECT CONNECTION_ID()").scalar_one()
                conn.rollback()
                barrier.wait()
                with sessionmaker(conn,autoflush=False).begin() as db:
                    count = self.stage(db,BASE)
                return connection_id,count

        with ThreadPoolExecutor(2) as pool:
            a,b = pool.map(generate,(1,2))
        self.assertNotEqual(a[0],b[0])
        self.assertEqual({a[1],b[1]},{0,2})
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(PriceContract)),2)


    def put_base_date(self, body, token=None):
        return self.http("PUT", "/api/admin/settings/base-date", body=body, token=token)

    def login_token(self, login_id):
        return self.http_login(LoginRequest(login_id=login_id, password=self.password))[0]["access_token"]

    def seed_expired_lot(self):
        with self.sessions.begin() as db:
            db.add(InventoryLot(lot_id="T_HTTP_LOT", item_code=KEY[0], kind_code=KEY[1],
                                auction_date=BASE-timedelta(days=2), expire_date=BASE-timedelta(days=1),
                                in_qty=9, in_price=100, total_amount=900, current_qty=9))

    def test_api15_combines_discard_drafts_and_replay(self):
        self.forecast_and_price(BASE)
        self.seed_expired_lot()
        token = self.login_token("t_admin")
        body = {"base_date": BASE.isoformat()}
        status, _, raw = self.put_base_date(body, token)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw),{"base_date":BASE.isoformat(),"drafts_created":2,
                                          "lots_discarded":1,"discarded_qty":9})
        with self.sessions() as db:
            self.assertEqual(db.get(Setting,1).base_date,BASE)
            self.assertEqual(db.get(InventoryLot,"T_HTTP_LOT").current_qty,0)
            self.assertEqual(db.get(DailySales,(*KEY,BASE)).discarded_qty,9)
            self.assertEqual(db.scalar(select(func.count()).select_from(PriceContractLine)),2)
        status, _, raw = self.put_base_date(body, token)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw),{"base_date":BASE.isoformat(),"drafts_created":0,
                                          "lots_discarded":0,"discarded_qty":0})

    def test_api15_rollback_on_forecast_failure_after_first_draft(self):
        self.forecast_and_price(BASE)
        self.seed_expired_lot()
        token = self.login_token("t_admin")
        original = service.add_draft_contract_lines

        def fail_second(db, contract, setting, client):
            if client.client_id == "T_002":
                self.assertEqual(db.scalar(select(func.count()).select_from(PriceContractLine)),1)
                self.assertEqual(db.get(DailySales,(*KEY,BASE)).discarded_qty,9)
                raise service.RecommendationError("FORECAST_NOT_FOUND",KEY)
            original(db,contract,setting,client)

        with patch.object(service,"add_draft_contract_lines",side_effect=fail_second):
            self.assert_http_error(self.put_base_date({"base_date":BASE.isoformat()},token),
                                   503,"CONTRACT_RECOMMENDATION_UNAVAILABLE")
        with self.sessions() as db:
            self.assertEqual(db.get(Setting,1).base_date,BASE-timedelta(days=1))
            lot=db.get(InventoryLot,"T_HTTP_LOT")
            self.assertEqual((lot.current_qty,lot.discarded_qty,lot.discarded_date),(9,0,None))
            self.assertIsNone(db.get(DailySales,(*KEY,BASE)))
            self.assertEqual(db.scalar(select(func.count()).select_from(PriceContract)),0)
            self.assertEqual(db.scalar(select(func.count()).select_from(PriceContractLine)),0)

    def test_api15_permissions_validation_and_overlap(self):
        token = self.login_token("t_admin")
        body = {"base_date":BASE.isoformat()}
        self.assert_http_error(self.put_base_date(body),401,"UNAUTHORIZED")
        self.assert_http_error(self.put_base_date(body,self.login_token("t_date_user")),403,"FORBIDDEN")
        for day in ("2026-10-28","2026-12-11"):
            self.assert_http_error(self.put_base_date({"base_date":day},token),400,"BAD_DATE")
        self.assert_http_error(self.put_base_date({"base_date":"invalid"},token),422,"VALIDATION_ERROR")
        with self.sessions.begin() as db:
            db.add(PriceContract(contract_id="T_HTTP_OVERLAP",client_id="T_001",start_date=END,end_date=END,status=DRAFT))
        self.assert_http_error(self.put_base_date(body,token),409,"CONTRACT_OVERLAP")
        with self.sessions() as db:
            self.assertEqual(db.get(Setting,1).base_date,BASE-timedelta(days=1))
