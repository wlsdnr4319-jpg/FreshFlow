"""판매량 7일 예측 모델(ml/sales_forecast_lgbm.pkl) 재학습·튜닝·검증 스크립트.

data/ 폴더(거래처 A·B·C, ~2026-12-07)를 기반으로:
1. 기존 sales_forecast_lgbm.pkl 과 단순 기준선(lag7, wd_mean4) 대비 정량 비교
2. 간헐적 수요(미주문일 ~82%) 및 거래처 규모/기간 차이를 고려한 손실함수·규제·균형 가중치 튜닝
3. 마스터 135품종 전체 카테고리 등록 및 미학습 신규 거래처 D·E·F 제로샷(Zero-shot) 추론 검증
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

ML_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = ML_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"
MODEL_PATH = ML_DIR / "sales_forecast_lgbm.pkl"

sys.path.insert(0, str(ML_DIR))
import run_sales_forecast as sf  # noqa: E402

BASE_DATE = pd.Timestamp("2026-12-07")
TRAIN_END = pd.Timestamp("2026-04-30")
VAL_START = pd.Timestamp("2026-05-08")
VAL_END = pd.Timestamp("2026-08-15")
TEST_START = pd.Timestamp("2026-08-23")

CAT_FEATURES = ["sku", "item_code"]
NUM_FEATURES = [
    "lag7", "lag14", "lag21", "lag28",
    "wd_mean4", "wd_mean8", "wd_nz8",
    "mean28", "std28", "mean91", "nz28", "nz_mean91",
    "dow", "month", "is_sunday", "doy_sin", "doy_cos", "is_holiday_week",
]
FEATURE_COLS = NUM_FEATURES + CAT_FEATURES


def build_training_frame(orders: pd.DataFrame, clients: pd.DataFrame, all_skus: list[str], all_items: list[str]) -> pd.DataFrame:
    valid = orders.loc[orders["status"] != "취소"].copy()
    valid["order_dt"] = pd.to_datetime(valid["order_date"])
    valid = valid.loc[valid["order_dt"] <= BASE_DATE].copy()

    frames = []
    for cid in sorted(clients["client_id"].unique()):
        sub = valid.loc[valid["client_id"] == cid]
        if sub.empty:
            continue
        days = pd.date_range(sub["order_dt"].min(), BASE_DATE, freq="D")
        quantities = (
            sub.groupby(["order_dt", "item_code", "kind_code"])["qty"]
            .sum()
            .unstack(["item_code", "kind_code"])
            .reindex(days)
            .fillna(0.0)
            .astype(float)
        )
        for (item_code, kind_code), qty in quantities.items():
            feat = sf.build_features(qty)
            feat["qty"] = qty.to_numpy(dtype=float)
            feat["client_id"] = cid
            feat["item_code"] = str(item_code)
            feat["kind_code"] = str(kind_code)
            feat["sku"] = f"{item_code}/{kind_code}"
            feat["date"] = feat.index
            frames.append(feat.reset_index(drop=True))

    df = pd.concat(frames, ignore_index=True)
    df = df.dropna(subset=["lag28", "mean91"]).copy().reset_index(drop=True)
    df["sku"] = pd.Categorical(df["sku"], categories=all_skus)
    df["item_code"] = pd.Categorical(df["item_code"], categories=all_items)
    return df


def compute_client_weights(df: pd.DataFrame) -> np.ndarray:
    stats = {}
    for cid, grp in df.groupby("client_id", observed=True):
        pos = grp.loc[grp["qty"] > 0, "qty"]
        mean_pos = float(pos.mean()) if len(pos) else 1.0
        stats[cid] = 1.0 / np.sqrt(len(grp) * max(mean_pos, 1.0))
    w = df["client_id"].map(stats).to_numpy(dtype=float)
    return w / w.mean()


def eval_sales_metrics(df_eval: pd.DataFrame, pred_col: str, ref_col: str = "lag7") -> dict:
    y = df_eval["qty"].to_numpy(dtype=float)
    p = np.clip(df_eval[pred_col].to_numpy(dtype=float), 0.0, None)
    r = df_eval[ref_col].to_numpy(dtype=float)

    mae = mean_absolute_error(y, p)
    rmse = root_mean_squared_error(y, p)
    act_sum = float(y.sum())
    wape = float(np.abs(y - p).sum() / act_sum * 100.0) if act_sum > 0 else 0.0
    bias = float((p.sum() - act_sum) / act_sum * 100.0) if act_sum > 0 else 0.0

    tmp = df_eval.assign(_p=p)
    item_day = tmp.groupby(["sku", "date"], observed=True)[["qty", "_p"]].sum()
    item_day_wape = float((item_day["qty"] - item_day["_p"]).abs().sum() / item_day["qty"].sum() * 100.0)

    client_day = tmp.groupby(["client_id", "date"], observed=True)[["qty", "_p"]].sum()
    tot_day_wape = float((client_day["qty"] - client_day["_p"]).abs().sum() / client_day["qty"].sum() * 100.0)

    zero_mask = y == 0
    zero_mean = float(p[zero_mask].mean()) if zero_mask.any() else 0.0

    sku_df = df_eval[["client_id", "sku"]].copy()
    sku_df["err_p"] = np.abs(y - p)
    sku_df["err_r"] = np.abs(y - r)
    sku_err = sku_df.groupby(["client_id", "sku"], observed=True)[["err_p", "err_r"]].mean()
    win_rate = float((sku_err["err_p"] < sku_err["err_r"]).mean() * 100.0)

    return {
        "MAE": round(float(mae), 2),
        "RMSE": round(float(rmse), 2),
        "WAPE(%)": round(wape, 1),
        "ItemDay_WAPE(%)": round(item_day_wape, 1),
        "TotDay_WAPE(%)": round(tot_day_wape, 1),
        "Bias(%)": round(bias, 1),
        "ZeroDay_Mean": round(zero_mean, 2),
        "SKU_WinRate(%)": round(win_rate, 1),
    }


def predict_with_bundle(bundle: dict, df: pd.DataFrame) -> np.ndarray:
    x = df[bundle["feature_cols"]].copy()
    for col in bundle["cat_features"]:
        x[col] = pd.Categorical(x[col].astype(str), categories=bundle["cat_categories"][col])
    pred = np.clip(bundle["model"].predict(x), 0.0, None)
    pred[df["is_sunday"].to_numpy() == 1] = 0.0
    return pred


def main():
    old_bundle = joblib.load(MODEL_PATH)

    orders, clients = sf.read_input_data(DATA_DIR)
    products_df = pd.read_csv(
        DATA_DIR / "품종_소비기한.csv",
        encoding="utf-8-sig",
        dtype={"item_code": str, "kind_code": str},
    )
    all_skus = sorted((products_df["item_code"] + "/" + products_df["kind_code"]).unique())
    all_items = sorted(products_df["item_code"].unique())

    model_df = build_training_frame(orders, clients, all_skus, all_items)
    train_df = model_df.loc[model_df["date"] <= TRAIN_END].copy()
    val_df = model_df.loc[(model_df["date"] >= VAL_START) & (model_df["date"] <= VAL_END)].copy()
    test_df = model_df.loc[model_df["date"] >= TEST_START].copy()

    print(
        f"데이터 분할 -> Train: {len(train_df):,}행 (~{TRAIN_END.date()}) | "
        f"Val: {len(val_df):,}행 ({VAL_START.date()}~{VAL_END.date()}) | "
        f"Test: {len(test_df):,}행 ({TEST_START.date()}~{BASE_DATE.date()})"
    )

    val_lag7 = eval_sales_metrics(val_df, "lag7")
    val_wd4 = eval_sales_metrics(val_df, "wd_mean4")
    print("Val 기준선 lag7:", val_lag7)
    print("Val 기준선 wd_mean4:", val_wd4)

    loss_grid = [
        ("tweedie_1.25", {"objective": "tweedie", "tweedie_variance_power": 1.25}),
        ("tweedie_1.35", {"objective": "tweedie", "tweedie_variance_power": 1.35}),
        ("tweedie_1.45", {"objective": "tweedie", "tweedie_variance_power": 1.45}),
        ("tweedie_1.55", {"objective": "tweedie", "tweedie_variance_power": 1.55}),
        ("tweedie_1.65", {"objective": "tweedie", "tweedie_variance_power": 1.65}),
        ("l2", {"objective": "regression"}),
        ("quantile_0.72", {"objective": "quantile", "alpha": 0.72}),
        ("l1", {"objective": "regression_l1"}),
    ]
    reg_grid = [
        ("r1_leaves15", {"num_leaves": 15, "min_child_samples": 80, "reg_lambda": 5.0}),
        ("r2_leaves31", {"num_leaves": 31, "min_child_samples": 50, "reg_lambda": 2.0}),
    ]
    weight_modes = ["none", "balanced"]
    balanced_weights = compute_client_weights(train_df)

    candidates = []
    for loss_name, loss_cfg in loss_grid:
        for reg_name, reg_cfg in reg_grid:
            for w_mode in weight_modes:
                cfg = {**loss_cfg, **reg_cfg}
                m = lgb.LGBMRegressor(
                    n_estimators=1500,
                    learning_rate=0.03,
                    subsample=0.8,
                    subsample_freq=1,
                    colsample_bytree=0.8,
                    random_state=42,
                    verbose=-1,
                    **cfg,
                )
                fit_kwargs = {
                    "X": train_df[FEATURE_COLS],
                    "y": train_df["qty"],
                    "eval_X": val_df[FEATURE_COLS],
                    "eval_y": val_df["qty"],
                    "callbacks": [lgb.early_stopping(50, verbose=False)],
                }
                if w_mode == "balanced":
                    fit_kwargs["sample_weight"] = balanced_weights
                m.fit(**fit_kwargs)

                pred = np.clip(m.predict(val_df[FEATURE_COLS]), 0.0, None)
                pred[val_df["is_sunday"].to_numpy() == 1] = 0.0
                val_df["_pred"] = pred
                metrics = eval_sales_metrics(val_df, "_pred")
                score = metrics["ItemDay_WAPE(%)"] + 0.5 * metrics["TotDay_WAPE(%)"] + metrics["RMSE"] + 0.3 * abs(metrics["Bias(%)"])
                candidates.append({
                    "name": f"{loss_name}/{reg_name}/{w_mode}",
                    "cfg": cfg,
                    "weight_mode": w_mode,
                    "best_iter": max(100, int(getattr(m, "best_iteration_", 300) or 300)),
                    "model": m,
                    "score": score,
                    **metrics,
                })

    cand_df = pd.DataFrame([
        {k: v for k, v in c.items() if k not in {"cfg", "model"}}
        for c in candidates
    ])
    passing = cand_df.loc[
        (cand_df["Bias(%)"].abs() <= 15.0)
        & (cand_df["RMSE"] < val_lag7["RMSE"])
        & (cand_df["ItemDay_WAPE(%)"] < val_lag7["ItemDay_WAPE(%)"])
        & (cand_df["TotDay_WAPE(%)"] < val_lag7["TotDay_WAPE(%)"])
    ]
    assert not passing.empty, "신뢰성 가드레일(|Bias|<=15%, 기준선 우위)을 통과한 후보가 없습니다."

    best_row = passing.sort_values("score").iloc[0]
    best = next(c for c in candidates if c["name"] == best_row["name"])

    print("\n=== Val 가드레일 통과 상위 6개 후보 ===")
    print(passing.sort_values("score").head(6).to_string(index=False))
    rejected_l1 = cand_df.loc[cand_df["name"].str.startswith("l1/")].head(2)
    if not rejected_l1.empty:
        print("\n=== [트러블슈팅 참고] 가드레일 탈락한 L1(MAE) 0-붕괴 후보 ===")
        print(rejected_l1.to_string(index=False))
    print(f"\n선정 모델: {best['name']} (best_iter={best['best_iter']}, cfg={best['cfg']})")

    # Hold-out Test 비교 (기존 pkl vs 기준선 vs 새 모델)
    test_df["pred_old"] = predict_with_bundle(old_bundle, test_df)
    test_pred_new = np.clip(best["model"].predict(test_df[FEATURE_COLS]), 0.0, None)
    test_pred_new[test_df["is_sunday"].to_numpy() == 1] = 0.0
    test_df["pred_new"] = test_pred_new

    print("\n=== Hold-out Test 비교 (2026-08-23 ~ 2026-12-07) ===")
    summary_rows = []
    for scope, sub in [
        ("전체 (A+B+C)", test_df),
        ("거래처 A (CL-001)", test_df.loc[test_df["client_id"] == "CL-001"]),
        ("거래처 B (CL-002)", test_df.loc[test_df["client_id"] == "CL-002"]),
        ("거래처 C (CL-003)", test_df.loc[test_df["client_id"] == "CL-003"]),
    ]:
        for label, col in [
            ("Old_LGBM (기존)", "pred_old"),
            ("Baseline (lag7)", "lag7"),
            ("Baseline (wd_mean4)", "wd_mean4"),
            ("New_LGBM (새 모델)", "pred_new"),
        ]:
            m = eval_sales_metrics(sub, col)
            summary_rows.append({"Scope": scope, "Model": label, **m})

    summary_df = pd.DataFrame(summary_rows)
    print(summary_df.to_string(index=False))

    overall_new = next(r for r in summary_rows if r["Scope"] == "전체 (A+B+C)" and r["Model"] == "New_LGBM (새 모델)")
    overall_lag7 = next(r for r in summary_rows if r["Scope"] == "전체 (A+B+C)" and r["Model"] == "Baseline (lag7)")
    assert overall_new["MAE"] < overall_lag7["MAE"], f"MAE 개선 실패: {overall_new} vs {overall_lag7}"
    assert overall_new["RMSE"] < overall_lag7["RMSE"], f"RMSE 개선 실패: {overall_new} vs {overall_lag7}"
    assert overall_new["ItemDay_WAPE(%)"] < overall_lag7["ItemDay_WAPE(%)"], f"ItemDay_WAPE 개선 실패: {overall_new} vs {overall_lag7}"
    assert abs(overall_new["Bias(%)"]) <= 15.0, f"Bias 범위 초과: {overall_new}"

    # 전체 기간(~2026-12-07) 최종 재학습 및 저장
    prod_model = lgb.LGBMRegressor(
        n_estimators=best["best_iter"],
        learning_rate=0.03,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.8,
        random_state=42,
        verbose=-1,
        **best["cfg"],
    )
    prod_fit = {"X": model_df[FEATURE_COLS], "y": model_df["qty"]}
    if best["weight_mode"] == "balanced":
        prod_fit["sample_weight"] = compute_client_weights(model_df)
    prod_model.fit(**prod_fit)

    new_bundle = {
        "model": prod_model,
        "feature_cols": FEATURE_COLS,
        "cat_features": CAT_FEATURES,
        "cat_categories": {"sku": all_skus, "item_code": all_items},
        "min_record_days": 28,
        "horizon_days": 7,
        "trained_until": str(BASE_DATE.date()),
        "model_version": "sales_forecast_lgbm_v3",
    }
    joblib.dump(new_bundle, MODEL_PATH)
    print(f"\n저장 완료: {MODEL_PATH} (trained_until={new_bundle['trained_until']}, skus={len(all_skus)})")

    # 신규 거래처 D·E·F 제로샷 검증 (재학습 없이 예측)
    used_skus = set(orders["item_code"] + "/" + orders["kind_code"])
    unseen_sku = next(s for s in all_skus if s not in used_skus)
    unseen_item, unseen_kind = unseen_sku.split("/")

    synth_rows = []
    start_45 = BASE_DATE.date() - timedelta(days=45)
    for d_off in range(46):
        d = start_45 + timedelta(days=d_off)
        if d.weekday() in (0, 3):  # 월·목 주문 거래처 D
            synth_rows.append({"client_id": "CL-004", "order_date": d.isoformat(), "status": "출고", "item_code": "152", "kind_code": "00", "qty": 35})
            synth_rows.append({"client_id": "CL-004", "order_date": d.isoformat(), "status": "출고", "item_code": "280", "kind_code": "00", "qty": 15})
        if d.weekday() in (1, 4):  # 화·금 주문 거래처 E (미사용 품종 포함)
            synth_rows.append({"client_id": "CL-005", "order_date": d.isoformat(), "status": "출고", "item_code": "212", "kind_code": "00", "qty": 85})
            synth_rows.append({"client_id": "CL-005", "order_date": d.isoformat(), "status": "출고", "item_code": unseen_item, "kind_code": unseen_kind, "qty": 20})
        if d >= BASE_DATE.date() - timedelta(days=10) and d.weekday() in (0, 2, 4):  # 28일 미만 거래처 F
            synth_rows.append({"client_id": "CL-006", "order_date": d.isoformat(), "status": "출고", "item_code": "152", "kind_code": "00", "qty": 25})

    ext_orders = pd.concat([orders, pd.DataFrame(synth_rows)], ignore_index=True)
    ext_clients = pd.concat([
        clients,
        pd.DataFrame([
            {"client_id": "CL-004", "name": "거래처D(가상)"},
            {"client_id": "CL-005", "name": "거래처E(가상)"},
            {"client_id": "CL-006", "name": "거래처F(신규10일)"},
        ]),
    ], ignore_index=True)

    ext_pred, excluded = sf.predict_sales(ext_orders, ext_clients, BASE_DATE.date(), new_bundle)
    assert "CL-006" in excluded and "CL-004" not in excluded and "CL-005" not in excluded, excluded
    ext_pred["dow"] = pd.to_datetime(ext_pred["target_date"]).dt.day_name().str[:3]
    print("\n=== 신규 거래처 D·E·F 제로샷(재학습 없음) 검증 ===")
    print("28일 미만 제외 거래처:", excluded)
    print(ext_pred.loc[ext_pred["client_id"].isin(["CL-004", "CL-005"])].to_string(index=False))


if __name__ == "__main__":
    main()
