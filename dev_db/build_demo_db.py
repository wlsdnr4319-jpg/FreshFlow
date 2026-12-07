"""시연 데이터(data_demo/, ~2026-12-10)로 로컬 DB 를 한 번에 만든다. 시작 기준일은 2026-11-16.

DB 이름은 backend/app/.env 의 DB_NAME (예: produce_demo_1210). 그 DB 가 이미 있으면 멈춘다.
순서: DB·테이블 → 마스터(품종·경락가) → 거래처·주문 → 모델 가격 예측(ml) → 설정·계정·계약 상세·입고·일별 집계 → 시작일로 맞추기 → 모델 판매 예측(ml).
시작일 뒤 데이터는 demo_stage_* 에 두고, 설정 화면에서 기준일을 넘기면 하루씩 들어온다 (demo_replay_service).
팀 적재 스크립트(data/마스터_적재.py, data/import_order_data.py)는 data/·produce_dev·거래처 A~C 로
고정이라, 고치지 않고 불러와서 폴더·DB 이름·거래처 D 만 바꿔 돌린다.
실행 (FreshFlow 폴더에서): backend\\.venv\\Scripts\\python dev_db\\build_demo_db.py
기존 DB를 지우고 처음부터 다시 만들려면 --reset 옵션을 추가한다.
"""
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
DEMO = ROOT / "data_demo"
START = "2026-11-16"  # 시연 시작 기준일 (끝은 setting_service.DEMO_END_DATE 2026-12-10)
RESET = "--reset" in sys.argv[1:]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "data"))

from sqlalchemy import create_engine, text  # noqa: E402

import app.models  # noqa: E402,F401  테이블 등록
import app.models.price_alert_check, app.models.price_forecast, app.models.sales_forecast  # noqa: E402,E401,F401  __init__ 에 없음
from app.database import DATABASE_URL, Base, engine  # noqa: E402

DB = engine.url.database
if not DB or DB == "produce_dev":
    import os

    from dotenv import dotenv_values

    env_file = ROOT / "backend" / "app" / ".env"
    in_file = dotenv_values(env_file).get("DB_NAME") if env_file.exists() else None
    if not env_file.exists():
        why = f"{env_file} 파일이 없습니다. 이 위치에 만드세요 (backend\\.env 나 FreshFlow\\.env 는 읽지 않음)"
    elif in_file != DB:
        # load_dotenv 는 이미 있는 환경변수를 덮어쓰지 않는다 → 컴퓨터 환경변수가 이김
        why = (f".env 에는 {in_file!r} 인데 컴퓨터 환경변수 DB_NAME={os.environ.get('DB_NAME')!r} 가 우선합니다. "
               "Windows '시스템 환경 변수 편집'에서 DB_NAME 을 지우거나, 이번만 $env:DB_NAME='produce_demo_1210' 로 실행하세요")
    else:
        why = f"{env_file} 의 DB_NAME 이 {DB!r} 입니다. produce_demo_1210 으로 바꾸고 저장하세요 (produce_dev 는 data/ 용)"
    sys.exit(why)

# 1. DB·테이블 (collation 이 다르면 auth_session 외래키가 만들어지지 않는다)
server = create_engine(DATABASE_URL.set(database="mysql"))  # set(database=None) 은 안 바뀜
with server.begin() as c:
    if c.execute(text("SHOW DATABASES LIKE :d"), {"d": DB}).first():
        if RESET:
            c.execute(text(f"DROP DATABASE `{DB}`"))
            print(f"기존 {DB} 삭제 (--reset)")
        else:
            sys.exit(f"{DB} 가 이미 있습니다. 다시 만들려면 --reset 옵션을 붙이거나 MySQL 에서 DROP DATABASE {DB}; 한 뒤 다시 실행하세요")
    c.execute(text(f"CREATE DATABASE `{DB}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
Base.metadata.create_all(engine)
print(f"[1/7] {DB}: 테이블 {len(Base.metadata.tables)}개")

# 2. 마스터
import 마스터_적재 as master  # noqa: E402

master.DATA_DIR = DEMO
sys.argv = ["x", "--apply"]
print("[2/7] 마스터")
if master.main() != 0:
    sys.exit("마스터 적재 실패")

# 3. 거래처·주문 (거래처 D 까지)
src = (ROOT / "data" / "import_order_data.py").read_text(encoding="utf-8")
src = src.replace('for letter in "ABC"', 'for letter in "ABCD"').replace('== "produce_dev"', f'== "{DB}"')
ns = {"__name__": "import_order_data", "__file__": str(ROOT / "data" / "import_order_data.py")}
exec(compile(src, "import_order_data.py", "exec"), ns)
ns["DATA"] = DEMO
ns["SOURCE_DIRS"][DB] = DEMO  # 적재기는 아는 DB 이름만 받는다
sys.argv = ["x", "--apply", "--demo-contracts"]
print("[3/7] 거래처·주문")
if ns["main"]() != 0:
    sys.exit("거래처·주문 적재 실패")

# 4. 모델 가격 예측 (시작 계약 기준일 3일 전 ~ 시연 끝). 경락가가 다 들어 있을 때 날마다 그날까지 경락가로만 예측
#    날짜를 넘기면 이 예측값을 쓴다 (없는 날만 setting_service 가 P7 로 채움)
sys.path.insert(0, str(ROOT / "ml"))
import joblib  # noqa: E402
import pandas as pd  # noqa: E402
import run_price_forecast as pf  # noqa: E402
from datetime import date, timedelta  # noqa: E402
from app.services.setting_service import DEMO_END_DATE  # noqa: E402

first = date.fromisoformat(START) - timedelta(days=3)  # dev_seed 의 시작 계약 줄 기준일
all_prices, bundle = pf.load_prices("data_demo", pd.Timestamp(DEMO_END_DATE)), joblib.load(pf.MODEL_PATH)
day, n = first, 0
while day <= DEMO_END_DATE:
    sub = all_prices.loc[all_prices["date"] <= pd.Timestamp(day)]
    result = pf.forecast_prices(sub, day, bundle)
    pf.save_forecasts(result, day, sub["date"].max().date(), check_setting_date=False)
    n += len(result)
    day += timedelta(days=1)
print(f"[4/7] 모델 가격 예측 {first} ~ {DEMO_END_DATE}: {n:,}건")

# 5·6·7. 설정·계정·계약 상세·입고·일별 집계 → 시작일로 맞추기 → 모델 판매 예측(ml)
print("[5/7] 설정·계정·계약 상세·입고·일별 집계")
sys.argv = ["x", "data_demo", START]
runpy.run_path(str(HERE / "dev_seed.py"), run_name="__main__")
print(f"[6/7] {START} 시점으로 맞추기 (뒤 데이터는 날짜를 넘길 때 들어옴)")
sys.argv = ["x", "data_demo", START]
runpy.run_path(str(HERE / "demo_rewind.py"), run_name="__main__")

import run_sales_forecast as sf  # noqa: E402

orders_df, clients_df = sf.read_input_data(DEMO)
sales_bundle = joblib.load(sf.MODEL_PATH)
day, sales_n = date.fromisoformat(START), 0
while day <= DEMO_END_DATE:
    sales_result, _ = sf.predict_sales(orders_df, clients_df, day, sales_bundle)
    sf.save_predictions(sales_result, day, check_setting_date=False)
    sales_n += len(sales_result)
    day += timedelta(days=1)
print(f"[7/7] 모델 판매 예측 {START} ~ {DEMO_END_DATE}: {sales_n:,}건")
print(f"끝. {DB} 준비 완료 (기준일 {START} / 가격예측 {n:,}건 / 판매예측 {sales_n:,}건 / 계정 admin, client_a~d · 비밀번호 pass1234)")
