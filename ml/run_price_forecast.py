import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import delete, func, insert, select

ML_DIR = Path(__file__).resolve().parent
ROOT = ML_DIR.parent
MODEL_PATH = ML_DIR / "produce_price_w2_lgbm.pkl"
KEYS = ["item_code", "kind_code"]

sys.path.insert(0, str(ROOT / "backend"))

from app.database import engine
from app.models import AuctionPrice, Setting
from app.models.price_forecast import PriceForecast


def load_prices(data_dir, today):
    prices = pd.read_csv(
        ROOT / data_dir / "마스터.csv",
        encoding="utf-8-sig",
        dtype={"item_code": str, "kind_code": str, "rank_code": str},
        parse_dates=["date"],
    )
    prices = prices.loc[prices["date"] <= today].copy()

    if prices.empty or not prices["price"].gt(0).all():
        raise ValueError("기준일 이전의 유효한 경락가가 필요합니다.")
    if prices.duplicated(KEYS + ["date"]).any():
        raise ValueError("마스터.csv에 날짜·품종이 같은 경락가가 있습니다.")

    return prices.sort_values(KEYS + ["date"]).reset_index(drop=True)


def build_features(prices):
    """기존 노트북에서 모델에 넣었던 입력값을 만듭니다."""
    features = prices.copy()
    grouped = features.groupby(KEYS)["price"]

    features["ma_5"] = grouped.transform(lambda s: s.rolling(5, min_periods=1).mean())
    features["ma_20"] = grouped.transform(lambda s: s.rolling(20, min_periods=3).mean())
    features["std_20"] = grouped.transform(lambda s: s.rolling(20, min_periods=3).std())

    for lag in (1, 5, 20):
        features[f"lag_{lag}"] = grouped.shift(lag)

    features["ratio_vs_ma20"] = features["price"] / features["ma_20"]
    features["ret_5d"] = np.log(features["price"] / features["lag_5"])
    features["ret_20d"] = np.log(features["price"] / features["lag_20"])
    features["vol_20"] = features["std_20"] / features["ma_20"]

    ref = prices[KEYS + ["date", "price"]].rename(
        columns={"date": "ref_date", "price": "price_1y_ago"}
    )
    features["date_1y_ago"] = features["date"] - pd.Timedelta(days=365)
    features = pd.merge_asof(
        features.sort_values("date_1y_ago"),
        ref.sort_values("ref_date"),
        left_on="date_1y_ago",
        right_on="ref_date",
        by=KEYS,
        direction="nearest",
        tolerance=pd.Timedelta(days=7),
    )

    dates = features["date"].dt
    features["ratio_vs_1y_ago"] = features["price"] / features["price_1y_ago"]
    features["month"] = dates.month
    features["dayofweek"] = dates.dayofweek
    features["doy_sin"] = np.sin(2 * np.pi * dates.dayofyear / 365.25)
    features["doy_cos"] = np.cos(2 * np.pi * dates.dayofyear / 365.25)
    return features.sort_values(KEYS + ["date"]).reset_index(drop=True)


def model_prices(rows, bundle):
    inputs = rows[bundle["feature_cols"]].copy()
    for col in bundle["cat_features"]:
        inputs[col] = inputs[col].astype("category")

    return rows["price"].to_numpy() * np.exp(bundle["model"].predict(inputs))


def validation_policy(features, bundle):
    """2025년 검증 구간에서 품종별 모델 사용 여부와 완충률을 계산합니다."""
    samples = []
    validation_end = min(pd.Timestamp("2025-12-31"), features["date"].max())
    last_start = (validation_end - pd.Timedelta(days=14)).to_datetime64()

    for _, group in features.groupby(KEYS, sort=False):
        dates = group["date"].to_numpy()
        prices = group["price"].to_numpy()

        # 예측일로부터 8~14일 뒤의 실제 거래가격을 찾습니다.
        left = np.searchsorted(dates, dates + np.timedelta64(8, "D"))
        right = np.searchsorted(dates, dates + np.timedelta64(14, "D"), side="right")
        counts = right - left
        valid = (
            (dates >= np.datetime64("2025-01-01"))
            & (dates <= last_start)
            & (counts >= 2)
        )
        if not valid.any():
            continue

        sums = np.r_[0.0, prices.cumsum(dtype=float)]
        sample = group.loc[valid].copy()
        sample["actual"] = (sums[right[valid]] - sums[left[valid]]) / counts[valid]

        p7 = group.set_index("date")["price"].rolling("7D").mean()
        sample["p7"] = p7.to_numpy()[valid]
        samples.append(sample)

    if not samples:
        return pd.DataFrame(columns=KEYS + ["model_wins", "model_buffer", "p7_buffer"])

    validation = pd.concat(samples, ignore_index=True)
    validation["model_pred"] = model_prices(validation, bundle)

    for name, column in [("model", "model_pred"), ("p7", "p7")]:
        error = validation["actual"] - validation[column]
        validation[f"{name}_error"] = error.abs()
        validation[f"{name}_ratio"] = error / validation[column]

    by_product = validation.groupby(KEYS)
    errors = by_product[["model_error", "p7_error"]].mean()
    buffers = by_product[["model_ratio", "p7_ratio"]].quantile(0.8).clip(0, 0.30)

    return (
        buffers.rename(columns={"model_ratio": "model_buffer", "p7_ratio": "p7_buffer"})
        .assign(model_wins=errors["model_error"] < errors["p7_error"])
        .reset_index()
    )


def forecast_prices(prices, base_date, bundle):
    today = pd.Timestamp(base_date)
    features = build_features(prices)
    policy = validation_policy(features, bundle)
    latest = features.groupby(KEYS, sort=False).tail(1).copy()

    # P7은 기준일을 포함한 최근 7일 평균 경락가입니다.
    recent = prices.loc[prices["date"] >= today - pd.Timedelta(days=6)]
    p7 = recent.groupby(KEYS)["price"].mean().rename("p7")

    latest = latest.join(p7, on=KEYS).merge(policy, on=KEYS, how="left")
    latest["p7"] = latest["p7"].fillna(latest["price"])

    use_model = ((today - latest["date"]).dt.days <= 7) & latest["model_wins"].eq(True)
    latest["pred_price"] = latest["p7"]

    if use_model.any():
        latest.loc[use_model, "pred_price"] = model_prices(latest.loc[use_model], bundle)

    valid_prices = latest["pred_price"].between(1, 2**31 - 1)
    if not valid_prices.all():
        raise ValueError("예측가격이 MySQL에 저장할 수 있는 범위를 벗어났습니다.")

    buffer = latest["model_buffer"].where(use_model, latest["p7_buffer"]).fillna(0.30)
    latest["base_date"] = base_date
    latest["pred_price"] = latest["pred_price"].round().astype(int)
    latest["buffer_rate"] = buffer.round(4)
    latest["use_model"] = use_model.astype(int)
    latest["volatile"] = buffer.ge(0.30).astype(int)
    latest["model_version"] = MODEL_PATH.stem

    columns = list(PriceForecast.__table__.columns.keys())
    return latest.loc[:, columns]


def save_forecasts(result, base_date, source_latest, *, check_setting_date=True):
    table = PriceForecast.__table__

    with engine.begin() as conn:
        current_date = conn.scalar(
            select(Setting.base_date).where(Setting.id == 1).with_for_update()
        )
        if check_setting_date and current_date != base_date:
            raise ValueError("MySQL의 setting.base_date와 예측 기준일이 다릅니다.")

        db_latest = conn.scalar(
            select(func.max(AuctionPrice.price_date))
            .where(AuctionPrice.price_date <= base_date)
        )
        if db_latest != source_latest:
            raise ValueError("CSV와 MySQL의 마지막 경락일이 다릅니다. 경락가부터 맞춰주세요.")

        conn.execute(delete(table).where(table.c.base_date == base_date))
        conn.execute(insert(table), result.to_dict("records"))



def main():
    parser = argparse.ArgumentParser(description="2주차 도매가 예측 및 MySQL 저장")

    expected_dir = {
        "produce_dev": "data",
        "produce_demo_1210": "data_demo",
    }.get(engine.url.database)

    parser.add_argument(
        "--data-dir",
        choices=("data", "data_demo"),
        default=expected_dir or "data",
    )
    parser.add_argument("--base-date", type=date.fromisoformat, help="기준 날짜 YYYY-MM-DD")
    parser.add_argument("--from-date", type=date.fromisoformat, help="일괄 적재 시작일 YYYY-MM-DD")
    parser.add_argument("--to-date", type=date.fromisoformat, help="일괄 적재 종료일 YYYY-MM-DD")
    parser.add_argument("--apply", action="store_true", help="MySQL에 저장")
    args = parser.parse_args()

    if args.apply and args.data_dir != expected_dir:
        parser.error("DB_NAME과 --data-dir이 일치하는지 확인하세요.")

    if args.from_date or args.to_date:
        if not (args.from_date and args.to_date):
            parser.error("--from-date와 --to-date는 함께 지정해야 합니다.")
        if args.base_date is not None:
            parser.error("--base-date와 --from-date/--to-date는 동시에 지정할 수 없습니다.")
        if args.from_date > args.to_date:
            parser.error("--from-date는 --to-date보다 늦을 수 없습니다.")

        all_prices = load_prices(args.data_dir, pd.Timestamp(args.to_date))
        bundle = joblib.load(MODEL_PATH)

        total_rows = 0
        total_use_model = 0
        day_count = 0
        cur = args.from_date
        while cur <= args.to_date:
            sub_prices = all_prices.loc[all_prices["date"] <= pd.Timestamp(cur)].copy()
            result = forecast_prices(sub_prices, cur, bundle)
            if args.apply:
                save_forecasts(result, cur, sub_prices["date"].max().date(), check_setting_date=False)
            total_rows += len(result)
            total_use_model += int(result["use_model"].sum())
            day_count += 1
            cur += timedelta(days=1)

        action_label = "저장 완료" if args.apply else "미리보기 완료. 저장하려면 --apply를 추가하세요."
        print(
            f"{engine.url.database}.price_forecast / {args.from_date} ~ {args.to_date} "
            f"({day_count}일) / 총 {total_rows:,}건 (use_model=1: {total_use_model:,}건) / {action_label}"
        )
        return

    base_date = args.base_date
    if base_date is None:
        with engine.connect() as conn:
            base_date = conn.scalar(select(Setting.base_date).where(Setting.id == 1))
    if base_date is None:
        parser.error("setting에 기준일을 넣거나 --base-date를 지정하세요.")

    prices = load_prices(args.data_dir, pd.Timestamp(base_date))
    bundle = joblib.load(MODEL_PATH)
    result = forecast_prices(prices, base_date, bundle)

    print(f"{engine.url.database}.price_forecast / {base_date} / {len(result):,}건")
    print(result.head().to_string(index=False))

    if args.apply:
        save_forecasts(result, base_date, prices["date"].max().date())
        print("저장 완료")
    else:
        print("미리보기 완료. 저장하려면 --apply를 추가하세요.")


if __name__ == "__main__":
    main()