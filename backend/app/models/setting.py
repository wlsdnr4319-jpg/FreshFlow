from sqlalchemy import CheckConstraint, Column, Date, DECIMAL, Numeric
from sqlalchemy.dialects.mysql import TINYINT

from app.database import Base


class Setting(Base):
    __tablename__ = "setting"

    id = Column(TINYINT, primary_key=True, autoincrement=False, server_default="1")
    base_margin = Column(Numeric(5, 4), nullable=False, server_default="0.2500")
    min_margin = Column(Numeric(5, 4), nullable=False, server_default="0.1000")
    safety_rate = Column(DECIMAL(5, 4), nullable=False, server_default="0.0500")
    contract_start = Column(Date, nullable=False)
    base_date = Column(Date, nullable=False)

    __table_args__ = (CheckConstraint("id = 1", name="chk_setting_id"),)
