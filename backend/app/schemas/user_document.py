from datetime import date
from typing import Literal

from pydantic import BaseModel

ContractState = Literal["진행 중", "종료", "예정"]


class UserContractSummary(BaseModel):
    contract_id: str
    start_date: date
    end_date: date
    state: ContractState
    item_count: int  # 이 계약에 줄이 있는 품종 수 (중단 포함)


class UserContractPrice(BaseModel):
    valid_from: date
    unit_price: int
    is_active: int


class UserContractItem(BaseModel):
    item_code: str
    kind_code: str
    item_name: str
    kind_name: str
    category: str
    unit_price: int  # as_of 기준 값
    is_active: int
    history: list[UserContractPrice]  # valid_from 오름차순, 첫 줄 = 계약 시작 때 값


class UserContractDetail(BaseModel):
    contract_id: str
    client_name: str
    start_date: date
    end_date: date
    state: ContractState
    as_of: date  # 계약가 기준일: 진행 중이면 오늘, 끝났으면 끝난 날, 예정이면 시작일
    items: list[UserContractItem]
