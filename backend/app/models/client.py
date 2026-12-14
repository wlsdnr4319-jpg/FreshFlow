# models/client.py

from sqlalchemy import Column, String, Date, Numeric
from sqlalchemy.dialects.mysql import TINYINT
from app.database import Base


# ==============================
# 거래처 정보 모델
# ==============================

class Client(Base):
    
    __tablename__ = "client"
    
    client_id = Column(
        String(10),
        primary_key=True
    )
    
    name = Column(
        String(50),
        nullable=False
    )
    
    manager = Column(
        String(30),
        nullable=False
    )
    
    phone = Column(
        String(20),
        nullable=False
    )
    
    address = Column(
        String(200),
        nullable=False
    )
    
    margin_adj = Column(
        Numeric(5, 4),
        nullable=False,
        server_default="0.0000"
    )
    
    active = Column(
        TINYINT(display_width=1),
        nullable=False,
        server_default="1"
    )
    
    created_date = Column(
        Date,
        nullable=False
    )
    
    
