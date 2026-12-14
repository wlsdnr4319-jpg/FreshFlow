import argparse
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.exc import SQLAlchemyError

# data/의 상위 폴더에서 backend/app을 찾을 수 있게 합니다.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import DATABASE_URL
from app.models.setting import Setting


BASE_DATES = {
    "produce_dev": date(2026, 11, 16),
    "produce_demo_1210": date(2026, 11, 16),  # 시연 시작일. 12-07 까지 설정 화면에서 넘긴다
}


def main():
    parser = argparse.ArgumentParser(description="setting 초기값 적재")
    parser.add_argument("--db", choices=BASE_DATES, default="produce_dev")
    parser.add_argument("--apply", action="store_true", help="초기 설정을 DB에 저장")
    args = parser.parse_args()

    # 접속 정보는 각 팀원의 backend/app/.env에서 읽고, DB 이름은 --db로 지정합니다.
    engine = create_engine(DATABASE_URL.set(database=args.db), hide_parameters=True)
    table = Setting.__table__
    query = select(table).where(table.c.id == 1)

    values = {
        "id": 1,
        "base_margin": Decimal("0.2500"),
        "min_margin": Decimal("0.1000"),
        "safety_rate": Decimal("0.0500"),
        "contract_start": date(2023, 11, 6),
        "base_date": BASE_DATES[args.db],
    }

    try:
        with engine.begin() as connection:
            if args.apply:
                statement = insert(table).values(**values)
                # 이미 id=1이 있으면 같은 id만 대입해 기존 설정값을 유지합니다.
                connection.execute(statement.on_duplicate_key_update(id=1))

            setting = connection.execute(query).mappings().one_or_none()
    except SQLAlchemyError as exc:
        parser.exit(1, f"[{args.db}] 설정 처리 실패: {exc}\n")
    finally:
        engine.dispose()

    if setting is None:
        print(f"[{args.db}] 초기 설정 없음. 예정 기준일: {values['base_date']}")
        print("저장하려면 같은 명령에 --apply를 붙이세요.")
    else:
        print(f"[{args.db}] 설정 확인 완료")
        for column, value in setting.items():
            print(f"  {column}: {value}")


if __name__ == "__main__":
    main()