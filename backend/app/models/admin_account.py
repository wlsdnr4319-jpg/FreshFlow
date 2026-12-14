# models/admin_account.py

from sqlalchemy import Column, String, DateTime, func
from app.database import Base


# ==============================
# 관리자 계정 모델
# ==============================

class AdminAccount(Base):
    
    __tablename__ = "admin_account"
    
    admin_id = Column(
        String(10),
        primary_key=True
    )
    
    login_id = Column(
        String(30),
        unique=True,
        nullable=False
    )
    
    password_hash = Column(
        String(255),
        nullable=False
    )
    
    name = Column(
        String(30),
        nullable=False
    )
    
    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now()
    )

