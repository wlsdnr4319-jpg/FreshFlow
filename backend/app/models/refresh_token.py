from sqlalchemy import CheckConstraint, Column, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.mysql import BIGINT, BINARY, DATETIME, INTEGER

from app.database import Base


class RefreshToken(Base):
    __tablename__ = "refresh_token"

    token_id = Column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    session_id = Column(
        BINARY(16), ForeignKey("auth_session.session_id", ondelete="RESTRICT"), nullable=False
    )
    generation = Column(INTEGER(unsigned=True), nullable=False)
    token_hash = Column(BINARY(32), nullable=False)
    issued_at = Column(DATETIME(fsp=6), nullable=False)
    expires_at = Column(DATETIME(fsp=6), nullable=False)
    used_at = Column(DATETIME(fsp=6), nullable=True)

    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_refresh_token_hash"),
        UniqueConstraint("session_id", "generation", name="uq_refresh_token_session_generation"),
        CheckConstraint("generation >= 1", name="chk_refresh_token_generation"),
        CheckConstraint("expires_at > issued_at", name="chk_refresh_token_expiry"),
        CheckConstraint(
            "used_at IS NULL OR (used_at >= issued_at AND used_at < expires_at)",
            name="chk_refresh_token_used_at",
        ),
        {"mysql_engine": "InnoDB"},
    )
