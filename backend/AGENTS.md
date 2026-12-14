
# 청과물 재고·발주 관리 시스템

## 1. 프로젝트 개요

- 프로젝트 유형: 5인 팀 세미 프로젝트
- 담당: Backend 1
- 담당 영역: 계정, 거래처, 운영 설정, 가격 계약, 입고, 재고, 판매·폐기 집계
- 개발 환경: Windows, VS Code, CMD
- 프로젝트 루트: D:\semi
- 백엔드 경로: D:\semi\backend
- 가상환경: D:\semi\venv
- 작업 브랜치: soomin
- 개발 기준: ERD v2.7, 요구사항 정의서 v3.0, API 명세 45개

## 2. 기술 스택

- Backend: FastAPI
- Database: MySQL 8.0
- ORM: SQLAlchemy
- DB Driver: PyMySQL
- Schema: Pydantic
- Authentication: JWT (PyJWT)
- Password Hashing: bcrypt (pwdlib)
- Environment: python-dotenv, venv
- Frontend: React (별도 팀원 담당)
- Version Control: Git / GitHub

## 3. 데이터베이스 설정

- 개인 개발용 데이터베이스: produce_dev
- 문자 인코딩: utf8mb4
- Collation: utf8mb4_unicode_ci
- 각 팀원이 개인 PC의 MySQL을 사용한다.
- 모든 팀원은 동일한 ERD 스키마를 사용한다.
- DB 접속 정보는 app/.env에서 관리한다.
- 모든 SQLAlchemy 모델은 app.database의 Base를 사용한다.

## 4. 인증 및 보안 규칙

- 관리자와 거래처 계정은 account 테이블로 통합한다.
- role은 admin 또는 user로 구분한다.
- 관리자 계정 번호 예시: AD-001
- 거래처 계정 번호 예시: US-001
- 거래처 번호 예시: CL-001
- 관리자 계정의 client_id는 NULL이다.
- user 계정은 client_id로 거래처와 연결한다.
- JWT 알고리즘: HS256
- JWT 유효시간: 60분 (3600초)
- JWT sub: account_id
- JWT role: admin 또는 user
- user 토큰에는 client_id를 포함한다.
- 비밀번호는 bcrypt 해시로만 저장한다.
- 비밀번호는 UTF-8 기준 최대 72바이트로 제한한다.
- 별도의 일반 회원가입 기능은 제공하지 않는다.
- 비밀번호와 비밀번호 해시는 API 응답에 포함하지 않는다.
- 사용 중지된 거래처는 로그인할 수 없다.
- 토큰 발급 이후에도 거래처 활성 상태를 확인한다.
- 토큰 없음 또는 만료: HTTP 401
- 권한 불일치: HTTP 403
- 다른 거래처의 데이터 요청: HTTP 404

### Refresh Token Rotation (RTR)

- 팀 협의로 RTR 도입을 확정했다. 승인 후 상세 설계에 따라 모델, 마이그레이션, 인증 서비스와 API를 단계적으로 확장한다. [RTR 설계안](../docs/RTR_설계안.md)
- 통합 `account`와 bcrypt를 유지한다. HS256 Access Token은 60분, Refresh Token은 최대 120분, 세션은 최초 로그인부터 최대 240분으로 확정했다. 갱신 시 Refresh Token 만료는 세션 절대 만료를 넘지 않는다.
- 토큰과 세션 시간은 실제 UTC를 사용한다. `config.py`, `.env`, `.env.example`의 시간 설정만 확인했으며 로딩 결과는 60·120·240분이다.
- auth_session과 refresh_token을 사용한다. Refresh Token은 원문 없이 SHA-256 해시로만 저장하고 회전·재사용 감지·세션 폐기는 MySQL 트랜잭션과 행 잠금으로 처리한다. 갱신 시 거래처 활성 상태를 확인하고, 보호 API는 세션 폐기 여부를 확인한다.
- 보호 API는 세션 만료·폐기를 확인하며, 세션 종료로 JWT의 남은 시간과 관계없이 접근이 차단될 수 있다. 쿠키에는 CSRF 방어를 적용한다. CHECK·폐기 사유·쿠키 및 CSRF 세부값·오류 우선순위·이력 보존 기간은 팀 최종 검토 후 확정한다. 별도 승인 후 MySQL 스키마를 변경한다.

## 5. API 작성 규칙

- 기본 URL: /api
- 로그인: POST /api/auth/login
- 내 계정 정보: GET /api/auth/me
- 관리자 API: /api/admin/...
- 거래처 API: /api/user/...
- 공통 품목 API: /api/products
- JSON 키는 snake_case를 사용한다.
- 날짜 형식: YYYY-MM-DD
- 금액은 원 단위 정수로 저장한다.
- 수량은 kg 단위 정수로 저장한다.
- 비율은 Decimal을 사용한다.
- 반올림은 Decimal의 ROUND_HALF_UP을 사용한다.
- 품목 코드와 품종 코드는 문자열로 저장한다.
- 공통 오류 응답은 detail 내부에 code와 message를 포함한다.
- 입력값 검증 오류에 비밀번호 원문을 노출하지 않는다.

## 6. SQLAlchemy 모델 작성 규칙

- 모델 파일은 app/models에 저장한다.
- 파일명은 ERD 테이블명과 동일하게 작성한다.
- Python 클래스명은 PascalCase를 사용한다.
- __tablename__은 ERD 테이블명과 동일하게 작성한다.
- 테이블명과 컬럼명을 임의로 변경하지 않는다.
- ERD의 자료형, 길이, NULL, 기본값을 준수한다.
- PK, FK, UNIQUE, CHECK, INDEX를 정확하게 반영한다.
- 복합 외래키는 ForeignKeyConstraint를 사용한다.
- 기존 Column 기반 SQLAlchemy 작성 방식을 유지한다.

## 7. ERD v2.7 전체 테이블

1. account
2. setting
3. client
4. price_contract
5. price_contract_line
6. product
7. auction_price
8. customer_order
9. order_line
10. inventory_lot
11. daily_sales
12. sales_forecast
13. price_forecast
14. price_alert_check

15. auth_session
16. refresh_token

- 공통 Base에 등록된 13개 모델을 유지한다. 미등록 ERD 테이블과 기존 팀원 구현 범위는 적용 전 담당자와 확인한다.

## 8. 주요 업무 규칙

- 시연 기준 날짜: 2026-10-30
- 업무상 오늘 날짜는 setting.base_date를 사용한다.
- JWT 만료시간은 실제 시간을 기준으로 계산한다.
- 가격 계약 기간은 14일이다.
- 계약가는 관리자가 확인하고 확정한다.
- 위험 완충분은 2주차 예측 가격에만 반영한다.
- 판매 가능 품종은 소비기한 내 재고가 있거나 최근 7일 이내 경락가가 있는 품종이다.
- 주문 접수 시 계약가를 복사하여 저장한다.
- 재고가 부족하더라도 유효한 계약이 있으면 주문 접수가 가능하다.
- 재고는 실제 출고 시 차감한다.
- 출고 시 소비기한이 빠른 로트부터 차감한다(FEFO).
- 입고, 출고, 폐기와 관련된 집계는 트랜잭션으로 처리한다.
- 세부 업무 규칙은 최신 ERD와 API 명세서를 우선한다.

### 경락가 자동 수집 (REQ-47)

- 팀 수집 안내는 [경락가 수집 README](../docs/README.md)를 참고한다.
- 가락도매는 KAMIS 도매가 API, 가락정산은 aT 정산가 API에서 매일 수집한다. 품종별 수집 시장은 `product.market`을 따른다.
- 공공데이터포털의 일반 인증키(Decoding)는 `DATA_GO_KEY` 환경변수로만 전달한다. 키 값을 코드, 문서, 로그에 남기지 않는다.
- MySQL 연동 전 팀의 `마스터.csv`로 `product`와 `auction_price`를 초기 적재한다.
- `auction_price`의 마지막 수집일(`MAX(price_date)`)에서 7일을 뺀 날짜부터 실행일(양 끝 포함)까지 다시 수집한다. `(item_code, kind_code, price_date)`를 기준으로 UPSERT하고 경매가 없는 날에는 행을 만들지 않는다.
- 수집일과 업무 조회 기준일을 구분한다. 시연 중 경락가 조회와 계산에는 `price_date <= setting.base_date`를 적용한다. 시연 기준일은 2026-10-30이다.

## 9. 코드 작성 및 작업 안전 규칙

- 작업 시작 전 PROGRESS.md를 읽는다.
- 기존 파일을 먼저 확인한다.
- 이미 존재하는 파일을 불필요하게 다시 만들지 않는다.
- 기존 코드와 팀원 구현 API의 동작을 유지하고, 담당 영역의 변경은 팀과 먼저 조율한다.
- 요청하지 않은 기능을 임의로 추가하지 않는다.
- 사용자 승인 없이 기존 코드를 전면 교체하지 않는다.
- 데이터베이스와 테이블을 임의로 삭제하지 않는다.
- DROP, TRUNCATE 등 파괴적인 SQL을 임의로 실행하지 않는다.
- MySQL 서버를 제거하거나 재설치하지 않는다.
- 테이블 구조 변경 전 현재 구조와 데이터 존재 여부를 확인한다.
- create_all은 기존 테이블 구조를 변경하지 않는다는 점에 주의한다.
- 실제 실행한 테스트만 완료로 표시한다.
- 작업 완료 후 PROGRESS.md를 갱신한다.
- 변경 파일과 변경 이유를 설명한다.
- 초보 개발자도 이해할 수 있도록 단계별로 설명한다.
- CMD 기준으로 명령어를 안내한다.
- 개발 관련 설명은 명확하고 전문적인 한국어를 사용한다.

### 테스트 데이터 명명 규칙

- 테스트용 기본키에는 `T_` 접두어를 사용한다.
- 테스트용 로그인 ID에는 `t_` 접두어를 사용한다.
- 테스트용 이름에는 `테스트`를 포함한다.
- 실제 프로젝트 데이터에는 테스트용 접두어를 사용하지 않는다.

## 10. Git 및 보안 규칙

Git에 다음 항목을 올리지 않는다.

- .env
- venv/
- __pycache__/
- *.pyc
- 실제 DB 비밀번호
- JWT 비밀키
- API 키
- 경락가 수집 결과물 `원본/`, `수집_로그.txt`, `새가격.csv`
- 실제 계정 비밀번호

Git 업로드 전 git status와 git diff를 확인한다.
Git 업로드는 보류한다. 이후 승인된 업로드는 origin/soomin 브랜치로만 진행한다.
사용자 승인 없이 commit 또는 push하지 않는다.
