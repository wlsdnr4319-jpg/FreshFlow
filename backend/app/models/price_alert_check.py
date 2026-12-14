from datetime import date, datetime
from app.database import Base, MYSQL_OPTIONS
from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column


class PriceAlertCheck(Base):
    __tablename__ = "price_alert_check"

    contract_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    item_code: Mapped[str] = mapped_column(String(6), primary_key=True)
    kind_code: Mapped[str] = mapped_column(String(2), primary_key=True)
    valid_from: Mapped[date] = mapped_column(Date, primary_key=True, comment="계약 줄 적용 시작일")
    checked_by: Mapped[str | None] = mapped_column(
        String(10),
        ForeignKey("account.account_id", name="fk_price_alert_check_account", ondelete="SET NULL"),
        nullable=True, comment="확인한 관리자",
    )
    checked_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(),
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["contract_id", "item_code", "kind_code", "valid_from"],
            [
                "price_contract_line.contract_id", "price_contract_line.item_code",
                "price_contract_line.kind_code", "price_contract_line.valid_from",
            ],
            name="fk_price_alert_check_contract_line",
        ),
        dict(MYSQL_OPTIONS),
    )

    def __str__(self):
        return (
            f"계약번호: {self.contract_id}\n품목/품종: {self.item_code}/{self.kind_code}\n"
            f"확인자: {self.checked_by}\n확인시각: {self.checked_at}"
        )
