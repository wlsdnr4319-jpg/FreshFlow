from sqlalchemy import (
    BigInteger,
    Column,
    Date,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
)

from app.database import Base


class DailySales(Base):
    __tablename__ = "daily_sales"

    item_code = Column(String(6), primary_key=True)
    kind_code = Column(String(2), primary_key=True)
    sales_date = Column(Date, primary_key=True)
    sold_qty = Column(Integer, nullable=False, server_default="0")
    sales_amount = Column(BigInteger, nullable=False, server_default="0")
    discarded_qty = Column(Integer, nullable=False, server_default="0")
    end_stock_qty = Column(Integer, nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["item_code", "kind_code"],
            ["product.item_code", "product.kind_code"],
            name="fk_daily_sales_product",
        ),
        Index("idx_daily_sales_date", "sales_date"),
    )
