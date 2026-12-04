import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import delete, insert, select

ML_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = ML_DIR.parent
MODEL_PATH = ML_DIR / "sales_forecast_lgbm.pkl"

sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.database import engine
from app.models.sales_forecast import SalesForecast
from app.models.setting import Setting

SOURCE_DIRS = {
    "produce_dev": PROJECT_ROOT / "data",
    "produce_demo_1210": PROJECT_ROOT / "data_demo",
}
DATA_DIR = SOURCE_DIRS.get(engine.url.database)


# 기존 노트북에서 모델 학습에 사용한 명절 특성입니다.
HOLIDAYS = pd.to_datetime([
    "2024-02-10", "2024-09-17", "2025-01-29",
    "2025-10-06", "2026-02-17", "2026-09-25",
])
HOLIDAY_PRE_DAYS = {
    holiday - pd.Timedelta(days=days)
    for holiday in HOLIDAYS
    for days in range(1, 8)
}


def read_input_data(data_dir: Path = DATA_DIR):
    order_files = sorted(data_dir.glob("거래처*_주문내역.csv"))
    if not order_files:
        raise FileNotFoundError(f"주문 CSV가 없습니다. 위치 {data_dir}")

    orders = pd.concat([
        pd.read_csv(
            file,
            encoding="utf-8-sig",
            dtype={"client_id": str, "item_code": str, "kind_code": str},
        )
        for file in order_files
    ], ignore_index=True)

    clients = pd.read_csv(
        data_dir / "가상_거래처.csv",
        encoding="utf-8-sig",
        dtype={"client_id": str},
    )
    return orders, clients


def build_features(qty):
    """기존 모델이 학습한 입력 특성을 주문 수량에서 만듭니다."""
    features = pd.DataFrame(index=qty.index)
    weeks = (7, 14, 21, 28, 35, 42, 49, 56)
    weekly_lags = pd.concat([qty.shift(days) for days in weeks], axis=1)

    for index, days in enumerate(weeks[:4]):
        features[f"lag{days}"] = weekly_lags.iloc[:, index]

    features["wd_mean4"] = weekly_lags.iloc[:, :4].mean(axis=1)
    features["wd_mean8"] = weekly_lags.mean(axis=1)
    features["wd_nz8"] = (weekly_lags > 0).mean(axis=1)

    lag7 = qty.shift(7)
    features["mean28"] = lag7.rolling(28, min_periods=7).mean()
    features["std28"] = lag7.rolling(28, min_periods=7).std().fillna(0)
    features["mean91"] = lag7.rolling(91, min_periods=14).mean()
    features["nz28"] = (lag7 > 0).rolling(28, min_periods=7).mean()
    features["nz_mean91"] = (
        lag7.replace(0, np.nan).rolling(91, min_periods=3).mean().fillna(0)
    )

    dates = qty.index
    features["dow"] = dates.day_of_week
    features["month"] = dates.month
    features["is_sunday"] = (dates.day_of_week == 6).astype(int)
    features["doy_sin"] = np.sin(2 * np.pi * dates.day_of_year / 365.25)
    features["doy_cos"] = np.cos(2 * np.pi * dates.day_of_year / 365.25)
    features["is_holiday_week"] = dates.isin(HOLIDAY_PRE_DAYS).astype(int)
    return features.astype(float)


def predict_sales(orders, clients, base_date, bundle):
    today = pd.Timestamp(base_date)
    orders = orders.loc[orders["status"] != "취소"].copy()
    orders["order_date"] = pd.to_datetime(orders["order_date"], errors="raise")
    orders = orders.loc[orders["order_date"] <= today]

    first_orders = (
        orders.loc[orders["order_date"] < today]
        .groupby("client_id")["order_date"].min()
    )
    record_days = (today - first_orders).dt.days
    eligible = record_days.loc[record_days >= bundle["min_record_days"]]
    eligible_clients = set(eligible.index) & set(clients["client_id"])
    excluded_clients = sorted(set(clients["client_id"]) - eligible_clients)

    future_dates = pd.date_range(
        today + pd.Timedelta(days=1),
        periods=bundle["horizon_days"],
        freq="D",
    )
    frames = []

    eligible_orders = orders.loc[orders["client_id"].isin(eligible_clients)]
    for client_id, client_orders in eligible_orders.groupby("client_id"):
        dates = pd.date_range(client_orders["order_date"].min(), future_dates[-1], freq="D")
        quantities = (
            client_orders.groupby(["order_date", "item_code", "kind_code"])["qty"]
            .sum()
            .unstack(["item_code", "kind_code"])
            .reindex(dates)
            .fillna(0)
            .astype(float)
        )

        for (item_code, kind_code), qty in quantities.items():
            features = build_features(qty).loc[future_dates].copy()
            features["client_id"] = client_id
            features["item_code"] = item_code
            features["kind_code"] = kind_code
            features["sku"] = f"{item_code}/{kind_code}"
            features["target_date"] = future_dates.date
            frames.append(features)

    if not frames:
        raise ValueError("이 기준일에 예측할 수 있는 거래처와 품종이 없습니다.")

    result = pd.concat(frames, ignore_index=True)
    model_input = result[bundle["feature_cols"]].copy()

    for col in bundle["cat_features"]:
        model_input[col] = pd.Categorical(
            model_input[col], categories=bundle["cat_categories"][col]
        )

    predictions = bundle["model"].predict(model_input)
    if not np.isfinite(predictions).all():
        raise ValueError("예측 결과에 유효하지 않은 수량이 있습니다.")

    predictions = np.clip(predictions, 0, None)
    predictions[result["is_sunday"].eq(1).to_numpy()] = 0
    result["pred_qty"] = np.round(predictions, 2)
    result["base_date"] = base_date

    keys = ["base_date", "client_id", "item_code", "kind_code", "target_date"]
    return result[keys + ["pred_qty"]].sort_values(keys), excluded_clients


def save_predictions(result, base_date, *, check_setting_date=True):
    table = SalesForecast.__table__
    rows = result.to_dict("records")

    # 같은 기준일의 결과를 한 트랜잭션에서 교체합니다.
    with engine.begin() as conn:
        current_date = conn.scalar(
            select(Setting.base_date).where(Setting.id == 1).with_for_update()
        )
        if check_setting_date and current_date != base_date:
            raise ValueError("setting.base_date가 바뀌었습니다. 예측을 다시 실행하세요.")

        conn.execute(delete(table).where(table.c.base_date == base_date))
        for start in range(0, len(rows), 500):
            conn.execute(insert(table), rows[start:start + 500])


def main():
    parser = argparse.ArgumentParser(description="판매량 7일 예측 및 MySQL 저장")
    expected_dir = DATA_DIR.name if DATA_DIR is not None else None
    parser.add_argument("--data-dir", choices=["data", "data_demo"], default=expected_dir)
    parser.add_argument("--base-date", type=date.fromisoformat, help="기준일 YYYY-MM-DD")
    parser.add_argument("--from-date", type=date.fromisoformat, help="일괄 적재 시작일 YYYY-MM-DD")
    parser.add_argument("--to-date", type=date.fromisoformat, help="일괄 적재 종료일 YYYY-MM-DD")
    parser.add_argument("--apply", action="store_true", help="MySQL에 실제 저장")
    args = parser.parse_args()

    if args.data_dir is None:
        parser.error("DB_NAME을 produce_dev 또는 produce_demo_1210으로 설정하거나 --data-dir을 지정하세요.")
    if args.apply and args.data_dir != expected_dir:
        parser.error("DB_NAME을 produce_dev 또는 produce_demo_1210으로 설정하고 --data-dir과 일치시켜 주세요.")

    if args.from_date or args.to_date:
        if not (args.from_date and args.to_date):
            parser.error("--from-date와 --to-date는 함께 지정해야 합니다.")
        if args.base_date is not None:
            parser.error("--base-date와 --from-date/--to-date는 동시에 지정할 수 없습니다.")
        if args.from_date > args.to_date:
            parser.error("--from-date는 --to-date보다 늦을 수 없습니다.")

        orders, clients = read_input_data(PROJECT_ROOT / args.data_dir)
        bundle = joblib.load(MODEL_PATH)

        total_rows = 0
        day_count = 0
        cur = args.from_date
        while cur <= args.to_date:
            result, _ = predict_sales(orders, clients, cur, bundle)
            if args.apply:
                save_predictions(result, cur, check_setting_date=False)
            total_rows += len(result)
            day_count += 1
            cur += timedelta(days=1)

        action_label = "저장 완료" if args.apply else "미리보기 완료. 저장하려면 --apply를 사용하세요."
        print(
            f"{engine.url.database}.sales_forecast / {args.from_date} ~ {args.to_date} "
            f"({day_count}일) / 총 {total_rows:,}건 / {action_label}"
        )
        return
    with engine.connect() as conn:
        configured_date = conn.scalar(select(Setting.base_date).where(Setting.id == 1))

    base_date = args.base_date or configured_date
    if base_date is None:
        parser.error("setting에 기준일을 등록하거나 --base-date로 미리보기 날짜를 지정하세요.")
    if args.apply and base_date != configured_date:
        parser.error("저장하려면 setting.base_date가 예측 기준일과 같아야 합니다.")

    orders, clients = read_input_data(PROJECT_ROOT / args.data_dir)
    bundle = joblib.load(MODEL_PATH)
    result, excluded_clients = predict_sales(orders, clients, base_date, bundle)

    print(f"{engine.url.database}.sales_forecast / 기준일 {base_date} / {len(result):,}건")
    print("예측 제외 거래처", ", ".join(excluded_clients) or "없음")
    print(result.head().to_string(index=False))

    if args.apply:
        save_predictions(result, base_date)
        print("저장 완료")
    else:
        print("미리보기 완료. 저장하려면 --apply를 사용하세요.")


if __name__ == "__main__":
    main()