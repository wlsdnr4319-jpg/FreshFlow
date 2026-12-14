"""RTR setup shared by the in-memory SQLite regression tests."""

from unittest.mock import patch

from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.ext.compiler import compiles, deregister
from sqlalchemy.orm import sessionmaker

from app.database import get_db
from app.models import AuthSession, RefreshToken
from app.routers import auth as auth_router
from app.services import rtr_service

TEST_ORIGIN = "http://localhost:5173"
RTR_HEADERS = {"Origin": TEST_ORIGIN, "X-CSRF-Protection": "1"}


def configure_rtr_test(test, app, engine):
    if engine.url.get_backend_name() != "sqlite" or engine.url.database not in (None, ":memory:"):
        raise RuntimeError("This fixture requires an isolated in-memory SQLite database")
    AuthSession.__table__.create(engine)
    # SQLite only auto-increments a primary key declared as INTEGER.
    compiles(BIGINT, "sqlite")(lambda *_args, **_kwargs: "INTEGER")
    try:
        RefreshToken.__table__.create(engine)
    finally:
        deregister(BIGINT)
    sessions = sessionmaker(bind=engine, autoflush=False)

    def test_db():
        with sessions() as db:
            yield db

    # Set the test origin explicitly; the real CSRF dependency still validates it.
    test.enterContext(patch.object(auth_router, "RTR_ALLOWED_ORIGINS", (TEST_ORIGIN,)))
    test.enterContext(patch.object(rtr_service, "JWT_ACCESS_TOKEN_EXPIRE_MINUTES", 60))
    test.enterContext(patch.dict(app.dependency_overrides, {
        get_db: test_db,
        auth_router.get_rtr_session_factory: lambda: sessions,
    }))
