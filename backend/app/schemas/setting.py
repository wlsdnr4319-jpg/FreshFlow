from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator
from pydantic.json_schema import SkipJsonSchema

Rate = Annotated[Decimal, Field(ge=0, max_digits=5, decimal_places=4, allow_inf_nan=False)]
SafetyRate = Annotated[Rate, Field(le=1)]
RateResponse = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]


class SettingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # A default factory permits omission without publishing a null default.
    base_margin: Rate | SkipJsonSchema[None] = Field(default_factory=lambda: None)
    min_margin: Rate | SkipJsonSchema[None] = Field(default_factory=lambda: None)
    safety_rate: SafetyRate | SkipJsonSchema[None] = Field(default_factory=lambda: None)

    @field_validator("*", mode="before")
    @classmethod
    def validate_supplied_rate(cls, value):
        if value is None or isinstance(value, bool):
            raise ValueError("비율에는 null 또는 불리언을 입력할 수 없습니다")
        return value


class SettingResponse(BaseModel):
    base_margin: RateResponse
    min_margin: RateResponse
    safety_rate: RateResponse
    contract_start: date
    contract_cycle_days: int
    base_date: date


class BaseDateChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_date: date


class BaseDateDiscardResult(BaseModel):
    base_date: date
    lots_discarded: int
    discarded_qty: int


class BaseDateChangeResult(BaseDateDiscardResult):
    drafts_created: int
    # 시연 DB 에서만 0 이 아님: 넘긴 날들의 시연 데이터를 들인 결과
    contracts_confirmed: int = 0
    lots_added: int = 0
    orders_added: int = 0
    orders_shipped: int = 0
    ship_failed: int = 0
