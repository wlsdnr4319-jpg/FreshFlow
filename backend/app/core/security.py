# core/security.py

import jwt

from datetime import datetime, timedelta, timezone
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import(
    JWT_SECRET_KEY,
    JWT_ALGORITHM,
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES
)


# ==============================
# 비밀번호 해싱 알고리즘 설정
# ==============================

password_hasher = PasswordHash((BcryptHasher(),))


# ==============================
# 비밀번호 해싱
# ==============================

def hash_password(password: str) -> str:
    
    if len(password.encode("utf-8")) > 72:
        raise ValueError("비밀번호는 72바이트를 초과할 수 없습니다.")
    
    return password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    if len(password.encode("utf-8")) > 72:
        return False

    try:
        return password_hasher.verify(password, hashed_password)
    except (UnknownHashError, ValueError):
        return False


# ==============================
# JWT 액세스 토큰 생성
# ==============================

def create_access_token(data: dict) -> str:
    
    payload = data.copy()
    
    now = datetime.now(timezone.utc)
    
    expire = now + timedelta(
        minutes=JWT_ACCESS_TOKEN_EXPIRE_MINUTES
    )
    
    payload.update({
        "iat": now,
        "exp": expire
    })
    
    return jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM
    )


# ==============================
# JWT 액세스 토큰 검증
# ==============================

def decode_access_token(token: str) -> dict | None:
    
    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub"]}
        )
        
        return payload
    
    except InvalidTokenError:
        return None
    


