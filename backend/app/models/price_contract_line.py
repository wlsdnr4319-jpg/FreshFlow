from sqlalchemy import (
    CheckConstraint, Column, Date, DateTime, ForeignKey, ForeignKeyConstraint,
    Integer, Numeric, String, text,
)
from sqlalchemy.dialects.mysql import TINYINT

from app.database import Base


class PriceContractLine(Base):
    __tablename__ = "price_contract_line"

    contract_id = Column(String(20), ForeignKey("price_contract.contract_id"), primary_key=True)
    item_code = Column(String(6), primary_key=True)
    kind_code = Column(String(2), primary_key=True)
    valid_from = Column(Date, primary_key=True)
    recent_price = Column(Integer, nullable=False)
    pred_price = Column(Integer, nullable=True)
    buffer_rate = Column(Numeric(5, 4), nullable=False, server_default="0.0000")
    base_cost = Column(Integer, nullable=False)
    suggested_price = Column(Integer, nullable=False)
    unit_price = Column(Integer, nullable=False)
    volatile = Column(TINYINT(display_width=1), nullable=False, server_default="0")
    reason = Column(String(200), nullable=True)
    changed_by = Column(
        String(10), ForeignKey("account.account_id", ondelete="SET NULL"), nullable=True
    )
    is_active = Column(TINYINT(display_width=1), nullable=False, server_default="1")
    changed_at = Column(DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    __table_args__ = (
        ForeignKeyConstraint(
            ["item_code", "kind_code"],
            ["product.item_code", "product.kind_code"],
            name="fk_contract_line_product",
        ),
        CheckConstraint(
            "unit_price > 0 AND suggested_price > 0 AND buffer_rate BETWEEN 0 AND 1",
            name="chk_contract_line_price",
        ),
    )
