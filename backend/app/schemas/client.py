from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, SecretStr, StringConstraints, field_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Manager = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Active = Annotated[int, Field(strict=True, ge=0, le=1)]
Margin = Annotated[Decimal, Field(max_digits=5, decimal_places=4)]
MarginResponse = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]


def _validate_password(value: SecretStr) -> SecretStr:
    if not 1 <= len(value.get_secret_value().encode("utf-8")) <= 72:
        raise ValueError("비밀번호는 UTF-8 기준 1~72바이트여야 합니다")
    return value


class ClientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    manager: Manager
    phone: Phone
    address: Address
    login_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    password: SecretStr
    margin_adj: Margin

    _password_bytes = field_validator("password")(_validate_password)


class ClientUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    manager: Manager | None = None
    phone: Phone | None = None
    address: Address | None = None
    margin_adj: Margin | None = None
    active: Active | None = None

    @field_validator("*", mode="before")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("null을 입력할 수 없습니다")
        return value


class ClientPasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_password: SecretStr

    _password_bytes = field_validator("new_password")(_validate_password)


class ClientRecord(BaseModel):
    client_id: str
    name: str
    login_id: str | None
    margin_adj: MarginResponse
    active: int
    created_date: date


class ClientListItem(ClientRecord):
    manager: str
    phone: str
    address: str
    order_count: int
    applied_margin: MarginResponse
    first_order_date: date | None
    record_days: int


class ClientCreated(ClientRecord):
    contract_id: str
