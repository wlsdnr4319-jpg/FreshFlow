import argparse
import csv
from secrets import token_urlsafe

from sqlalchemy import select

# 기존 주문 적재기의 CSV 검증과 backend 경로 설정을 재사용합니다.
from import_order_data import csv_rows, require

from app.core.security import hash_password
from app.database import SessionLocal, engine
from app.models import Account, Client, Setting
from app.services.client_service import _next_id


def main():
    parser = argparse.ArgumentParser(description="기존 거래처의 로그인 계정 초기화")
    parser.add_argument("--apply", action="store_true", help="DB에 실제 저장")
    args = parser.parse_args()

    if engine.url.database not in {"produce_dev", "produce_demo_1210"}:
        parser.error("DB_NAME에 produce_dev 또는 produce_demo_1210을 지정하세요.")

    pending_count = 0
    credentials = []
    seen_clients = set()
    seen_logins = set()

    try:
        with SessionLocal() as db:
            if not args.apply:
                db.connection().exec_driver_sql("START TRANSACTION READ ONLY")

            setting = db.get(Setting, 1, with_for_update=args.apply)
            require(setting is not None, "운영 설정을 먼저 초기화하세요.")

            for location, row in csv_rows("가상_거래처.csv", ("client_id", "login_id")):
                client_id = row["client_id"]
                login_id = row["login_id"]
                login_key = login_id.casefold()

                require(len(login_id) <= 30, f"{location}: 로그인 ID는 최대 30자입니다.")
                require(client_id not in seen_clients, f"{location}: 거래처 ID 중복")
                require(login_key not in seen_logins, f"{location}: 로그인 ID 중복")
                seen_clients.add(client_id)
                seen_logins.add(login_key)

                client = db.get(Client, client_id)
                require(client is not None, f"{location}: {client_id} 거래처를 먼저 적재하세요.")

                if not client.active:
                    print(f"{client_id}: 비활성 거래처")
                    continue

                existing = db.scalar(
                    select(Account).where(Account.client_id == client_id)
                )
                if existing is not None:
                    print(f"{client_id}: 기존 계정 사용 ({existing.login_id})")
                    continue

                owner = db.scalar(
                    select(Account.account_id).where(Account.login_id == login_id)
                )
                require(owner is None, f"{location}: 이미 사용 중인 로그인 ID입니다.")

                pending_count += 1
                if args.apply:
                    password = token_urlsafe(18)
                    db.add(Account(
                        account_id=_next_id(db, Account.account_id, "US", 9_999_999),
                        login_id=login_id,
                        password_hash=hash_password(password),
                        role="user",
                        name=client.manager,
                        client_id=client_id,
                    ))
                    db.flush()
                    credentials.append((client_id, login_id, password))

            if args.apply:
                db.commit()
            else:
                db.rollback()
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))

    print(f"대상 DB: {engine.url.database}")
    if args.apply:
        print(f"거래처 계정 {len(credentials)}건 저장 완료")
        for client_id, login_id, password in credentials:
            print(f"{client_id} | 로그인 ID {login_id} | 임시 비밀번호 {password}")
    else:
        print(f"미리보기: 신규 계정 {pending_count}건")


if __name__ == "__main__":
    main()