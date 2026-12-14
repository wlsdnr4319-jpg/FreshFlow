# core/config.py

import os
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import load_dotenv


# ==============================
# 환경변수 파일 불러오기
# ==============================

BASE_DIR = Path(__file__).resolve().parents[1]  # app 폴더 경로

load_dotenv(BASE_DIR / ".env")                  # .env 파일 불러오기


# ==============================
# JWT 인증 설정
# ==============================

# JWT 비밀키
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")

# JWT 서명 알고리즘
JWT_ALGORITHM = os.getenv(
    "JWT_ALGORITHM", "HS256"
)

# Access Token 유효시간 (60분)
JWT_ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "60")
)

# ==============================
# RTR 및 세션 설정
# ==============================

# Refresh Token 유효시간 (120분)
JWT_REFRESH_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("JWT_REFRESH_TOKEN_EXPIRE_MINUTES", "120")
)

# 로그인 세션 절대 최대 유효시간 (240분)
JWT_SESSION_MAX_MINUTES = int(
    os.getenv("JWT_SESSION_MAX_MINUTES", "240")
)

# Keep production cookies secure unless local HTTP is explicitly selected.
RTR_ENV = os.getenv("RTR_ENV", "production")
if RTR_ENV not in {"local", "production"}:
    raise ValueError("RTR_ENV must be local or production")

RTR_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def _rtr_allowed_origins(value: str) -> tuple[str, ...]:
    origins = tuple(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))
    for origin in origins:
        try:
            url = urlsplit(origin)
            if (
                "*" in origin
                or not url.hostname
                or url.username is not None
                or origin != f"{url.scheme}://{url.netloc}"
                or url.scheme not in ("http", "https")
                or (url.port is not None and url.port == 0)
                or (RTR_ENV == "production" and url.scheme != "https")
                or (RTR_ENV == "local" and url.hostname not in RTR_LOOPBACK_HOSTS)
            ):
                raise ValueError
        except ValueError:
            raise ValueError("RTR_ALLOWED_ORIGINS must contain exact origins allowed for RTR_ENV") from None
    return origins


RTR_ALLOWED_ORIGINS = _rtr_allowed_origins(os.getenv("RTR_ALLOWED_ORIGINS", ""))
