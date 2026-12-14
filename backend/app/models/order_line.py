from sqlalchemy import (
    BigInteger,
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
)

from app.database import Base


class OrderLine(Base):
    __tablename__ = "order_line"

    order_id = Column(
        String(20), ForeignKey("customer_order.order_id"), primary_key=True
    )
    line_no = Column(SmallInteger, primary_key=True)
    item_code = Column(String(6), nullable=False)
    kind_code = Column(String(2), nullable=False)
    qty = Column(Integer, nullable=False)
    unit_price = Column(Integer, nullable=False)
    amount = Column(BigInteger, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "order_id", "item_code", "kind_code", name="uq_order_line_order_product"
        ),
        ForeignKeyConstraint(
            ["item_code", "kind_code"],
            ["product.item_code", "product.kind_code"],
            name="fk_order_line_product",
        ),
    )
