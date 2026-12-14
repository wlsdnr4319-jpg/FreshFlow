import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from threading import Event
from unittest.mock import patch

import jwt
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core import security
from app.models import Setting
from app.schemas.setting import SettingUpdate
from app.services import rtr_service, setting_service
from app.tests import test_clients as fixtures

SETTINGS_PATH = "/api/admin/settings"


class SettingsAPITest(fixtures.ClientAPITest):
    def setUp(self):
        # The inherited suite uses a single isolated schema. Restore its setting
        # fixture before every case so tests do not depend on execution order.
        with self.sessions.begin() as db:
            setting = db.get(Setting, 1)
            if setting is None:
                setting = Setting(id=1, contract_start=date(2023, 11, 6), base_date=date(2026, 10, 30))
                db.add(setting)
            setting.base_margin = Decimal("0.2500")
            setting.min_margin = Decimal("0.1000")
            setting.safety_rate = Decimal("0.0500")
        super().setUp()

    def decoded_settings(self, method, token, body=None):
        status, _, raw = self.http(method, SETTINGS_PATH, token=token, body=body)
        self.assertEqual(status, 200)
        return json.loads(raw)

    def test_settings_get_and_partial_patch_preserve_other_fields(self):
        token = self.admin_token()
        before = self.decoded_settings("GET", token)
        self.assertEqual(before, {
            "base_margin": 0.25, "min_margin": 0.1, "safety_rate": 0.05,
            "contract_start": "2023-11-06", "contract_cycle_days": 14, "base_date": "2026-10-30",
        })
        single = self.decoded_settings("PATCH", token, {"base_margin": 0.375})
        self.assertEqual(single, {**before, "base_margin": 0.375})
        several = self.decoded_settings("PATCH", token, {"min_margin": "0.5000", "safety_rate": 1})
        self.assertEqual(several, {**single, "min_margin": 0.5, "safety_rate": 1.0})
        self.assertEqual(self.decoded_settings("PATCH", token, {}), several)
        self.assertEqual(self.decoded_settings("GET", token), several)

    def test_settings_invalid_values_and_immutable_fields(self):
        token = self.admin_token()
        before = self.decoded_settings("GET", token)
        for name, value in (
            ("base_margin", None), ("min_margin", True), ("safety_rate", "NaN"),
            ("safety_rate", "Infinity"), ("safety_rate", "-Infinity"),
            ("base_margin", "-0.01"), ("safety_rate", "1.0001"), ("min_margin", "10"),
            ("base_margin", "0.12345"), ("min_margin", {"opaque-marker": "opaque-value"}),
            ("id", 2), ("base_date", "2026-11-01"), ("contract_start", "2026-11-01"),
            ("contract_cycle_days", 7),
        ):
            with self.subTest(field=name):
                result = self.http("PATCH", SETTINGS_PATH, token=token, body={name: value})
                self.assert_http_error(result, 422, "VALIDATION_ERROR")
                self.assertNotIn(b"opaque-value", result[2])
        self.assertEqual(self.decoded_settings("GET", token), before)

    def test_settings_admin_authentication_boundaries(self):
        issued, cookie = self.http_login(self.admin)
        account, _ = self.http_login(self.user)
        legacy = security.create_access_token({"sub": self.admin_id, "role": "admin"})
        claims = security.decode_access_token(issued["access_token"])
        expired_jwt = jwt.encode(
            {**claims, "iat": claims["iat"] - 7200, "exp": claims["exp"] - 7200},
            security.JWT_SECRET_KEY, algorithm="HS256",
        )
        expired = rtr_service._utc_now() + timedelta(minutes=240)
        for method, body in (("GET", None), ("PATCH", {})):
            for token, status, code in (
                (None, 401, "UNAUTHORIZED"), (legacy, 401, "UNAUTHORIZED"), (expired_jwt, 401, "UNAUTHORIZED"),
                (account["access_token"], 403, "FORBIDDEN"),
            ):
                self.assert_http_error(self.http(method, SETTINGS_PATH, token=token, body=body), status, code)
            with patch.object(rtr_service, "_utc_now", return_value=expired):
                self.assert_http_error(self.http(method, SETTINGS_PATH, token=issued["access_token"], body=body), 401, "UNAUTHORIZED")
        rtr_service.logout_session(self.sessions, cookie.value)
        self.assert_http_error(self.http("GET", SETTINGS_PATH, token=issued["access_token"]), 401, "UNAUTHORIZED")

    def test_settings_missing_row_is_not_created(self):
        token = self.admin_token()
        with self.sessions.begin() as db:
            db.delete(db.get(Setting, 1))
        for method, body in (("GET", None), ("PATCH", {})):
            self.assert_http_error(self.http(method, SETTINGS_PATH, token=token, body=body), 503, "SETTING_UNAVAILABLE")
        with self.sessions() as db:
            self.assertIsNone(db.get(Setting, 1))

    def test_settings_rollback_after_flush(self):
        class FailingSession(Session):
            pass

        @event.listens_for(FailingSession, "before_commit")
        def fail_after_flush(db):
            db.flush()
            raise SQLAlchemyError("Forced rollback")

        sessions = sessionmaker(self.test_engine, class_=FailingSession)
        request = SettingUpdate(base_margin=Decimal("0.40"), safety_rate=Decimal("0.20"))
        self.error(500, "SETTING_WRITE_FAILED", setting_service.update_settings, sessions, request)
        with self.sessions() as db:
            settings = setting_service.get_settings(db)
            self.assertEqual((settings.base_margin, settings.safety_rate), (Decimal("0.25"), Decimal("0.05")))

    def test_settings_concurrent_independent_mysql_connections(self):
        holding = Event()
        attempting = Event()
        observed = []
        original = setting_service._get_setting

        def coordinate(db, *, lock=False):
            id_ = db.connection().exec_driver_sql("SELECT CONNECTION_ID()").scalar_one()
            observed.append(id_)
            if len(observed) == 1:
                first = original(db, lock=lock)
                holding.set()
                if not attempting.wait(10):
                    raise RuntimeError("Second writer did not reach setting lock")
                return first
            attempting.set()
            return original(db, lock=lock)

        with patch.object(setting_service, "_get_setting", side_effect=coordinate):
            with ThreadPoolExecutor(2) as pool:
                first = pool.submit(setting_service.update_settings, self.sessions, SettingUpdate(base_margin=Decimal("0.45")))
                self.assertTrue(holding.wait(10))
                second = pool.submit(setting_service.update_settings, self.sessions, SettingUpdate(safety_rate=Decimal("0.15")))
                first.result(timeout=15)
                self.assertEqual(second.result(timeout=15).base_margin, Decimal("0.45"))
        self.assertEqual(len(set(observed)), 2)
        with self.sessions() as db:
            result = setting_service.get_settings(db)
            self.assertEqual((result.base_margin, result.safety_rate), (Decimal("0.45"), Decimal("0.15")))

    def test_settings_openapi_methods(self):
        status, _, raw = self.http("GET", "/openapi.json")
        self.assertEqual(status, 200)
        spec = json.loads(raw)
        paths = spec["paths"]
        self.assertEqual(set(paths[SETTINGS_PATH]), {"get", "patch"})
        self.assertEqual(set(paths[SETTINGS_PATH + "/base-date"]), {"put"})

        request = paths[SETTINGS_PATH]["patch"]["requestBody"]["content"]["application/json"]["schema"]

        def resolve(schema):
            if "$ref" not in schema:
                return schema
            target = spec
            for part in schema["$ref"].removeprefix("#/").split("/"):
                target = target[part]
            return target

        def assert_non_nullable(schema):
            schema = resolve(schema)
            self.assertNotIn("null", [schema.get("type")] if isinstance(schema.get("type"), str) else schema.get("type", []))
            self.assertFalse(schema.get("nullable", False))
            if "default" in schema:
                self.assertIsNotNone(schema["default"])
            for keyword in ("anyOf", "oneOf", "allOf"):
                for branch in schema.get(keyword, []):
                    assert_non_nullable(branch)

        request = resolve(request)
        properties = request["properties"]
        self.assertEqual(set(properties), {"base_margin", "min_margin", "safety_rate"})
        self.assertFalse(request.get("required"))
        for name, field in properties.items():
            with self.subTest(field=name):
                assert_non_nullable(field)
