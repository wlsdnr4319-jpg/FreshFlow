from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, String
from sqlalchemy.dialects.mysql import BINARY, DATETIME

from app.database import Base


class AuthSession(Base):
    __tablename__ = "auth_session"

    session_id = Column(BINARY(16), primary_key=True)
    account_id = Column(
        String(10), ForeignKey("account.account_id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DATETIME(fsp=6), nullable=False)
    absolute_expires_at = Column(DATETIME(fsp=6), nullable=False)
    last_refreshed_at = Column(DATETIME(fsp=6), nullable=True)
    revoked_at = Column(DATETIME(fsp=6), nullable=True)
    revocation_reason = Column(String(24), nullable=True)

    __table_args__ = (
        Index("idx_auth_session_account_revoked", "account_id", "revoked_at"),
        Index("idx_auth_session_absolute_expires", "absolute_expires_at"),
        CheckConstraint("absolute_expires_at > created_at", name="chk_auth_session_expiry"),
        CheckConstraint(
            "last_refreshed_at IS NULL OR "
            "(last_refreshed_at >= created_at AND last_refreshed_at < absolute_expires_at)",
            name="chk_auth_session_refreshed_at",
        ),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name="chk_auth_session_revoked_at",
        ),
        CheckConstraint(
            "(revoked_at IS NULL AND revocation_reason IS NULL) OR "
            "(revoked_at IS NOT NULL AND revocation_reason IS NOT NULL)",
            name="chk_auth_session_revocation_pair",
        ),
        CheckConstraint(
            "revocation_reason IS NULL OR revocation_reason IN "
            "('logout', 'token_reuse', 'client_disabled', 'password_reset')",
            name="chk_auth_session_revocation_reason",
        ),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4",
         "mysql_collate": "utf8mb4_unicode_ci"},
    )
