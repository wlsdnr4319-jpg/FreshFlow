from datetime import date
from decimal import Decimal
from app.database import Base, MYSQL_OPTIONS
from sqlalchemy import (
    Date,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.dialects.mysql import TINYINT
from sqlalchemy.orm import Mapped, mapped_column

class PriceForecast(Base):
    __tablename__ = "price_forecast"

    base_date: Mapped[date] = mapped_column(Date, primary_key=True, comment="예측 기준 날짜")
    item_code: Mapped[str] = mapped_column(String(6), primary_key=True)
    kind_code: Mapped[str] = mapped_column(String(2), primary_key=True)
    pred_price: Mapped[int] = mapped_column(Integer, nullable=False, comment="2주차 평균 경락가 예측")
    buffer_rate: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False, comment="위험 완충 비율")
    use_model: Mapped[int] = mapped_column(TINYINT(1), nullable=False, comment="1=모델, 0=P7")
    volatile: Mapped[int] = mapped_column(TINYINT(1), nullable=False, server_default=text("0"))
    model_version: Mapped[str] = mapped_column(String(30), nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["item_code", "kind_code"], ["product.item_code", "product.kind_code"],
            name="fk_price_forecast_product",
        ),
        dict(MYSQL_OPTIONS),
    )

    def __str__(self):
        return (
            f"기준일: {self.base_date}\n품목/품종: {self.item_code}/{self.kind_code}\n"
            f"예측가격: {self.pred_price}\n완충 비율: {self.buffer_rate}\n모델: {self.model_version}"
        )
