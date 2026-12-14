import asyncio
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from hashlib import sha256
from http.cookies import SimpleCookie
from itertools import count
from threading import Barrier
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import CheckConstraint, MetaData, create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core import security
from app.database import engine, get_db
from app.main import app
from app.models import (
    Account, AuthSession, Client, CustomerOrder, DailySales, InventoryLot,
    OrderLine, PriceContract, Product, RefreshToken, Setting,
)
from app.routers import auth as auth_router
from app.schemas.user import LoginRequest
from app.services import auth_service, rtr_service as rtr


@unittest.skipUnless(os.getenv("FRESHFLOW_RTR_MYSQL_TEST") == "1", "Requires an isolated MySQL test schema")
class RefreshTokenTest(unittest.TestCase):
    sequence = count(1)
    password = "rtr-local-test-fixture"

    @classmethod
    def setUpClass(cls):
        url = engine.url
        if url.database != "produce_dev" or url.host not in ("localhost", "127.0.0.1", "::1", None):
            raise RuntimeError("MySQL tests require the local dev connection configuration")
        schema = f"produce_dev_rtr_test_{uuid4().hex[:12]}"
        with create_engine(url.set(database=None)).connect() as db:
            db.exec_driver_sql(
                f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        print(f"Isolated MySQL schema: {schema}")
        cls.test_engine = create_engine(url.set(database=schema), hide_parameters=True)
        cls.addClassCleanup(cls.test_engine.dispose)
        cls.enterClassContext(patch.object(security, "JWT_SECRET_KEY", os.urandom(32)))
        metadata = MetaData()
        tables = [model.__table__.to_metadata(metadata) for model in (
            Client, Account, Setting, AuthSession, RefreshToken,
            Product, PriceContract, CustomerOrder, OrderLine, InventoryLot, DailySales,
        )]
        for table in tables:
            if table.name in ("auth_session", "refresh_token"):
                for constraint in list(table.constraints):
                    if isinstance(constraint, CheckConstraint):
                        table.constraints.remove(constraint)
        with cls.test_engine.begin() as db:
            if db.exec_driver_sql("SELECT DATABASE()").scalar_one() != schema:
                raise RuntimeError("Wrong test database")
            for table in metadata.sorted_tables:
                table.create(db)
        cls.sessions = sessionmaker(cls.test_engine, autoflush=False)
        cls.password_hash = security.hash_password(cls.password)
        with cls.sessions.begin() as db:
            db.add(Setting(id=1, contract_start=date(2023, 11, 6), base_date=date(2026, 10, 30)))

    def setUp(self):
        n = next(self.sequence)
        self.client_id, self.user_id, self.admin_id = (f"T_{name}{n:03}" for name in ("CL", "US", "AD"))
        self.user = LoginRequest(login_id=f"t_user_{n}", password=self.password)
        self.admin = LoginRequest(login_id=f"t_admin_{n}", password=self.password)
        with self.sessions.begin() as db:
            db.add(Client(client_id=self.client_id, name="Fixture", manager="Test", phone="0",
                          address="Test", active=1, created_date=date(2026, 10, 30)))
            db.flush()
            db.add_all([
                Account(account_id=self.user_id, login_id=self.user.login_id, password_hash=self.password_hash,
                        name="Test User", role="user", client_id=self.client_id),
                Account(account_id=self.admin_id, login_id=self.admin.login_id, password_hash=self.password_hash,
                        name="Test Admin", role="admin"),
            ])

    def error(self, status, code, action, *args):
        with self.assertRaises(HTTPException) as caught:
            action(*args)
        self.assertEqual((caught.exception.status_code, caught.exception.detail["code"]), (status, code))

    def session_id(self, issue):
        return UUID(security.decode_access_token(issue.access_token)["sid"]).bytes

    def tokens(self, db, sid):
        return db.scalars(select(RefreshToken).where(RefreshToken.session_id == sid).order_by(RefreshToken.generation)).all()

    def test_login_rotation_and_expiry(self):
        now = rtr._utc_now()
        with patch.object(rtr, "_utc_now", return_value=now):
            first = rtr.create_login_session(self.sessions, self.user)
            otherwise_expiring = rtr.create_login_session(self.sessions, self.user)
        sid = self.session_id(first)
        with self.sessions() as db:
            session = db.get(AuthSession, sid)
            token, = self.tokens(db, sid)
            self.assertEqual(token.generation, 1)
            self.assertTrue(token.token_hash == sha256(first.refresh_token.encode("ascii")).digest())
            self.assertEqual(len(token.token_hash), 32)
            self.assertEqual(token.expires_at - now, timedelta(minutes=120))
            self.assertEqual(session.absolute_expires_at - now, timedelta(minutes=240))
            self.assertEqual(first.expires_in, 3600)
            claims = security.decode_access_token(first.access_token)
            self.assertEqual((claims["token_use"], claims["exp"] - claims["iat"]), ("access", 3600))
            self.assertEqual(rtr.authenticate_session_token(db, first.access_token).client_id, self.client_id)

        with patch.object(rtr, "_utc_now", return_value=now + timedelta(minutes=119)):
            second = rtr.rotate_refresh_token(self.sessions, first.refresh_token)
        with patch.object(rtr, "_utc_now", return_value=now + timedelta(minutes=120)):
            self.error(401, "UNAUTHORIZED", rtr.rotate_refresh_token, self.sessions, otherwise_expiring.refresh_token)
        with patch.object(rtr, "_utc_now", return_value=now + timedelta(minutes=238)):
            third = rtr.rotate_refresh_token(self.sessions, second.refresh_token)
        self.assertEqual(third.refresh_expires_at, now + timedelta(minutes=240))
        with patch.object(rtr, "_utc_now", return_value=now + timedelta(minutes=240)):
            self.error(401, "UNAUTHORIZED", rtr.rotate_refresh_token, self.sessions, third.refresh_token)
            with self.sessions() as db:
                self.error(401, "UNAUTHORIZED", rtr.authenticate_session_token, db, third.access_token)
        with self.sessions() as db:
            tokens = self.tokens(db, sid)
            self.assertEqual([t.generation for t in tokens], [1, 2, 3])
            self.assertEqual(tokens[0].used_at, now + timedelta(minutes=119))
            self.assertIsNone(tokens[-1].used_at)
            session = db.get(AuthSession, sid)
            self.assertIsNone(session.revoked_at)
            self.assertEqual(session.last_refreshed_at, now + timedelta(minutes=238))
            self.assertEqual(session.absolute_expires_at, now + timedelta(minutes=240))

    def test_reuse_commits_even_if_presented_token_expired(self):
        for after_minutes in (30, 121):
            with self.subTest(after_minutes=after_minutes):
                now = rtr._utc_now()
                with patch.object(rtr, "_utc_now", return_value=now):
                    first = rtr.create_login_session(self.sessions, self.user)
                with patch.object(rtr, "_utc_now", return_value=now + timedelta(minutes=20)):
                    replacement = rtr.rotate_refresh_token(self.sessions, first.refresh_token)
                with patch.object(rtr, "_utc_now", return_value=now + timedelta(minutes=after_minutes)):
                    self.error(401, "UNAUTHORIZED", rtr.rotate_refresh_token, self.sessions, first.refresh_token)
                    self.error(401, "UNAUTHORIZED", rtr.rotate_refresh_token, self.sessions, replacement.refresh_token)
                with self.sessions() as db:
                    session = db.get(AuthSession, self.session_id(first))
                    self.assertEqual(session.revocation_reason, "token_reuse")
                    self.assertEqual(session.revoked_at, now + timedelta(minutes=after_minutes))

    def test_concurrent_rotation_independent_mysql_connections(self):
        first = rtr.create_login_session(self.sessions, self.user)
        barrier = Barrier(2, timeout=10)
        lock_account = rtr._lock_account

        def lock_after_both_lookups(*args):
            barrier.wait()
            return lock_account(*args)

        def rotate():
            with self.test_engine.connect() as connection:
                connection_id = connection.exec_driver_sql("SELECT CONNECTION_ID()").scalar_one()
                connection.rollback()
                sessions = sessionmaker(connection, autoflush=False)
                try:
                    return connection_id, 200, rtr.rotate_refresh_token(sessions, first.refresh_token)
                except HTTPException as exc:
                    return connection_id, exc.status_code, None

        with patch.object(rtr, "_lock_account", side_effect=lock_after_both_lookups):
            with ThreadPoolExecutor(max_workers=2) as executor:
                outcomes = list(executor.map(lambda _: rotate(), range(2)))
        self.assertEqual(len({item[0] for item in outcomes}), 2)
        self.assertEqual(sorted(item[1] for item in outcomes), [200, 401])
        with self.sessions() as db:
            session = db.get(AuthSession, self.session_id(first))
            self.assertEqual(session.revocation_reason, "token_reuse")
            self.assertEqual([token.generation for token in self.tokens(db, session.session_id)], [1, 2])
            issued = next(item[2] for item in outcomes if item[1] == 200)
            self.error(401, "UNAUTHORIZED", rtr.authenticate_session_token, db, issued.access_token)

    def test_rotation_failure_rolls_back_parent_token_and_new_row(self):
        first = rtr.create_login_session(self.sessions, self.user)
        issue = rtr._issue_tokens

        def fail_after_write(db, *args):
            issue(db, *args)
            db.flush()
            raise RuntimeError("Injected failure")

        with patch.object(rtr, "_issue_tokens", side_effect=fail_after_write):
            with self.assertRaises(RuntimeError):
                rtr.rotate_refresh_token(self.sessions, first.refresh_token)
        with self.sessions() as db:
            sid = self.session_id(first)
            token, = self.tokens(db, sid)
            self.assertIsNone(token.used_at)
            self.assertIsNone(db.get(AuthSession, sid).last_refreshed_at)
        rtr.rotate_refresh_token(self.sessions, first.refresh_token)

    def test_logout_is_idempotent_and_preserves_other_session(self):
        first = rtr.create_login_session(self.sessions, self.admin)
        other = rtr.create_login_session(self.sessions, self.admin)
        sid = self.session_id(first)
        for value in (first.refresh_token, first.refresh_token, None, "!" * 43):
            rtr.logout_session(self.sessions, value)
        with self.sessions() as db:
            self.assertEqual(db.get(AuthSession, sid).revocation_reason, "logout")
            self.assertIsNone(db.get(AuthSession, self.session_id(other)).revoked_at)
            self.error(401, "UNAUTHORIZED", rtr.authenticate_session_token, db, first.access_token)
            self.assertEqual(rtr.authenticate_session_token(db, other.access_token).role, "admin")

    def test_inactive_and_reactivation_after_bulk_revocation(self):
        first = rtr.create_login_session(self.sessions, self.user)
        second = rtr.create_login_session(self.sessions, self.user)
        with self.sessions.begin() as db:
            client = db.get(Client, self.client_id, with_for_update=True)
            client.active = 0
            self.assertEqual(rtr.revoke_account_sessions(db, self.user_id, "client_disabled"), 2)
        self.error(401, "INVALID_CREDENTIALS", rtr.create_login_session, self.sessions, self.user)
        self.error(403, "ACCOUNT_INACTIVE", rtr.rotate_refresh_token, self.sessions, first.refresh_token)
        with self.sessions() as db:
            self.error(403, "ACCOUNT_INACTIVE", rtr.authenticate_session_token, db, first.access_token)
        with self.sessions.begin() as db:
            db.get(Client, self.client_id, with_for_update=True).active = 1
            self.assertEqual(rtr.revoke_account_sessions(db, self.user_id, "password_reset"), 0)
        self.error(401, "UNAUTHORIZED", rtr.rotate_refresh_token, self.sessions, first.refresh_token)
        with self.sessions() as db:
            self.error(401, "UNAUTHORIZED", rtr.authenticate_session_token, db, second.access_token)
            self.assertEqual(db.get(AuthSession, self.session_id(first)).revocation_reason, "client_disabled")
        rtr.create_login_session(self.sessions, self.user)

    def test_bulk_revocation_joins_callers_transaction(self):
        first = rtr.create_login_session(self.sessions, self.admin)
        with self.assertRaises(RuntimeError):
            with self.sessions.begin() as db:
                self.assertEqual(rtr.revoke_account_sessions(db, self.admin_id, "password_reset"), 1)
                raise RuntimeError("Caller rolled back")
        with self.sessions() as db:
            self.assertEqual(rtr.authenticate_session_token(db, first.access_token).account_id, self.admin_id)

    def test_bulk_revocation_records_expired_sessions(self):
        now = rtr._utc_now()
        with patch.object(rtr, "_utc_now", return_value=now):
            first = rtr.create_login_session(self.sessions, self.admin)
        with patch.object(rtr, "_utc_now", return_value=now + timedelta(minutes=241)):
            with self.sessions.begin() as db:
                self.assertEqual(rtr.revoke_account_sessions(db, self.admin_id, "password_reset"), 1)
        with self.sessions() as db:
            self.assertEqual(db.get(AuthSession, self.session_id(first)).revocation_reason, "password_reset")

    def test_unknown_token_strict_access_claims_and_legacy_regression(self):
        first = rtr.create_login_session(self.sessions, self.user)
        claims = security.decode_access_token(first.access_token)
        self.error(401, "UNAUTHORIZED", rtr.rotate_refresh_token, self.sessions, "A" * 43)
        with self.sessions() as db:
            for invalid in ({"sid": "not-a-uuid"}, {"sid": str(uuid4())}, {"sub": self.admin_id},
                            {"token_use": "refresh"}, {"token_use": None}):
                token = security.create_access_token({**claims, **invalid})
                self.error(401, "UNAUTHORIZED", rtr.authenticate_session_token, db, token)
            self.error(403, "FORBIDDEN", rtr.authenticate_session_token, db, first.access_token, "admin")
            login = auth_service.login(db, self.user)
            self.assertEqual(login.expires_in, 3600)
            self.assertEqual(auth_service.get_account_me(db, first.access_token).base_date, date(2026, 10, 30))
            self.error(401, "UNAUTHORIZED", auth_service.get_account_me, db, login.access_token)
            self.error(401, "UNAUTHORIZED", rtr.authenticate_session_token, db, login.access_token)

    def http(self, method, url, *, body=None, token=None, cookie=None,
             origin="http://localhost:5173", csrf="1", scheme="http",
             extra_headers=()):
        path, _, query = url.partition("?")
        headers = [(b"host", b"localhost:8000"), *extra_headers]
        for name, value in (
            ("origin", origin), ("x-csrf-protection", csrf),
            ("authorization", f"Bearer {token}" if token else None),
            ("cookie", f"refresh_token={cookie}" if cookie else None),
            ("content-type", "application/json" if body is not None else None),
        ):
            if value is not None:
                headers.append((name.encode(), value.encode()))

        payload = json.dumps(body).encode() if body is not None else b""
        messages = []

        async def receive():
            return {"type": "http.request", "body": payload, "more_body": False}

        async def send(message):
            messages.append(message)

        def get_test_db():
            with self.sessions() as db:
                yield db

        with patch.dict(app.dependency_overrides, {
            get_db: get_test_db,
            auth_router.get_rtr_session_factory: lambda: self.sessions,
        }):
            asyncio.run(app({
                "type": "http", "http_version": "1.1", "scheme": scheme,
                "method": method, "path": path, "root_path": "",
                "query_string": query.encode(), "headers": headers,
                "server": ("localhost", 8000), "client": ("127.0.0.1", 12345),
            }, receive, send))
        start = messages[0]
        content = b"".join(m.get("body", b"") for m in messages[1:])
        return start["status"], dict(start["headers"]), content

    def http_login(self, request, **kwargs):
        status, headers, body = self.http(
            "POST", "/api/auth/login", body=request.model_dump(), **kwargs,
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        parsed = json.loads(body)
        self.assertEqual(set(parsed), {"access_token", "token_type", "expires_in", "account"})
        self.assertEqual(parsed["expires_in"], 3600)
        self.assertEqual(parsed["token_type"], "bearer")
        return parsed, self.refresh_cookie(headers)

    def refresh_cookie(self, headers):
        cookie = SimpleCookie()
        cookie.load(headers[b"set-cookie"].decode())
        morsel = cookie["refresh_token"]
        self.assertTrue(morsel["httponly"])
        self.assertEqual(morsel["samesite"], "strict")
        self.assertEqual(morsel["path"], "/api/auth")
        self.assertFalse(morsel["domain"])
        return morsel

    def assert_http_error(self, result, status, code):
        actual, _, body = result
        self.assertEqual(actual, status)
        self.assertEqual(json.loads(body)["detail"]["code"], code)

    def test_http_login_me_and_team_admin_api(self):
        admin, cookie = self.http_login(self.admin)
        self.assertFalse(cookie["secure"])
        self.assertTrue(0 < int(cookie["max-age"]) <= 7200)
        user, _ = self.http_login(self.user)
        status, _, body = self.http("GET", "/api/auth/me", token=user["access_token"])
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {**user["account"], "base_date": "2026-10-30"})
        claims = security.decode_access_token(admin["access_token"])
        self.assertEqual(claims["token_use"], "access")
        self.assertTrue(bool(UUID(claims["sid"])))
        legacy = security.create_access_token({"sub": self.admin_id, "role": "admin"})
        self.assert_http_error(self.http("GET", "/api/auth/me", token=legacy), 401, "UNAUTHORIZED")
        for path in (
            "/api/admin/lots", "/api/admin/inventory",
            "/api/admin/reports/sales?from=2026-10-30&to=2026-10-30",
            "/api/admin/dashboard",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.http("GET", path, token=admin["access_token"])[0], 200)
                self.assert_http_error(self.http("GET", path, token=user["access_token"]), 403, "FORBIDDEN")
                self.assert_http_error(self.http("GET", path, token=legacy), 401, "UNAUTHORIZED")

    def test_http_refresh_rotation_and_reuse(self):
        issued, old_cookie = self.http_login(self.user)
        status, headers, body = self.http("POST", "/api/auth/refresh", cookie=old_cookie.value)
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        self.assertEqual(headers[b"access-control-allow-credentials"], b"true")
        replacement = json.loads(body)
        self.assertEqual(set(replacement), {"access_token", "token_type", "expires_in"})
        self.assertEqual(replacement["expires_in"], 3600)
        new_cookie = self.refresh_cookie(headers)
        self.assertTrue(new_cookie.value != old_cookie.value)
        self.assertEqual(self.http("GET", "/api/auth/me", token=replacement["access_token"])[0], 200)
        self.assert_http_error(self.http("POST", "/api/auth/refresh", cookie=old_cookie.value), 401, "UNAUTHORIZED")
        self.assert_http_error(self.http("POST", "/api/auth/refresh", cookie=new_cookie.value), 401, "UNAUTHORIZED")
        self.assert_http_error(self.http("GET", "/api/auth/me", token=issued["access_token"]), 401, "UNAUTHORIZED")

    def test_http_logout_removes_cookie_and_only_one_session(self):
        first, first_cookie = self.http_login(self.admin)
        other, _ = self.http_login(self.admin)
        for cookie in (first_cookie.value, first_cookie.value, None):
            status, headers, body = self.http("POST", "/api/auth/logout", cookie=cookie)
            self.assertEqual((status, body), (204, b""))
            self.assertEqual(self.refresh_cookie(headers)["max-age"], "0")
        self.assert_http_error(self.http("GET", "/api/auth/me", token=first["access_token"]), 401, "UNAUTHORIZED")
        self.assertEqual(self.http("GET", "/api/auth/me", token=other["access_token"])[0], 200)

    def test_http_csrf_cors_cookie_security_and_validation(self):
        for method, path in (
            ("POST", "/api/auth/login"), ("POST", "/api/auth/refresh"), ("POST", "/api/auth/logout"),
        ):
            body = self.admin.model_dump() if path.endswith("/login") else None
            for origin, csrf in ((None, "1"), ("http://localhost:5173.evil.invalid", "1"),
                                 ("http://localhost:5173", None), ("http://localhost:5173", "0")):
                self.assert_http_error(self.http(method, path, body=body, origin=origin, csrf=csrf), 403, "CSRF_FAILED")
        status, headers, _ = self.http(
            "OPTIONS", "/api/auth/refresh", csrf=None,
            extra_headers=((b"access-control-request-method", b"POST"),
                           (b"access-control-request-headers", b"x-csrf-protection")),
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"access-control-allow-origin"], b"http://localhost:5173")
        self.assertEqual(headers[b"access-control-allow-credentials"], b"true")
        status, headers, _ = self.http(
            "OPTIONS", "/api/auth/refresh", origin="https://unapproved.invalid", csrf=None,
            extra_headers=((b"access-control-request-method", b"POST"),),
        )
        self.assertEqual(status, 400)
        self.assertNotIn(b"access-control-allow-origin", headers)
        _, tls_cookie = self.http_login(self.admin, scheme="https")
        self.assertTrue(tls_cookie["secure"])
        with patch.object(auth_router, "RTR_ENV", "production"):
            _, prod_cookie = self.http_login(self.admin)
            self.assertTrue(prod_cookie["secure"])
        result = self.http("POST", "/api/auth/login", body={"password": {"private": "private-value"}})
        self.assert_http_error(result, 422, "VALIDATION_ERROR")
        self.assertEqual(set(json.loads(result[2])["detail"]["fields"]), {"login_id", "password"})
        self.assertNotIn(b"private-value", result[2])
        status, _, body = self.http("GET", "/openapi.json")
        self.assertEqual(status, 200)
        spec = json.loads(body)
        for path in ("login", "me", "refresh", "logout"):
            self.assertIn(f"/api/auth/{path}", spec["paths"])

    def test_http_inactive_client_and_absolute_session_expiry(self):
        issued, cookie = self.http_login(self.user)
        with self.sessions.begin() as db:
            db.get(Client, self.client_id).active = 0
        self.assert_http_error(self.http("POST", "/api/auth/login", body=self.user.model_dump()), 401, "INVALID_CREDENTIALS")
        self.assert_http_error(self.http("POST", "/api/auth/refresh", cookie=cookie.value), 403, "ACCOUNT_INACTIVE")
        self.assert_http_error(self.http("GET", "/api/auth/me", token=issued["access_token"]), 403, "ACCOUNT_INACTIVE")
        later = rtr._utc_now() + timedelta(minutes=240)
        with self.sessions.begin() as db:
            db.get(Client, self.client_id).active = 1
        with patch.object(rtr, "_utc_now", return_value=later):
            self.assert_http_error(self.http("GET", "/api/auth/me", token=issued["access_token"]), 401, "UNAUTHORIZED")
            self.assert_http_error(self.http("POST", "/api/auth/refresh", cookie=cookie.value), 401, "UNAUTHORIZED")

    def test_http_cookie_max_age_respects_remaining_session_time(self):
        start = rtr._utc_now() - timedelta(minutes=239, seconds=30)
        with patch.object(rtr, "_utc_now", return_value=start):
            first = rtr.create_login_session(self.sessions, self.admin)
        with patch.object(rtr, "_utc_now", return_value=start + timedelta(minutes=119)):
            second = rtr.rotate_refresh_token(self.sessions, first.refresh_token)
        with patch.object(rtr, "_utc_now", return_value=start + timedelta(minutes=238)):
            third = rtr.rotate_refresh_token(self.sessions, second.refresh_token)
        status, headers, _ = self.http("POST", "/api/auth/refresh", cookie=third.refresh_token)
        self.assertEqual(status, 200)
        self.assertTrue(0 < int(self.refresh_cookie(headers)["max-age"]) <= 30)
