from sqlalchemy import Column, String
from sqlalchemy.dialects.mysql import TINYINT

from app.database import Base


class Product(Base):
    __tablename__ = "product"

    item_code = Column(String(6), primary_key=True)
    kind_code = Column(String(2), primary_key=True)
    item_name = Column(String(20), nullable=False)
    kind_name = Column(String(30), nullable=False)
    category = Column(String(10), nullable=False)
    unit = Column(String(5), nullable=False, server_default="kg")
    shelf_days = Column(TINYINT, nullable=False)
    market = Column(String(10), nullable=False)
    rank_code = Column(String(2), nullable=False)
