from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
)

from app.database import Base


class InventoryLot(Base):
    __tablename__ = "inventory_lot"

    lot_id = Column(String(20), primary_key=True)
    item_code = Column(String(6), nullable=False)
    kind_code = Column(String(2), nullable=False)
    auction_date = Column(Date, nullable=False)
    expire_date = Column(Date, nullable=False)
    in_qty = Column(Integer, nullable=False)
    in_price = Column(Integer, nullable=False)
    total_amount = Column(BigInteger, nullable=False)
    current_qty = Column(Integer, nullable=False)
    discarded_qty = Column(Integer, nullable=False, server_default="0")
    discarded_date = Column(Date, nullable=True)

    __table_args__ = (
        ForeignKeyConstraint(
            ["item_code", "kind_code"],
            ["product.item_code", "product.kind_code"],
            name="fk_inventory_lot_product",
        ),
        Index("idx_inventory_lot_item_expire", "item_code", "kind_code", "expire_date"),
        CheckConstraint(
            "in_qty > 0 AND current_qty >= 0 AND discarded_qty >= 0 "
            "AND current_qty + discarded_qty <= in_qty",
            name="chk_inventory_lot_qty",
        ),
    )
