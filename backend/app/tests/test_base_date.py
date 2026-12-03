import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import sessionmaker

from app.models import DailySales, InventoryLot, Product, Setting
from app.schemas.setting import BaseDateChange
from app.services.setting_service import stage_base_date_change
from app.tests import test_price_contract_calculation as fixtures

START = date(2026, 10, 30)
NEXT = date(2026, 10, 31)


class BaseDateRequestTest(unittest.TestCase):
    def test_date_request_validation(self):
        self.assertEqual(BaseDateChange(base_date="2026-10-30").base_date, START)
        for body in ({}, {"base_date": None}, {"base_date": "2026-02-30"},
                     {"base_date": "2026-10-30", "safety_rate": ".2"}):
            with self.subTest(body=body), self.assertRaises(ValidationError):
                BaseDateChange(**body)


@unittest.skipUnless(os.getenv("FRESHFLOW_CONTRACT_MYSQL_TEST") == "1", "isolated MySQL not requested")
class BaseDateDiscardTest(fixtures.IsolatedContractMySQL, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with cls.test_engine.begin() as conn:
            for model in (Setting, InventoryLot, DailySales):
                model.__table__.create(conn)
        cls.sessions = sessionmaker(cls.test_engine, autoflush=False)
        with cls.sessions.begin() as db:
            db.add(Setting(id=1, base_date=START, contract_start=date(2023, 11, 6)))
            db.add_all(Product(item_code=key, kind_code="00", item_name=fixtures.TEST_NAME,
                               kind_name=fixtures.TEST_NAME, category="Test", unit="kg",
                               shelf_days=7, market="Test", rank_code="01")
                       for key in ("T_001", "T_002", "T_003"))

    def setUp(self):
        with self.sessions.begin() as db:
            db.execute(delete(DailySales))
            db.execute(delete(InventoryLot))
            db.get(Setting, 1).base_date = START

    def lot(self, db, label, *, key="T_001", arrival=START, expires=START, qty=7,
            discarded=0, discarded_on=None):
        db.add(InventoryLot(lot_id=f"T_{label}", item_code=key, kind_code="00", auction_date=arrival,
                            expire_date=expires, in_qty=max(1, qty + discarded), in_price=100,
                            total_amount=max(1, qty + discarded) * 100, current_qty=qty,
                            discarded_qty=discarded, discarded_date=discarded_on))

    def advance(self, day):
        with self.sessions.begin() as db:
            return stage_base_date_change(db, BaseDateChange(base_date=day))

    def test_forward_date_and_demo_end(self):
        self.assertEqual(self.advance(NEXT).base_date, NEXT)
        self.assertEqual(self.advance(date(2026, 12, 10)).base_date, date(2026, 12, 10))
        for day in (START, date(2026, 12, 11)):
            with self.subTest(day=day), self.assertRaises(HTTPException) as error:
                self.advance(day)
            self.assertEqual((error.exception.status_code, error.exception.detail["code"]), (400, "BAD_DATE"))
        with self.sessions() as db:
            self.assertEqual(db.get(Setting, 1).base_date, date(2026, 12, 10))

    def test_expiry_boundary_aggregation_stock_and_retry(self):
        with self.sessions.begin() as db:
            self.lot(db, "due", qty=7)
            self.lot(db, "due2", qty=4)
            self.lot(db, "valid", arrival=NEXT, expires=NEXT, qty=11)
            self.lot(db, "zero", qty=0)
            # This deliberately malformed lot isolates the explicit arrival guard.
            self.lot(db, "future", arrival=NEXT+timedelta(days=1), expires=START, qty=5)
            self.lot(db, "second", key="T_002", qty=3)
            self.lot(db, "past", key="T_002", arrival=START-timedelta(days=2),
                     expires=START-timedelta(days=1), qty=0, discarded=9,
                     discarded_on=START-timedelta(days=1))
            db.add(DailySales(item_code="T_001", kind_code="00", sales_date=NEXT,
                              sold_qty=2, sales_amount=900, discarded_qty=6, end_stock_qty=100))
            db.add(DailySales(item_code="T_003", kind_code="00", sales_date=NEXT,
                              sold_qty=1, sales_amount=55, discarded_qty=0, end_stock_qty=20))

        same_day = self.advance(START)
        self.assertEqual((same_day.lots_discarded,same_day.discarded_qty), (0,0))
        result = self.advance(NEXT)
        self.assertEqual((result.lots_discarded,result.discarded_qty), (3,14))
        retry = self.advance(NEXT)
        self.assertEqual((retry.lots_discarded,retry.discarded_qty),(0,0))
        with self.sessions() as db:
            due = db.get(InventoryLot,"T_due")
            self.assertEqual((due.current_qty,due.discarded_qty,due.discarded_date),(0,7,NEXT))
            for label, qty in (("valid",11),("zero",0),("future",5)):
                row = db.get(InventoryLot,f"T_{label}")
                self.assertEqual((row.current_qty,row.discarded_qty,row.discarded_date),(qty,0,None))
            past = db.get(InventoryLot,"T_past")
            self.assertEqual((past.discarded_qty,past.discarded_date),(9,START-timedelta(days=1)))
            for key, expected in (("T_001",(2,900,17,11)),("T_002",(0,0,3,0)),("T_003",(1,55,0,20))):
                daily = db.get(DailySales,(key,"00",NEXT))
                self.assertEqual((daily.sold_qty,daily.sales_amount,daily.discarded_qty,daily.end_stock_qty),expected)

    def test_jump_records_only_target_day(self):
        target = NEXT+timedelta(days=5)
        with self.sessions.begin() as db:
            self.lot(db,"jump")
        result = self.advance(target)
        self.assertEqual((result.base_date,result.discarded_qty),(target,7))
        with self.sessions() as db:
            self.assertEqual(db.get(InventoryLot,"T_jump").discarded_date,target)
            self.assertEqual(db.scalars(select(DailySales.sales_date)).all(),[target])

    def test_caller_rollback_after_flush(self):
        with self.sessions.begin() as db:
            self.lot(db,"rollback")
        with self.assertRaisesRegex(RuntimeError,"stage failed"):
            with self.sessions.begin() as db:
                stage_base_date_change(db, BaseDateChange(base_date=NEXT))
                db.flush()
                self.assertEqual(db.get(InventoryLot,"T_rollback").current_qty,0)
                self.assertEqual(db.get(DailySales,("T_001","00",NEXT)).discarded_qty,7)
                raise RuntimeError("stage failed")
        with self.sessions() as db:
            self.assertEqual(db.get(Setting,1).base_date,START)
            self.assertEqual(db.get(InventoryLot,"T_rollback").current_qty,7)
            self.assertIsNone(db.get(DailySales,("T_001","00",NEXT)))

    def test_inconsistent_partial_history_preserved(self):
        with self.sessions.begin() as db:
            self.lot(db,"partial",discarded=3,discarded_on=START-timedelta(days=1))
        with self.assertRaises(HTTPException) as error:
            self.advance(NEXT)
        self.assertEqual((error.exception.status_code,error.exception.detail["code"]),(409,"LOT_STATE"))
        with self.sessions() as db:
            row = db.get(InventoryLot,"T_partial")
            self.assertEqual((row.current_qty,row.discarded_qty,row.discarded_date),(7,3,START-timedelta(days=1)))

    def test_concurrent_requests_discard_once(self):
        with self.sessions.begin() as db:
            self.lot(db,"shared",qty=10)
        barrier = Barrier(2, timeout=10)

        def advance(_):
            with self.test_engine.connect() as conn:
                connection_id = conn.exec_driver_sql("SELECT CONNECTION_ID()").scalar_one()
                conn.rollback()
                barrier.wait()
                with sessionmaker(conn,autoflush=False).begin() as db:
                    result = stage_base_date_change(db, BaseDateChange(base_date=NEXT))
                    return connection_id, result.lots_discarded, result.discarded_qty

        with ThreadPoolExecutor(2) as pool:
            first,second = pool.map(advance,(1,2))
        self.assertNotEqual(first[0],second[0])
        self.assertEqual({first[1:],second[1:]},{(1,10),(0,0)})
        with self.sessions() as db:
            self.assertEqual(db.get(DailySales,("T_001","00",NEXT)).discarded_qty,10)
