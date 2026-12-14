from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    text,
)

from app.database import Base


class CustomerOrder(Base):
    __tablename__ = "customer_order"

    order_id = Column(String(20), primary_key=True)
    client_id = Column(String(10), ForeignKey("client.client_id"), nullable=False)
    contract_id = Column(
        String(20), ForeignKey("price_contract.contract_id"), nullable=False
    )
    order_date = Column(Date, nullable=False)
    status = Column(Enum("접수", "출고", "취소"), nullable=False, server_default="접수")
    shipped_date = Column(Date, nullable=True)
    created_at = Column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    __table_args__ = (
        Index("idx_customer_order_client_date", "client_id", "order_date"),
        Index("idx_customer_order_status_date", "status", "order_date"),
        CheckConstraint(
            "(status = '출고' AND shipped_date IS NOT NULL AND shipped_date >= order_date) "
            "OR (status <> '출고' AND shipped_date IS NULL)",
            name="chk_customer_order_shipped",
        ),
    )
