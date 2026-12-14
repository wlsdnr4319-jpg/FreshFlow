# schemas/user.py

from pydantic import BaseModel, Field, ConfigDict, field_validator
from datetime import date
from typing import Literal


# ==============================
# 로그인 요청
# ==============================

class LoginRequest(BaseModel):

    login_id: str = Field(min_length=1, max_length=30)
    password: str = Field(min_length=1, max_length=72)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:

        if len(value.encode("utf-8")) > 72:
            raise ValueError("비밀번호는 72바이트를 초과할 수 없습니다.")

        return value


# ==============================
# 계정 정보 응답
# ==============================

class Account(BaseModel):

    account_id: str
    role: Literal["admin", "user"]
    name: str
    client_id: str | None
    client_name: str | None = None

    model_config = ConfigDict(from_attributes=True)


class AccountMe(Account):
    base_date: date


# ==============================
# 로그인 성공 및 JWT 토큰 응답
# ==============================

class AccessTokenResponse(BaseModel):

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class LoginResponse(AccessTokenResponse):
    account: Account


# ==============================
# 비밀번호 변경 요청
# ==============================

class PasswordChangeRequest(BaseModel):

    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("current_password", "new_password")
    @classmethod
    def validate_password(cls, value: str) -> str:

        if len(value.encode("utf-8")) > 72:
            raise ValueError("비밀번호는 72바이트를 초과할 수 없습니다.")

        return value


'''
# 클래스 역할 #

LoginRequest           - 로그인 시 입력받는 데이터
Account                - 관리자 및 거래처 계정 정보
LoginResponse          - 로그인 성공 시 반환할 JWT 및 계정 정보
PasswordChangeRequest  - 비밀번호 변경 시 입력받는 데이터

'''
