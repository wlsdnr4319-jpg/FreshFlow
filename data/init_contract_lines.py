import argparse
import sys
from datetime import datetime, time
from pathlib import Path

from sqlalchemy import inspect, select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal, engine
from app.models import Client, PriceContract, PriceContractLine, Setting
from app.services.price_contract_service import (
    RecommendationError,
    contract_product_keys,
    current_contract_period,
    recommend_product,
)


def select_contract(db, client, start, end, today):
    overlaps = db.scalars(
        select(PriceContract).where(
            PriceContract.client_id == client.client_id,
            PriceContract.start_date <= end,
            PriceContract.end_date >= start,
        )
    ).all()

    if not overlaps:
        start_date = max(start, client.created_date)
        client_code = client.client_id.replace("-", "")
        return PriceContract(
            contract_id=f"CT-{start_date:%Y%m%d}-{client_code}",
            client_id=client.client_id,
            start_date=start_date,
            end_date=end,
            status="초안",
        )

    contract = overlaps[0]

    # 주문 적재기가 --demo-contracts로 만든 가상 계약을 식별합니다.
    is_demo_contract = (
        contract.status == "확정"
        and contract.confirmed_by is None
        and contract.confirmed_at == datetime.combine(contract.start_date, time.min)
    )

    if (
        len(overlaps) == 1
        and contract.start_date <= today <= contract.end_date
        and (contract.status == "초안" or is_demo_contract)
    ):
        return contract

    print(f"{client.client_id}: 기존 확정 또는 중복 계약을 확인하세요.")
    return None


def build_missing_lines(db, setting, client, contract, product_keys, missing_data):
    query = select(PriceContractLine.item_code, PriceContractLine.kind_code).where(
        PriceContractLine.contract_id == contract.contract_id
    )
    existing_keys = {tuple(row) for row in db.execute(query)}

    lines = []
    for item_code, kind_code in product_keys:
        if (item_code, kind_code) in existing_keys:
            continue

        try:
            price = recommend_product(db, setting, client, item_code, kind_code).price
        except RecommendationError as exc:
            if exc.code not in {"AUCTION_PRICE_NOT_FOUND", "FORECAST_NOT_FOUND"}:
                raise
            missing_data.add((item_code, kind_code, exc.code))
            continue

        lines.append(PriceContractLine(
            contract_id=contract.contract_id,
            item_code=item_code,
            kind_code=kind_code,
            valid_from=setting.base_date,
            recent_price=price.recent_price,
            pred_price=price.pred_price,
            buffer_rate=price.buffer_rate,
            base_cost=price.base_cost,
            suggested_price=price.suggested_price,
            unit_price=price.unit_price,
            volatile=price.volatile,
            is_active=1,
        ))

    return lines


def main():
    parser = argparse.ArgumentParser(description="가상 계약 상세 초기 적재")
    parser.add_argument("--apply", action="store_true", help="DB에 실제 저장")
    args = parser.parse_args()

    if engine.url.database not in {"produce_dev", "produce_demo_1210"}:
        parser.error("DB_NAME에 produce_dev 또는 produce_demo_1210을 지정하세요.")

    missing_data = set()
    total = 0

    with SessionLocal() as db:
        if not args.apply:
            db.connection().exec_driver_sql("START TRANSACTION READ ONLY")

        setting = db.get(Setting, 1, with_for_update=args.apply)
        if setting is None:
            parser.error("setting에 기준일을 먼저 등록하세요.")

        today = setting.base_date
        start, end = current_contract_period(setting.contract_start, today)
        print(f"대상 DB: {engine.url.database} / 기준일: {today}")

        clients = db.scalars(
            select(Client)
            .where(Client.active == 1, Client.created_date <= today)
            .order_by(Client.client_id)
        ).all()

        for client in clients:
            contract = select_contract(db, client, start, end, today)
            if contract is None:
                continue

            # 거래처가 최근 4주 동안 주문한 품종만 (신규 거래처는 전체 거래처 기준)
            product_keys = contract_product_keys(db, client.client_id, today)
            lines = build_missing_lines(
                db, setting, client, contract, product_keys, missing_data
            )
            if not lines:
                print(f"{contract.contract_id}: 추가할 계약 상세 0건")
                continue

            if args.apply:
                if inspect(contract).transient:
                    db.add(contract)
                    db.flush()
                db.add_all(lines)

            total += len(lines)
            print(f"{contract.contract_id}: 추가할 계약 상세 {len(lines)}건")

        if args.apply:
            db.commit()
        else:
            db.rollback()

    for item_code, kind_code, code in sorted(missing_data):
        print(f"가격 자료 미비로 보류: {item_code}/{kind_code} ({code})")

    status = "저장 완료" if args.apply else "미리보기"
    print(f"{status}: 계약 상세 {total}건")


if __name__ == "__main__":
    main()