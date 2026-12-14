# models/account.py

from sqlalchemy import Column, String, DateTime, Enum, ForeignKey, CheckConstraint, text

from app.database import Base


# ==============================
# 통합 로그인 계정 모델
# ==============================

class Account(Base):
    
    __tablename__ = "account"
    
    account_id = Column(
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
    
    role = Column(
        Enum("admin", "user"),
        nullable=False
    )
    
    name = Column(
        String(30),
        nullable=False
    )
    
    client_id = Column(
        String(10),
        ForeignKey("client.client_id"),
        unique=True,
        nullable=True
    )
    
    created_at = Column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    
    # 관리자 및 거래처 계정 제약조건
    __table_args__ = (
        CheckConstraint(
            "(`role` = 'admin' AND client_id IS NULL) OR "
            "(`role` = 'user' AND client_id IS NOT NULL)",
            name="chk_account_role_client"
        ),
    )


