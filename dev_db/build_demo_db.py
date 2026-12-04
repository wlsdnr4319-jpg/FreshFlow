"""시연 데이터(data_demo/, 기준일 2026-12-10)로 로컬 DB 를 한 번에 만든다.

DB 이름은 backend/app/.env 의 DB_NAME (예: produce_demo_1210). 그 DB 가 이미 있으면 멈춘다.
순서: DB·테이블 → 마스터(품종·경락가) → 거래처·주문 → 설정·계정·계약 상세·입고·일별 집계 → 임시 예측값.
팀 적재 스크립트(data/마스터_적재.py, data/import_order_data.py)는 data/·produce_dev·거래처 A~C 로
고정이라, 고치지 않고 불러와서 폴더·DB 이름·거래처 D 만 바꿔 돌린다.
실행 (FreshFlow 폴더에서): backend\\.venv\\Scripts\\python dev_db\\build_demo_db.py
"""
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
DEMO = ROOT / "data_demo"
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "data"))

from sqlalchemy import create_engine, text  # noqa: E402

import app.models  # noqa: E402,F401  테이블 등록
import app.models.price_alert_check, app.models.price_forecast, app.models.sales_forecast  # noqa: E402,E401,F401  __init__ 에 없음
from app.database import DATABASE_URL, Base, engine  # noqa: E402

DB = engine.url.database
if not DB or DB == "produce_dev":
    sys.exit("backend/app/.env 의 DB_NAME 을 시연용 이름(예: produce_demo_1210)으로 바꾸세요. produce_dev 는 data/ 용입니다")

# 1. DB·테이블 (collation 이 다르면 auth_session 외래키가 만들어지지 않는다)
server = create_engine(DATABASE_URL.set(database="mysql"))  # set(database=None) 은 안 바뀜
with server.begin() as c:
    if c.execute(text("SHOW DATABASES LIKE :d"), {"d": DB}).first():
        sys.exit(f"{DB} 가 이미 있습니다. 다시 만들려면 MySQL 에서 DROP DATABASE {DB}; 한 뒤 다시 실행하세요")
    c.execute(text(f"CREATE DATABASE `{DB}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
Base.metadata.create_all(engine)
print(f"[1/5] {DB}: 테이블 {len(Base.metadata.tables)}개")

# 2. 마스터
import 마스터_적재 as master  # noqa: E402

master.DATA_DIR = DEMO
sys.argv = ["x", "--apply"]
print("[2/5] 마스터")
if master.main() != 0:
    sys.exit("마스터 적재 실패")

# 3. 거래처·주문 (거래처 D 까지)
src = (ROOT / "data" / "import_order_data.py").read_text(encoding="utf-8")
src = src.replace('for letter in "ABC"', 'for letter in "ABCD"').replace('== "produce_dev"', f'== "{DB}"')
ns = {"__name__": "import_order_data", "__file__": str(ROOT / "data" / "import_order_data.py")}
exec(compile(src, "import_order_data.py", "exec"), ns)
ns["DATA"] = DEMO
sys.argv = ["x", "--apply", "--demo-contracts"]
print("[3/5] 거래처·주문")
if ns["main"]() != 0:
    sys.exit("거래처·주문 적재 실패")

# 4·5. 설정·계정·계약 상세·입고·일별 집계 → 임시 예측
print("[4/5] 설정·계정·계약 상세·입고·일별 집계")
sys.argv = ["x", "data_demo", "2026-12-10"]
runpy.run_path(str(HERE / "dev_seed.py"), run_name="__main__")
print("[5/5] 임시 예측값")
runpy.run_path(str(HERE / "dev_seed_forecast.py"), run_name="__main__")
print(f"끝. {DB} 준비 완료 (계정 admin, client_a~d / 비밀번호 pass1234)")
