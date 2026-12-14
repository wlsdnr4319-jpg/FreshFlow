"""개발용 DB 예측값 (모델 결과가 나오기 전 임시). 기준 날짜의 price_forecast·sales_forecast 를 채운다.

shortcut: 모델 없이 계산한 값이다. 대윤 님 모델 결과(가격예측.csv 등)가 나오면 그걸로 바꾼다.
- 가격: 최근 7일 경락가가 있는 품종 → pred_price = 최근 7일 평균, use_model 0(= P7 대체), 완충분 0, 변동 큼 0
- 판매: 거래처·품종별 최근 28일 (취소 아닌) 주문량 합 ÷ 28 → 다음 7일 같은 값
build_demo_db.py 가 마지막에 부른다. 모델 가격 예측(ml/run_price_forecast.py)이 이미 있으면 가격은 그대로 둔다
"""
import sys
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import delete, func, insert, select  # noqa: E402

from app.database import engine  # noqa: E402
from app.models import AuctionPrice, CustomerOrder, OrderLine, Setting  # noqa: E402
from app.models.price_forecast import PriceForecast  # noqa: E402
from app.models.sales_forecast import SalesForecast  # noqa: E402

with engine.begin() as db:
    base = db.execute(select(Setting.base_date)).scalar_one()
    has_model = db.execute(select(PriceForecast.item_code).where(
        PriceForecast.base_date == base, PriceForecast.model_version != "dev-naive-p7").limit(1)).first()
    if not has_model:
        db.execute(delete(PriceForecast).where(PriceForecast.base_date == base))
    db.execute(delete(SalesForecast).where(SalesForecast.base_date == base))

    p7 = db.execute(
        select(AuctionPrice.item_code, AuctionPrice.kind_code, func.avg(AuctionPrice.price))
        .where(AuctionPrice.price_date > base - timedelta(days=7), AuctionPrice.price_date <= base)
        .group_by(AuctionPrice.item_code, AuctionPrice.kind_code)
    ).all()
    prices = [] if has_model else [
        dict(base_date=base, item_code=i, kind_code=k, pred_price=round(avg), buffer_rate=Decimal("0"),
             use_model=0, volatile=0, model_version="dev-naive-p7") for i, k, avg in p7]
    if prices:
        db.execute(insert(PriceForecast), prices)

    qty = db.execute(
        select(CustomerOrder.client_id, OrderLine.item_code, OrderLine.kind_code, func.sum(OrderLine.qty))
        .join(OrderLine, OrderLine.order_id == CustomerOrder.order_id)
        .where(CustomerOrder.status != "취소", CustomerOrder.order_date > base - timedelta(days=28),
               CustomerOrder.order_date <= base)
        .group_by(CustomerOrder.client_id, OrderLine.item_code, OrderLine.kind_code)
    ).all()
    sales = [dict(base_date=base, item_code=i, kind_code=k, client_id=c, target_date=base + timedelta(days=d),
                  pred_qty=(Decimal(total) / 28).quantize(Decimal("0.01")))
             for c, i, k, total in qty for d in range(1, 8)]
    db.execute(insert(SalesForecast), sales)
    print(f"base_date {base}: price_forecast {'모델 값 유지' if has_model else len(prices)}, sales_forecast {len(sales)}")
