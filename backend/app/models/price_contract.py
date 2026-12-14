from sqlalchemy import (
    CheckConstraint, Column, Date, DateTime, Enum, ForeignKey, String, UniqueConstraint,
)

from app.database import Base


class PriceContract(Base):
    __tablename__ = "price_contract"

    contract_id = Column(String(20), primary_key=True)
    client_id = Column(String(10), ForeignKey("client.client_id"), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    status = Column(Enum("초안", "확정"), nullable=False, server_default="초안")
    confirmed_by = Column(
        String(10), ForeignKey("account.account_id", ondelete="SET NULL"), nullable=True
    )
    confirmed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("client_id", "start_date", name="uq_contract_client_start"),
        CheckConstraint("end_date >= start_date", name="chk_contract_date"),
        CheckConstraint(
            "status = '초안' OR confirmed_at IS NOT NULL", name="chk_contract_confirmed"
        ),
    )
