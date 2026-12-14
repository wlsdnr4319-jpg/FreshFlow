import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from threading import Barrier, Event
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.core import security
from app.models import Account, AuctionPrice, AuthSession, Client, CustomerOrder, OrderLine, PriceContract, PriceContractLine, Product, Setting
from app.models.price_forecast import PriceForecast
from app.schemas.client import ClientCreate, ClientPasswordReset, ClientUpdate
from app.schemas.user import LoginRequest
from app.services import client_service as service, rtr_service as rtr
from app.services.price_contract_service import current_contract_period
from app.tests import test_refresh_token as fixtures


class ClientAPITest(fixtures.RefreshTokenTest):
    new_password = "isolated-client-reset-fixture"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with cls.test_engine.begin() as db:
            for model in (PriceContractLine, AuctionPrice, PriceForecast):
                model.__table__.create(db)

    def payload(self, login_id=None):
        return {
            "name": "Test Shop", "manager": "Test Manager", "phone": "0", "address": "Test Address",
            "login_id": login_id or f"t_new_{self.user_id}", "password": self.password, "margin_adj": "-0.0200",
        }

    def admin_token(self):
        return self.http_login(self.admin)[0]["access_token"]

    def create(self, login_id=None):
        return service.create_client(self.sessions, ClientCreate(**self.payload(login_id)))

    def find_account_id(self, login_id):
        with self.sessions() as db:
            return db.scalar(select(Account.account_id).where(Account.login_id == login_id))

    def test_client_admin_boundary(self):
        legacy = security.create_access_token({"sub": self.admin_id, "role": "admin"})
        user, _ = self.http_login(self.user)
        admin, cookie = self.http_login(self.admin)
        paths = [
            ("GET", "/api/admin/clients", None),
            ("POST", "/api/admin/clients", self.payload()),
            ("PATCH", f"/api/admin/clients/{self.client_id}", {"name": "Changed"}),
            ("PUT", f"/api/admin/clients/{self.client_id}/password", {"new_password": self.new_password}),
        ]
        rtr.logout_session(self.sessions, cookie.value)
        for method, path, body in paths:
            for token, status, code in ((None, 401, "UNAUTHORIZED"), (legacy, 401, "UNAUTHORIZED"),
                    (user["access_token"], 403, "FORBIDDEN"), (admin["access_token"], 401, "UNAUTHORIZED")):
                self.assert_http_error(self.http(method, path, body=body, token=token), status, code)

    def test_client_list_filter_first_order_and_no_sensitive_values(self):
        token = self.admin_token()
        created = self.create()
        another = self.create(f"t_other_{self.user_id}")
        with self.sessions.begin() as db:
            db.get(Client, self.client_id).active = 0
            db.add_all([
                CustomerOrder(order_id=f"T_{created.client_id}-001", client_id=created.client_id,
                              contract_id=created.contract_id, order_date=date(2026, 10, 20), status="취소"),
                CustomerOrder(order_id=f"T_{created.client_id}-002", client_id=created.client_id,
                              contract_id=created.contract_id, order_date=date(2026, 11, 1), status="접수"),
                CustomerOrder(order_id=f"T_{created.client_id}-003", client_id=self.client_id,
                              contract_id=created.contract_id, order_date=date(2026, 10, 31), status="접수"),
                CustomerOrder(order_id=f"T_{created.client_id}-004", client_id=created.client_id,
                              contract_id=created.contract_id, order_date=date(2026, 10, 29), status="접수"),
                CustomerOrder(order_id=f"T_{created.client_id}-005", client_id=created.client_id,
                              contract_id=created.contract_id, order_date=date(2026, 10, 30), status="출고",
                              shipped_date=date(2026, 10, 30)),
                CustomerOrder(order_id=f"T_{another.client_id}-001", client_id=another.client_id,
                              contract_id=another.contract_id, order_date=date(2026, 10, 30), status="접수"),
            ])
        status, _, raw = self.http("GET", "/api/admin/clients", token=token)
        self.assertEqual(status, 200)
        listing = {row["client_id"]: row for row in json.loads(raw)}
        one, two = listing[created.client_id], listing[self.client_id]
        self.assertEqual(set(one), {"client_id","name","login_id","margin_adj","applied_margin",
            "first_order_date","record_days","active","created_date","manager","phone","address","order_count"})
        self.assertEqual((one["applied_margin"], one["first_order_date"], one["record_days"]), (0.23, "2026-10-20", 10))
        self.assertEqual((two["first_order_date"], two["record_days"]), (None, 0))
        self.assertEqual((one["order_count"], two["order_count"], listing[another.client_id]["order_count"]), (2, 0, 1))
        fields = ("manager", "phone", "address")
        payload = self.payload()
        self.assertEqual(tuple(one[field] for field in fields), tuple(payload[field] for field in fields))
        self.assertNotIn(b"password", raw)
        changes = {"manager": "Updated Manager", "phone": "010-0000-0000", "address": "Updated Address"}
        status, _, updated = self.http("PATCH", f"/api/admin/clients/{created.client_id}", token=token, body=changes)
        self.assertEqual(status, 200)
        self.assertEqual(set(json.loads(updated)), {"client_id", "name", "login_id", "margin_adj", "active", "created_date"})
        status, _, raw = self.http("GET", "/api/admin/clients", token=token)
        self.assertEqual(status, 200)
        updated = {row["client_id"]: row for row in json.loads(raw)}[created.client_id]
        self.assertEqual({field: updated[field] for field in fields}, changes)
        self.assertEqual(updated["order_count"], 2)
        for active, expected in ((0, self.client_id), (1, created.client_id)):
            status, _, body = self.http("GET", f"/api/admin/clients?active={active}", token=token)
            self.assertEqual(status, 200)
            found = json.loads(body)
            self.assertTrue(all(row["active"] == active for row in found))
            self.assertIn(expected, {row["client_id"] for row in found})

    def test_client_creation_auth_draft_and_boundary(self):
        key = ("T_901", "00")
        day = date(2026, 10, 30)
        with self.sessions.begin() as db:
            db.add(Product(item_code=key[0], kind_code=key[1], item_name="Fixture",
                           kind_name="Fixture", category="Test", unit="kg", shelf_days=7,
                           market="Test", rank_code="01"))
            db.flush()
            db.add(AuctionPrice(item_code=key[0], kind_code=key[1], price_date=day, price=2000))
            db.add(PriceForecast(base_date=day, item_code=key[0], kind_code=key[1], pred_price=2400,
                                 buffer_rate=Decimal("0"), use_model=1, volatile=0, model_version="test"))
        token = self.admin_token()
        body = self.payload()
        status, _, raw = self.http("POST", "/api/admin/clients", token=token, body=body)
        self.assertEqual(status, 201)
        result = json.loads(raw)
        self.assertEqual(set(result), {"client_id","name","login_id","margin_adj","active","created_date","contract_id"})
        self.assertRegex(result["client_id"], r"^CL-[0-9]{3,}$")
        self.assertEqual(result["contract_id"], "CT-20261030-" + result["client_id"].replace("-", ""))
        self.assertEqual(result["margin_adj"], -0.02)
        with self.sessions() as db:
            account = db.get(Account, self.find_account_id(body["login_id"]))
            contract = db.get(PriceContract, result["contract_id"])
            self.assertRegex(account.account_id, r"^US-[0-9]{3,}$")
            self.assertEqual((account.client_id, account.role, account.name), (result["client_id"], "user", body["manager"]))
            self.assertTrue(account.password_hash != self.password and security.verify_password(self.password, account.password_hash))
            self.assertEqual((contract.start_date, contract.end_date, contract.status, contract.confirmed_by, contract.confirmed_at),
                             (date(2026,10,30), date(2026,11,1), "초안", None, None))
            line = db.get(PriceContractLine, (contract.contract_id, *key, day))
            self.assertEqual((line.recent_price, line.pred_price, line.base_cost, line.suggested_price,
                              line.unit_price, line.volatile, line.is_active, line.reason, line.changed_by),
                             (2000, 2400, 2200, 2710, 2710, 0, 1, None, None))
        self.http_login(LoginRequest(login_id=body["login_id"],password=self.password))
        for login_id in (self.admin.login_id, body["login_id"]):
            self.assert_http_error(self.http("POST", "/api/admin/clients", token=token,
                body=self.payload(login_id)), 409, "LOGIN_ID_EXISTS")
        anchor = date(2026, 10, 19)
        for day in (anchor, date(2026, 11, 1)):
            self.assertEqual(current_contract_period(anchor, day), (anchor, date(2026, 11, 1)))
        self.error(503, "SETTING_UNAVAILABLE", current_contract_period, anchor, date(2026, 10, 18))

    def test_creation_rolls_back_and_handles_db_unique_race(self):
        candidate = ClientCreate(**self.payload())
        def counts():
            with self.sessions() as db:
                return [db.scalar(select(func.count()).select_from(m)) for m in (Client,Account,PriceContract)]
        before = counts()
        original = service.add_initial_contract
        def fail(db, *args):
            original(db, *args)
            db.flush()
            raise RuntimeError("Injected after draft insert")
        with patch.object(service, "add_initial_contract", side_effect=fail):
            with self.assertRaises(RuntimeError):
                service.create_client(self.sessions, candidate)
        self.assertEqual(counts(), before)
        exists = service._login_exists
        def race(db, login_id):
            found = exists(db, login_id)
            if not found:
                with self.sessions.begin() as competitor:
                    competitor.add(Account(account_id="T_RACE_AD", login_id=login_id,
                        password_hash=self.password_hash, name="Test", role="admin"))
            return found
        with patch.object(service, "_login_exists", side_effect=race):
            self.error(409, "LOGIN_ID_EXISTS", service.create_client, self.sessions, candidate)
        self.assertEqual(counts(), [before[0], before[1]+1, before[2]])

    def separate(self, action):
        with self.test_engine.connect() as conn:
            connection_id = conn.exec_driver_sql("SELECT CONNECTION_ID()").scalar_one()
            conn.rollback()
            return connection_id, action(sessionmaker(bind=conn, autoflush=False))

    def test_concurrent_registrations_distinct_ids_and_duplicate_login(self):
        for duplicate in (False, True):
            barrier = Barrier(2, timeout=10)
            login_ids = [f"t_parallel_{self.user_id}_{i if not duplicate else 2}" for i in range(2)]
            def worker(login_id):
                def action(sessions):
                    barrier.wait()
                    try:
                        return service.create_client(sessions, ClientCreate(**self.payload(login_id)))
                    except HTTPException as exc:
                        return exc.status_code, exc.detail["code"]
                return self.separate(action)
            with ThreadPoolExecutor(2) as pool:
                first,second = list(pool.map(worker,login_ids))
            self.assertNotEqual(first[0],second[0])
            if duplicate:
                self.assertEqual([r for _,r in (first,second) if isinstance(r,tuple)],[(409,"LOGIN_ID_EXISTS")])
            else:
                self.assertNotEqual(first[1].client_id,second[1].client_id)
                self.assertNotEqual(self.find_account_id(login_ids[0]),self.find_account_id(login_ids[1]))

    def test_patch_keeps_contract_orders_and_revokes_only_target(self):
        token = self.admin_token()
        created = self.create()
        target_path = "/api/admin/clients/" + self.client_id
        first,_ = self.http_login(self.user)
        second,_ = self.http_login(self.user)
        new = LoginRequest(login_id=created.login_id,password=self.password)
        other,_ = self.http_login(new)
        key = f"T_{self.user_id}-order"
        with self.sessions.begin() as db:
            if db.get(Product,("999","00")) is None:
                db.add(Product(item_code="999",kind_code="00",item_name="Test",kind_name="Test",category="Test",
                               shelf_days=10,market="Test",rank_code="01"))
                db.flush()
            db.add(CustomerOrder(order_id=key,client_id=created.client_id,contract_id=created.contract_id,
                                 order_date=date(2026,10,30),status="접수"))
            db.flush()
            db.add(OrderLine(order_id=key,line_no=1,item_code="999",kind_code="00",qty=2,unit_price=900,amount=1800))
        status,_,_ = self.http("PATCH","/api/admin/clients/"+created.client_id,token=token,
                                body={"margin_adj":"0.0400","manager":"Updated"})
        self.assertEqual(status,200)
        with self.sessions() as db:
            self.assertEqual(db.get(Client,created.client_id).margin_adj,Decimal("0.0400"))
            self.assertEqual(db.get(OrderLine,(key,1)).unit_price,900)
            self.assertEqual(db.get(PriceContract,created.contract_id).status,"초안")
            self.assertEqual(db.get(Account,self.find_account_id(created.login_id)).name,"Updated")
        for payload in ({"login_id":"forbidden"},{"active":2},{"name":None}):
            self.assert_http_error(self.http("PATCH",target_path,token=token,body=payload),422,"VALIDATION_ERROR")
        self.assert_http_error(self.http("PATCH","/api/admin/clients/T_UNKNOWN",token=token,body={}),404,"NOT_FOUND")

        original = rtr.revoke_account_sessions
        def fail(db,*args):
            original(db,*args)
            db.flush()
            raise RuntimeError("Injected deactivation failure")
        with patch.object(service,"revoke_account_sessions",side_effect=fail):
            with self.assertRaises(RuntimeError):
                service.update_client(self.sessions,self.client_id,ClientUpdate(active=0))
        self.assertEqual(self.http("GET","/api/auth/me",token=first["access_token"])[0],200)
        self.assertEqual(self.http("PATCH",target_path,token=token,body={"active":0})[0],200)
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(AuthSession).where(
                AuthSession.account_id==self.user_id,AuthSession.revocation_reason=="client_disabled")),2)
        self.assertEqual(self.http("PATCH",target_path,token=token,body={"active":1})[0],200)
        for issued in (first,second):
            self.assert_http_error(self.http("GET","/api/auth/me",token=issued["access_token"]),401,"UNAUTHORIZED")
        for good in (other["access_token"],token):
            self.assertEqual(self.http("GET","/api/auth/me",token=good)[0],200)

    def test_password_reset_rollback_then_invalidates_tokens(self):
        token = self.admin_token()
        issued,cookie = self.http_login(self.user)
        endpoint = f"/api/admin/clients/{self.client_id}/password"
        request = ClientPasswordReset(new_password=self.new_password)
        original = rtr.revoke_account_sessions
        def fail(db,*args):
            original(db,*args)
            db.flush()
            raise RuntimeError("Injected password reset failure")
        with patch.object(service,"revoke_account_sessions",side_effect=fail):
            with self.assertRaises(RuntimeError):
                service.reset_password(self.sessions,self.client_id,request)
        self.assertEqual(self.http("GET","/api/auth/me",token=issued["access_token"])[0],200)
        self.http_login(self.user)
        status,_,body = self.http("PUT",endpoint,token=token,body={"new_password":self.new_password})
        self.assertEqual((status,body),(204,b""))
        self.assert_http_error(self.http("POST","/api/auth/login",body=self.user.model_dump()),401,"INVALID_CREDENTIALS")
        self.http_login(LoginRequest(login_id=self.user.login_id,password=self.new_password))
        self.assert_http_error(self.http("GET","/api/auth/me",token=issued["access_token"]),401,"UNAUTHORIZED")
        self.assert_http_error(self.http("POST","/api/auth/refresh",cookie=cookie.value),401,"UNAUTHORIZED")
        self.assertEqual(self.http("GET","/api/auth/me",token=token)[0],200)

    def test_inactive_refresh_race_on_independent_mysql_connections(self):
        issued = rtr.create_login_session(self.sessions,self.user)
        locks_held,refresh_at_lock = Event(),Event()
        original_revoke,original_lock = rtr.revoke_account_sessions,rtr._lock_account
        def delay_commit(*args):
            count = original_revoke(*args)
            locks_held.set()
            if not refresh_at_lock.wait(10):
                raise RuntimeError("Refresh did not reach lock")
            return count
        def refresh_lock(*args):
            refresh_at_lock.set()
            return original_lock(*args)
        def refresh(sessions):
            self.error(403,"ACCOUNT_INACTIVE",rtr.rotate_refresh_token,sessions,issued.refresh_token)
        with patch.object(service,"revoke_account_sessions",side_effect=delay_commit), patch.object(rtr,"_lock_account",side_effect=refresh_lock):
            with ThreadPoolExecutor(2) as pool:
                update = pool.submit(self.separate,lambda s:service.update_client(s,self.client_id,ClientUpdate(active=0)))
                self.assertTrue(locks_held.wait(10))
                blocked = pool.submit(self.separate,refresh)
                self.assertNotEqual(update.result(timeout=15)[0],blocked.result(timeout=15)[0])

    def test_password_reset_race_rechecks_hash_under_lock(self):
        verified,continue_login = Event(),Event()
        verify = security.verify_password
        def wait_after_verify(password, digest):
            ok = verify(password,digest)
            verified.set()
            if not continue_login.wait(10):
                raise RuntimeError("Password reset did not finish")
            return ok
        def login(sessions):
            self.error(401,"INVALID_CREDENTIALS",rtr.create_login_session,sessions,self.user)
        with patch.object(rtr,"verify_password",side_effect=wait_after_verify):
            with ThreadPoolExecutor(2) as pool:
                old = pool.submit(self.separate,login)
                self.assertTrue(verified.wait(10))
                try:
                    reset = pool.submit(self.separate,lambda s:service.reset_password(s,self.client_id,
                        ClientPasswordReset(new_password=self.new_password)))
                    reset_result = reset.result(timeout=15)
                finally:
                    continue_login.set()
                self.assertNotEqual(old.result(timeout=15)[0],reset_result[0])
        rtr.create_login_session(self.sessions,LoginRequest(login_id=self.user.login_id,password=self.new_password))
