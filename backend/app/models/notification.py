from sqlalchemy import Boolean, Column, DateTime, Enum, Index, Integer, String, text

from app.database import Base


class Notification(Base):
    __tablename__ = "notification"

    notification_id = Column(Integer, primary_key=True, autoincrement=True)
    target_role = Column(Enum("admin", "user"), nullable=False)
    target_client_id = Column(String(10), nullable=True)
    event_type = Column(String(30), nullable=False)
    order_id = Column(String(20), nullable=False)
    message = Column(String(255), nullable=False)
    is_read = Column(Boolean, nullable=False, default=False, server_default=text("0"))
    created_at = Column(
        DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    __table_args__ = (
        Index(
            "idx_notification_target_read",
            "target_role",
            "target_client_id",
            "is_read",
            "notification_id",
        ),
    )
