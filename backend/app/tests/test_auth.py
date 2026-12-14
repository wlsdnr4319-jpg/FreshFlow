import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.mysql import TINYINT
from sqlalchemy.ext.compiler import compiles, deregister
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core import security
from app.database import Base
from app.main import app
from app.models import Account, Client, Setting
from app.tests.rtr_fixtures import RTR_HEADERS, configure_rtr_test


class AuthHTTPTest(unittest.TestCase):
    password = "isolated-test-password"
    signing_key = "auth-http-test-only-signing-key-2026"
    base_date = date(2026, 10, 30)

    @classmethod
    def setUpClass(cls):
        cls.password_hash = security.hash_password(cls.password)

    def setUp(self):
        compiles(TINYINT, "sqlite")(lambda *_args, **_kwargs: "INTEGER")
        self.addCleanup(deregister, TINYINT)
        engine = create_engine(
            "sqlite://",
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine, tables=[Client.__table__, Account.__table__, Setting.__table__])
        self.db = self.enterContext(Session(engine))
        self.db.add(
            Client(client_id="CL-001", name="Shop", manager="Manager", phone="123",
                   address="Address", active=1, created_date=self.base_date)
        )
        self.db.flush()
        self.db.add_all([
            Account(account_id="AD-001", login_id="admin", password_hash=self.password_hash,
                    name="Admin", role="admin"),
            Account(account_id="US-001", login_id="user", password_hash=self.password_hash,
                    name="Contact", role="user", client_id="CL-001"),
            Setting(id=1, contract_start=self.base_date, base_date=self.base_date),
        ])
        self.db.commit()

        configure_rtr_test(self, app, engine)
        self.enterContext(patch.multiple(
            security, JWT_SECRET_KEY=self.signing_key, JWT_ALGORITHM="HS256",
            JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60,
        ))
        self.http = self.enterContext(TestClient(app, headers=RTR_HEADERS))

    def login(self, login_id, password=None):
        return self.http.post(
            "/api/auth/login",
            json={"login_id": login_id, "password": self.password if password is None else password},
        )

    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status)
        self.assertEqual(set(response.json()), {"detail"})
        detail = response.json()["detail"]
        self.assertEqual(detail["code"], code)
        self.assertIsInstance(detail["message"], str)
        return detail

    def test_login_and_me_for_both_roles(self):
        for role, account_id, client_id, client_name in [
            ("admin", "AD-001", None, None),
            ("user", "US-001", "CL-001", "Shop"),
        ]:
            with self.subTest(role=role):
                response = self.login(role)
                self.assertEqual(response.status_code, 200)
                login = response.json()
                self.assertEqual(login["expires_in"], 3600)
                self.assertEqual(login["token_type"], "bearer")
                claims = jwt.decode(login["access_token"], self.signing_key, algorithms=["HS256"])
                self.assertEqual((claims["sub"], claims["role"]), (account_id, role))
                self.assertEqual(claims["exp"] - claims["iat"], 3600)
                self.assertEqual(claims.get("client_id"), client_id)
                self.assertEqual("client_id" in claims, role == "user")
                self.assertEqual(login["account"]["client_name"], client_name)
                self.assertEqual(set(login["account"]), {
                    "account_id", "role", "name", "client_id", "client_name",
                })
                me = self.http.get(
                    "/api/auth/me", headers={"Authorization": f"Bearer {login['access_token']}"}
                )
                self.assertEqual(me.status_code, 200)
                self.assertEqual(me.json(), {**login["account"], "base_date": str(self.base_date)})

    def test_invalid_credentials_and_inactive_client(self):
        token = self.login("user").json()["access_token"]
        missing = self.assert_error(self.login("missing"), 401, "INVALID_CREDENTIALS")
        self.assertEqual(missing, self.assert_error(self.login("user", "wrong"), 401, "INVALID_CREDENTIALS"))
        self.db.get(Client, "CL-001").active = 0
        self.db.commit()
        self.assertEqual(missing, self.assert_error(self.login("user"), 401, "INVALID_CREDENTIALS"))
        self.assert_error(
            self.http.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}),
            403, "ACCOUNT_INACTIVE",
        )

    def test_missing_wrong_scheme_invalid_and_expired_token(self):
        now = datetime.now(timezone.utc)
        expired = jwt.encode(
            {"sub": "AD-001", "role": "admin", "iat": now - timedelta(hours=2),
             "exp": now - timedelta(hours=1)},
            self.signing_key, algorithm="HS256",
        )
        legacy = security.create_access_token({"sub": "AD-001", "role": "admin"})
        for authorization in (None, "Basic ignored", "Bearer invalid", f"Bearer {expired}", f"Bearer {legacy}"):
            with self.subTest(authorization=authorization):
                headers = {} if authorization is None else {"Authorization": authorization}
                response = self.http.get("/api/auth/me", headers=headers)
                self.assert_error(response, 401, "UNAUTHORIZED")
                self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_validation_redacts_submitted_values(self):
        secret = "private-value-do-not-echo"
        oversize = "가" * 25
        cases = [
            ({"json": {"password": oversize}}, {"login_id", "password"}),
            ({"json": {"login_id": 2, "password": {"secret": secret}}}, {"login_id", "password"}),
            ({"content": f'{{"password":"{secret}"', "headers": {"Content-Type": "application/json"}},
             {"request"}),
        ]
        for kwargs, fields in cases:
            response = self.http.post("/api/auth/login", **kwargs)
            detail = self.assert_error(response, 422, "VALIDATION_ERROR")
            self.assertEqual(set(detail), {"code", "message", "fields"})
            self.assertEqual(set(detail["fields"]), fields)
            self.assertNotIn(secret, response.text)
            self.assertNotIn(oversize, response.text)

    def test_missing_setting(self):
        token = self.login("admin").json()["access_token"]
        self.db.delete(self.db.get(Setting, 1))
        self.db.commit()
        self.assert_error(
            self.http.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}),
            503, "SETTING_UNAVAILABLE",
        )

    def test_openapi_documents_bearer_and_error_statuses(self):
        spec = self.http.get("/openapi.json").json()
        login = spec["paths"]["/api/auth/login"]["post"]
        me = spec["paths"]["/api/auth/me"]["get"]
        self.assertNotIn("security", login)
        self.assertIn({"HTTPBearer": []}, me["security"])
        self.assertEqual(spec["components"]["securitySchemes"]["HTTPBearer"]["scheme"], "bearer")
        self.assertTrue({"200", "401", "422"} <= login["responses"].keys())
        self.assertTrue({"200", "401", "403", "503"} <= me["responses"].keys())
        validation = login["responses"]["422"]["content"]["application/json"]["schema"]
        self.assertEqual(validation["$ref"], "#/components/schemas/ValidationErrorResponse")
