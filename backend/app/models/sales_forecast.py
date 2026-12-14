from datetime import date
from decimal import Decimal
from app.database import Base, MYSQL_OPTIONS

from sqlalchemy import Date, String, Numeric, ForeignKey, ForeignKeyConstraint
from sqlalchemy.orm import Mapped, mapped_column


class SalesForecast(Base):
    __tablename__ = "sales_forecast"

    base_date: Mapped[date] = mapped_column(Date, primary_key=True, comment="예측 기준 날짜")
    item_code: Mapped[str] = mapped_column(String(6), primary_key=True)
    kind_code: Mapped[str] = mapped_column(String(2), primary_key=True)
    client_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("client.client_id", name="fk_sales_forecast_client"),
        primary_key=True,
    )
    target_date: Mapped[date] = mapped_column(Date, primary_key=True, comment="예측 대상 날짜")
    pred_qty: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, comment="예측 주문량(kg)")

    __table_args__ = (
        ForeignKeyConstraint(
            ["item_code", "kind_code"], ["product.item_code", "product.kind_code"],
            name="fk_sales_forecast_product",
        ),
        dict(MYSQL_OPTIONS),
    )

    def __str__(self):
        return (
            f"기준일: {self.base_date}\n거래처: {self.client_id}\n"
            f"대상일: {self.target_date}\n품목/품종: {self.item_code}/{self.kind_code}\n"
            f"예측 주문량: {self.pred_qty}"
        )