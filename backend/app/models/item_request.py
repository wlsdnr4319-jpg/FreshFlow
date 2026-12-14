from sqlalchemy import Column, DateTime, Enum, ForeignKey, ForeignKeyConstraint, Index, Integer, String

from app.database import Base


# 거래처가 계약에 없는 품종을 넣어 달라고 요청한 기록 (API 51~54)
class ItemRequest(Base):
    __tablename__ = "item_request"

    request_id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(String(10), ForeignKey("client.client_id"), nullable=False)
    item_code = Column(String(6), nullable=False)
    kind_code = Column(String(2), nullable=False)
    memo = Column(String(200), nullable=True)  # 거래처가 남긴 말 (필요한 양·시기 등)
    status = Column(Enum("요청", "반영", "거절"), nullable=False, server_default="요청")
    requested_at = Column(DateTime, nullable=False)
    handled_by = Column(String(10), ForeignKey("account.account_id", ondelete="SET NULL"), nullable=True)
    handled_at = Column(DateTime, nullable=True)
    reply = Column(String(200), nullable=True)  # 담당자 답 (거절 사유 등)

    __table_args__ = (
        ForeignKeyConstraint(
            ["item_code", "kind_code"], ["product.item_code", "product.kind_code"], name="fk_item_request_product"
        ),
        Index("ix_item_request_client_status", "client_id", "status"),
        Index("ix_item_request_status", "status", "requested_at"),
    )
