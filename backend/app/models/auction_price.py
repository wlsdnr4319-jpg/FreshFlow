from sqlalchemy import Column, Date, ForeignKeyConstraint, Index, Integer, String

from app.database import Base


class AuctionPrice(Base):
    __tablename__ = "auction_price"

    item_code = Column(String(6), primary_key=True)
    kind_code = Column(String(2), primary_key=True)
    price_date = Column(Date, primary_key=True)
    price = Column(Integer, nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["item_code", "kind_code"],
            ["product.item_code", "product.kind_code"],
            name="fk_auction_price_product",
        ),
        Index("idx_auction_price_date", "price_date"),
    )
