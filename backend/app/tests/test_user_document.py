import unittest
from datetime import date
from types import SimpleNamespace

from app.services.user_document_service import _as_of, _state

START, END = date(2026, 11, 30), date(2026, 12, 13)
CONTRACT = SimpleNamespace(start_date=START, end_date=END)


class ContractDateRuleTest(unittest.TestCase):
    """46·47번: 계약 상태와 계약가 기준일 (DB 없이)"""

    def test_running_contract_uses_today(self):
        today = date(2026, 12, 10)
        self.assertEqual(_state(CONTRACT, today), "진행 중")
        self.assertEqual(_as_of(CONTRACT, today), today)

    def test_last_day_is_still_running(self):
        self.assertEqual(_state(CONTRACT, END), "진행 중")

    def test_ended_contract_uses_end_date(self):
        today = date(2026, 12, 20)
        self.assertEqual(_state(CONTRACT, today), "종료")
        self.assertEqual(_as_of(CONTRACT, today), END)

    def test_future_contract_uses_start_date(self):
        today = date(2026, 11, 28)
        self.assertEqual(_state(CONTRACT, today), "예정")
        self.assertEqual(_as_of(CONTRACT, today), START)


if __name__ == "__main__":
    unittest.main()
