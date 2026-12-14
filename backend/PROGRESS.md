
# 청과물 재고·발주 관리 시스템 개발 진행 기록

- 담당: Backend 1
- 작성일: 2026-11-27
- 현재 개발 기준: ERD v2.7 / API 명세 45개
- 백엔드 경로: D:\semi\backend

## 1. 개발 환경 구축

- [x] 프로젝트 폴더 구조 구성
- [x] Python 가상환경 venv 구축
- [x] Python 3.13 설치 경로 및 기존 venv 실행 확인
- [x] FastAPI 설치
- [x] SQLAlchemy 설치
- [x] PyMySQL 설치
- [x] python-dotenv 설치
- [x] PyJWT 설치
- [x] pwdlib 및 bcrypt 설치
- [x] requirements.txt 작성
- [x] MySQL 8.0 설치
- [x] MySQL Workbench 연결
- [x] 개인 개발용 produce_dev 데이터베이스 생성
- [x] app/database.py 작성
- [x] app/main.py 작성
- [x] Uvicorn 서버 실행 확인
- [x] FastAPI Swagger 접속 확인
- [x] FastAPI와 MySQL 연결 테스트
- [x] 루트 .gitignore 작성 및 app/.env.example 위치와 빈 비밀값 확인

## 2. 인증 기본 기능

- [x] app/.env 작성
- [x] app/core/config.py 작성
- [x] app/core/security.py 작성
- [x] JWT 환경변수 인식 테스트
- [x] JWT 알고리즘 HS256 설정
- [x] JWT 만료시간 60분 설정
- [x] bcrypt 해싱 테스트
- [x] 비밀번호 일치 및 불일치 검증 테스트
- [x] 비밀번호 UTF-8 72바이트 제한
- [x] JWT 생성 및 디코딩 테스트
- [x] 잘못된 JWT 검증 테스트
- [x] app/schemas/user.py 기본 작성
- [x] LoginRequest 기본 테스트
- [x] LoginResponse 기본 테스트
- [x] Account 응답 스키마 기본 테스트
- [x] JWT 60분 및 만료·잘못된 토큰 검증 테스트
- [ ] JWT 비밀키 교체 여부 확인
- [x] 최신 API 기준 로그인 및 내 계정 응답 스키마 보완
- [x] bcrypt 비밀번호 검증 함수 복원 및 일치·불일치·잘못된 해시 검증
- [ ] PasswordChangeRequest 추가 테스트
- [x] 로그인 요청 검증 오류에서 입력값과 민감정보 제외

현재 인증 설정:
- JWT: HS256
- 만료시간: 60분
- bcrypt: 최대 72바이트

최신 API 명세서에는 JWT 8시간이 제안되어 있으나,
현재 개인 개발에서는 60분을 유지한다.

## 3. 이전 ERD 모델 작성 이력

- [x] models/user.py 작성
- [x] models/admin_account.py 작성
- [x] models/client.py 작성
- [x] 관리자 모델 인식 테스트
- [x] 거래처 모델 인식 테스트
- [x] MySQL 테이블 생성
- [x] admin_account 및 client 테이블 구조 확인

위 모델은 이전 ERD를 기준으로 작성되었다.
최신 ERD v2.3에서는 통합 account 구조를 사용한다.

기존 user.py 및 admin_account.py는 보관 상태이며,
신규 통합 계정 구현에서는 사용하지 않는다.

## 4. 현재 MySQL 상태

데이터베이스: produce_dev

2026-11-27 읽기 전용 트랜잭션에서 MySQL 8.0.46 접속 성공.
스키마의 문자 집합은 `utf8mb4`, 정렬 규칙은 `utf8mb4_unicode_ci`이다.
`SHOW FULL TABLES`, `SHOW CREATE TABLE`, `SELECT COUNT(*)`로 확인했다.

| 테이블 | 행 수 | ERD v2.3 대비 |
|---|---:|---|
| account | 2 | 일치. 테스트 관리자와 거래처 계정 각 1건 |
| setting | 1 | 구조 일치. 2026-11-30 초기 설정 등록 |
| client | 1 | 일치. 이전 로그인 컬럼과 인덱스 제거 완료, 테스트 거래처 1건 등록 |
| price_contract | 0 | 일치 |
| price_contract_line | 0 | 일치 |
| product | 0 | 일치 |
| auction_price | 0 | 일치 |
| admin_account | 0 | 이전 관리자 계정 테이블 |
| users | 0 | 이전 테스트 계정 테이블 |

일시 기본값의 `now()`와 `CURRENT_TIMESTAMP`는 같은 의미다.
변경 직전에 `client`에 쓰기 잠금을 걸고 0행을 재확인했다.
변경 전 정의를 `sql/client_before_erd_v2_3_2026-11-27.sql`에 백업하고 내용을 검증했다.
승인 범위에 따라 `client.login_id`, `client.password_hash`, `login_id` UNIQUE 인덱스를 제거했다.
`client.client_id` 기본키와 `account.client_id → client.client_id` 외래키를 유지했다.
나머지 8개 테이블의 `SHOW CREATE TABLE` 결과는 변경 전후에 동일했다.

## 5. ERD v2.3 모델 우선 개발

팀 요청에 따라 로그인 API 구현보다
1~7번 SQLAlchemy 모델 작성을 우선한다.

- [x] 01. account.py 작성 및 검증
- [x] 02. setting.py 작성 및 검증
- [x] 03. client.py 수정 및 검증
- [x] 04. price_contract.py 작성 및 검증
- [x] 05. price_contract_line.py 작성 및 검증
- [x] 06. product.py 작성 및 검증
- [x] 07. auction_price.py 작성 및 검증
- [x] 7개 모델 통합 인식 테스트
- [x] 외래키 및 복합 기본키 검증
- [x] 기존 MySQL 테이블 구조 및 정확한 행 수 확인
- [x] 최신 ERD 구조와 MySQL 동기화
- [x] 실제 MySQL 1~7번 테이블 구조와 제약조건 정의 검증
- 보류: 전체 제약조건 동작 테스트와 실제 프로젝트 데이터 적재
- 보류: Git 업로드 준비, 팀 브랜치 확인, 커밋 및 푸시 (다음 주 예정)

`import app.models`로 공통 `Base.metadata`에 7개 모델을 등록한다.
모델 검증은 SQLAlchemy 매퍼 설정과 MySQL용 테이블 생성 SQL 컴파일로 수행했다.
실제 MySQL에서 7개 테이블의 컬럼명·순서·타입·NULL·기본값, PK, FK, UNIQUE, CHECK, 모델에 선언된 인덱스를 SQLAlchemy 모델과 대조했다. 모두 통과했고 대상 테이블은 각각 0행이었다.
ERD v2.3 모델 1~7번 작성과 MySQL 스키마 적용은 완료로 정리한다.

### 모델 명명 규칙

| 파일 | Class | __tablename__ |
|---|---|---|
| account.py | Account | account |
| setting.py | Setting | setting |
| client.py | Client | client |
| price_contract.py | PriceContract | price_contract |
| price_contract_line.py | PriceContractLine | price_contract_line |
| product.py | Product | product |
| auction_price.py | AuctionPrice | auction_price |

## 6. 인증 API 개발

- [x] 기본 JWT 인증 핵심 기능 검증 완료
- [x] 로그인 스키마에 client_name 추가
- [x] 내 계정 조회용 base_date 스키마 추가
- [x] 관리자·거래처 로그인 시나리오를 격리된 SQLite에서 서비스 수준으로 검증
- [x] services/auth_service.py 작성 및 토큰·역할·거래처 활성 상태·기준일 조회 검증
- [x] routers/auth.py 작성 및 main.py 등록
- [x] POST /api/auth/login
- [x] GET /api/auth/me 및 Bearer 인증
- [ ] 관리자 권한 검사
- [ ] 거래처 권한 검사
- [x] 비활성 거래처 로그인 및 기존 토큰 접근 차단
- [x] Swagger 테스트 관리자 로그인 200, JWT 3600초 및 토큰 없는 요청 401 (사용자 직접 확인)
- [x] Swagger 거래처 로그인·JWT 발급·Bearer 인증 및 `GET /api/auth/me`의 거래처 정보와 `base_date` 확인 (사용자 직접 확인)
- [x] `T_CL-001` 비활성화 시 신규 로그인 401 및 기존 JWT의 계정 조회 `ACCOUNT_INACTIVE`, 재활성화 후 정상 조회 확인 (사용자 직접 확인)
- [x] `produce_dev.setting` 초기 설정 등록 및 MySQL 연동 TestClient에서 Bearer 인증 후 내 계정 조회 200 확인
- [x] 격리된 TestClient에서 HTTP 200, 401, 403, 422, 503 및 OpenAPI 검증
- [x] Swagger 로그인 실패 확인 (사용자 직접 확인, 테스트 계정 등록 전 `401 INVALID_CREDENTIALS`)
- [x] `produce_dev.account`에 테스트 관리자 `T_AD-001` (`t_admin01`, `테스트 관리자`) 1건 등록 및 저장된 bcrypt 해시 검증

`GET /api/auth/me`의 `base_date`는 API 명세 필수 항목이다. 설정 행이 없을 때의 503과 `SETTING_UNAVAILABLE` 코드는 팀 명세에 명시되어 있지 않아 기존 서비스 동작을 유지하고 OpenAPI에 기록했다.

### Refresh Token Rotation (RTR)

- [x] 팀 협의로 RTR을 정식 개발 범위에 추가
- [x] 기존 인증 코드 분석 및 세션·회전·재사용 감지·폐기·로그아웃 상세 설계안 작성
- [x] 시간 정책 확정. Access Token 60분, Refresh Token 최대 120분, 세션 절대 최대 240분
- [x] 사용자 수정 설정 확인. VS Code 터미널에서 사용자가 확인한 60·120·240을 별도 설정 로딩 테스트로 재확인했고 `.env`와 `.env.example`의 세 시간 값이 일치했다.
- [x] `auth_session`, `refresh_token`의 상세 컬럼·타입·제약조건·인덱스 설계안 작성
- [ ] 쿠키·CSRF 세부 정책 및 폐기 이력 보존 기간 협의
- [ ] 거래처 비활성화·비밀번호 초기화 시 관련 세션 전체 폐기와 재활성화 후 기존 세션 차단 방식 승인
- [ ] 승인 후 ERD 및 API 명세 확정, 모델·마이그레이션 구현
- [ ] 발급·회전·재사용 감지·로그아웃과 비활성 거래처 갱신 차단 구현
- [ ] 격리 MySQL에서 동시 갱신·로그아웃 충돌 검증 및 HTTP·프론트 연동 테스트

현재는 상세 설계 검토 단계다. 기존 환경설정, Python 코드, MySQL 스키마는 변경하지 않았다. Git 업로드는 보류한다. [RTR 설계안](docs/RTR_설계안.md)

## 7. 향후 담당 기능

- [ ] 거래처 등록 및 계정 발급
- [ ] 거래처 수정 및 사용 중지
- [ ] 운영 설정
- [ ] 품목 및 품종 조회
- [ ] 경락가 이력 조회
- [ ] 가격 계약 초안 생성
- [ ] 가격 계약 추천가 계산
- [ ] 가격 계약 확정
- [ ] 계약 기간 중 가격 변경
- [ ] 계약 품종 추가 및 판매 중단
- [ ] 입고 CSV 등록
- [ ] 입고 로트 조회
- [ ] 소비기한 수정
- [ ] 품종별 재고 조회
- [ ] 소비기한별 재고 조회
- [ ] 과거 주문 기록 CSV 등록
- [ ] 판매 및 폐기 집계
- [ ] 폐기 손실 금액 (선택)
- [ ] 계약 수익성 비교 (선택)
- [ ] 대시보드
- [ ] 팀 프로젝트 통합 테스트

### 경락가 자동 수집 (REQ-47)

팀 수집 안내는 [docs/README.md](docs/README.md)에 있다. 현재 `마스터.csv`가 없어 수집 프로그램 실행과 실제 데이터 적재를 보류한다.

- [ ] 팀 마스터 데이터와 정산 매칭 파일을 확보한다. MySQL 연동 전에 `product`와 `auction_price`를 초기 적재한다.
- [ ] `DATA_GO_KEY` 환경변수로 KAMIS 도매가와 aT 정산가 API를 연동하고 `product.market`에 따라 품종별 수집 시장을 적용한다.
- [ ] 마지막 수집일 7일 전부터 실행일까지 다시 수집한다. `auction_price`에 품목·품종·날짜 복합 기본키로 UPSERT하는지 검증하고 일일 실행을 설정한다.
- [ ] 시연 기준일(`setting.base_date`, 2026-10-30) 뒤의 경락가가 업무 조회에 포함되지 않는지 검증한다.
- [ ] Git 업로드 전 API 인증키와 `원본/`, `수집_로그.txt`, `새가격.csv`가 업로드 대상에 포함되지 않았는지 확인한다.

## 8. 현재 작업 위치

ERD v2.3의 1~7번 SQLAlchemy 모델 작성 및 MySQL 스키마 적용을 완료했다. 인증 서비스와 라우터를 연결하고 격리 HTTP 테스트를 완료했다. 실제 프로젝트 데이터 적재, REQ-47 수집, Git 업로드, 전체 DB 제약조건 테스트는 보류한다.

다음 작업:
1. 기존 가상환경을 사용한다. `py -0p`에서 `C:\Users\PC\AppData\Local\Programs\Python\Python313\python.exe`를 확인했고, `venv\Scripts\python.exe -B -V`가 Python 3.13.13을 출력했다. 제한된 실행 환경에서는 해당 경로 접근이 거부되어 DB 조회는 Codex 런타임과 기존 PyMySQL로 수행했다.
2. 후속 관리자·거래처 전용 라우터에서 기존 서비스의 역할별 접근 검사를 연결한다.
3. 팀과 초기 설정 누락 시 `503 SETTING_UNAVAILABLE`을 공통 API 명세에 추가할지 확인한다.

## 9. 미확정 및 협의 필요 사항

- 팀 전체 JWT 유효시간 통일
- 거래처 본인 비밀번호 변경 API
- 시세 이탈 알림 확인 API의 200/204 응답 통일
- 기준 날짜 변경 API 담당자
- 가상 데이터 최종 적재 방식
- 기준 날짜 시점의 재고 스냅샷
- Git 저장소 구조 및 브랜치 규칙
- 머신러닝 예측 결과 연동

## 10. 작업 이력

### 2026-11-27

- 기본 인증 기능 테스트 완료
- 관리자 및 거래처 분리형 모델 테스트 완료
- ERD v2.1에서 v2.2로 변경
- 관리자와 거래처 계정을 account로 통합
- ERD v2.3으로 변경
- price_alert_check 테이블 추가 확인
- 판매 가능 품종 기준 7일 확정
- 개인 MySQL 개발 방식 확정
- 로그인 유지시간 60분 유지 결정
- Backend 1의 1~7번 모델 우선 작성 결정
- VS Code Codex 연동을 위한 개발 지침 및 진행 기록 작성
- ERD v2.3 모델 7개를 반영하고 오프라인에서 MySQL용 SQL 생성을 검증
- 기존 스키마를 확인한 뒤 명시적으로 적용할 수 있도록 서버 시작 시 자동 테이블 생성 제거
- `produce_dev`의 9개 테이블 구조와 행 수를 읽기 전용으로 확인. 1~7번 중 `client`에만 이전 로그인 필드가 남아 있음
- 접근 제한 밖에서 기존 Python 3.13.13 설치와 venv 실행 확인. 가상환경 변경 없음
- 승인 후 `client` 0행 재확인 및 스키마 백업, 이전 로그인 컬럼과 UNIQUE 인덱스 제거, 1~7번 실제 MySQL 구조 검증 완료
- 인증 개발 재개. 로그인 응답의 거래처 이름과 내 계정 응답의 기준일을 추가하고 bcrypt 검증 함수를 복원했다. 임시 JWT 키로 3600초 만료 및 만료 토큰 거부를 확인했다
- 팀 경락가 수집 안내를 바탕으로 REQ-47 개발 지침과 향후 작업을 기록했다. 마스터 데이터가 없어 수집 실행과 적재를 보류했다.

### 2026-11-30

- 통합 계정 인증 서비스에서 기존 bcrypt·JWT 함수와 응답 스키마를 재사용했다.
- 인메모리 SQLite에서 관리자·거래처 로그인, JWT 3600초, 토큰 누락·오류·만료, 역할 불일치, 토큰 발급 후 거래처 비활성화, 기준일 조회 및 설정 누락을 검증했다. 실제 MySQL에 데이터를 적재하지 않았다.
- 인증 라우터를 FastAPI에 연결하고 요청 검증 오류에 공통 422 응답을 적용했다. 인메모리 SQLite와 TestClient로 HTTP 테스트 6개를 실행해 모두 통과했다. 관리자·거래처 로그인 및 계정 조회, JWT 3600초, 토큰 오류, 거래처 비활성화, 민감 입력값 제거, 초기 설정 미등록, OpenAPI를 확인했다.
- 사용자가 MySQL Workbench에서 `account`가 0행임을 확인했고, 계정 등록 전 Swagger에서 로그인 실패 응답 `401 INVALID_CREDENTIALS`를 확인했다.
- 기본키와 로그인 ID 중복을 확인한 뒤 테스트 관리자 한 건을 등록했다. 커밋 후 별도 세션에서 계정 정보, `client_id = NULL`, bcrypt 해시 일치를 확인했다. Swagger 로그인 성공 테스트는 남아 있다.
- 테스트 데이터 명명 규칙을 AGENTS.md에 추가했다. 실제 프로젝트 데이터 적재와 Git 업로드는 계속 보류한다.
- 사용자가 Swagger에서 `t_admin01` 로그인 200과 JWT 3600초, 토큰 없는 접근 401, 초기 설정 누락 상태의 `GET /api/auth/me` 503 `SETTING_UNAVAILABLE`을 확인했다.
- `produce_dev.setting`이 0행임을 확인한 뒤 `id=1`, `base_margin=0.2500`, `min_margin=0.1000`, `lead_days=1`, `contract_start=2023-11-06`, `base_date=2026-10-30`을 등록하고 커밋 후 재조회했다.
- 기존 토큰 생성 함수와 실제 MySQL을 연결한 TestClient로 `GET /api/auth/me`의 토큰 없음 401과 유효한 테스트 관리자 Bearer 토큰 사용 시 200 및 `base_date=2026-10-30`을 확인했다. 인증 코드는 변경하지 않았고 RTR은 설계 단계로 유지했다.
- `produce_dev`에서 중복 확인 후 테스트 거래처 `T_CL-001`과 테스트 계정 `T_US-001`(`t_client01`, `user`)을 한 트랜잭션으로 등록했다. 기존 `hash_password`를 재사용했다. `client`는 0→1행, `account`는 1→2행이다.
- `sql/backend1_dev.sql`의 검증용 SELECT 4개로 거래처, 계정, 기존 관리자, PK·FK 연결을 확인했고 커밋 후 JOIN을 재확인했다. 기존 관리자, `setting`, 스키마, Python 및 SQL 파일은 변경하지 않았다. RTR 구현과 Git 업로드는 보류한다.


### 2026-12-01 · ERD v2.7 STEP 01

- 루트 docs의 ERD v2.7과 API 45개 명세를 확인했다. backend의 AGENTS.md와 기존 진행 기록에는 이전 경로·버전 표기가 남아 있다.
- Setting의 lead_days를 제거하고 safety_rate DECIMAL(5,4) NOT NULL DEFAULT 0.0500을 반영했다. 프로젝트 코드에서 기존 setting 모델 외 lead_days 참조는 발견되지 않았다.
- AuthSession과 RefreshToken을 추가해 공통 Base에 기존 11개와 함께 13개를 등록했다. ERD 15·16절의 CHECK 후보는 모델에 반영했으며 팀 최종 검토가 남아 있다.
- 13개 모델의 MySQL CREATE TABLE 및 선언된 CREATE INDEX 오프라인 컴파일, PK·FK·UNIQUE·CHECK·NULL·타입·기본값 검증, 매퍼 설정 및 기존 앱·인증 import를 확인했다.
- DB 연결을 차단한 ASGI HTTP 확인에서 인증 없는 내 계정 조회 401, 빈 로그인 요청 422, OpenAPI 200을 확인했다. 기존 테스트 스위트와 MySQL DDL 실행은 수행하지 않았다.

### 2026-12-01 · ERD v2.7 STEP 02

- 기존 앱 DB 설정으로 produce_dev의 MySQL 8.0.46에 읽기 전용 접속했다. 9개 테이블의 컬럼, 자료형, NULL, 기본값, 자동 증가, PK·FK·UNIQUE·CHECK·INDEX, 문자셋·정렬 규칙, 실제 건수를 확인했다. 전체 기본 문자셋은 utf8mb4, 정렬 규칙은 utf8mb4_unicode_ci이며 9개 테이블은 모두 InnoDB이다.
- 행 수는 account 2, client 1, setting 1, admin_account·users·product·auction_price·price_contract·price_contract_line 각각 0이다. setting에는 lead_days 값 1이 남아 있고 safety_rate는 없다. 나머지 기존 ERD 업무 테이블 6개의 조회 항목은 모델과 일치했다.
- auth_session·refresh_token 및 팀 협업 대상 customer_order·order_line·inventory_lot·daily_sales는 모델만 있고 DB에 없다. inventory_lot 모델에는 in_date가 없다. sales_forecast·price_forecast·price_alert_check는 DB와 공통 Base 등록 양쪽에 없다. admin_account·users는 빈 레거시 테이블로 확인했다.
- data/마스터.csv와 data/품종_소비기한.csv는 UTF-8 BOM이며 각각 150861행, 135행이다. 품목·품종 키 집합 135개가 일치했고 소비기한 파일의 품종 키와 마스터의 품목·품종·날짜 키는 중복이 없었다. 품종명·품목명이 일치하고 시장·등급은 품종별로 일정했다.
- AGENTS.md의 경로, ERD/API 버전, RTR 정책과 향후 origin/soomin 업로드 규칙을 갱신했다. 스키마 변경 순서와 백업·복구 계획을 검토했으며 DDL·DML, CSV 적재, Git 변경은 수행하지 않았다.


### 2026-12-01 · ERD v2.7 STEP 03 사전 점검

- soomin 브랜치와 기존 앱 설정의 연결 대상 produce_dev(MySQL 8.0.46)를 확인했다. 읽기 전용 재조회에서 STEP 02의 전체 테이블 9개, 각 테이블 행 수와 등록 모델의 컬럼 집합이 유지됐다. setting의 lead_days, account PK 및 FK 대상 문자셋·정렬 규칙을 확인했다.
- Git 외부의 사용자 전용 디렉터리에 produce_dev 백업을 생성했다. mysqldump 종료 코드 0, 11,726바이트, 9개 테이블 정의와 3개 데이터 구간, 완료 표시를 확인했다. 원본 DB를 선택하는 USE·CREATE DATABASE 및 DROP TABLE 구문은 발견되지 않았다. 격리 DB 복원은 실행하지 않았다.
- 모델과 적용 후보 SQL을 대조했다. 이번 적용 후보는 safety_rate 추가 및 auth_session·refresh_token 생성이다. lead_days는 유지하고 RTR CHECK 후보 8개는 제외한다. 세 DDL과 변경 후 검증은 명시적 승인 대기 상태다.


### 2026-12-01 · STEP 03-A 명세 정합성

- database.py에 공통 MYSQL_OPTIONS(InnoDB, utf8mb4, utf8mb4_unicode_ci)를 추가했다. 팀 예측 모델 두 개의 직접 import 및 MySQL DDL 오프라인 컴파일을 확인했다. 앱 시작 시 등록은 기존 13개를 유지했다.
- main.py 422 처리에서 선언된 요청 필드명과 배열 인덱스를 보존하고 동적 키와 입력값은 노출하지 않도록 했다. UNAUTHORIZED의 메시지만 최신 명세에 맞췄다.
- DB 연결을 차단하고 기존 앱 import, OpenAPI, ASGI HTTP 6건(로그인 필드, from·unit, 경로·중첩·배열과 동적 키, 깨진 JSON, 토큰 없음, 자격 증명 실패)을 확인했다. MySQL DDL·DML과 CSV 오류 처리, 팀 API, RTR 구현은 변경하지 않았다.


### 2026-12-01 · STEP 03-1 백업 복원 검증

- 기존 produce_dev 백업 11,726바이트와 SHA-256을 확인했다. 덤프 완료 시각을 제외하고 현재 원본 덤프와 일치했으며, 기존 파일을 유지했다. 복원 입력에 USE·CREATE DATABASE·DROP 및 원본 스키마 직접 참조가 없음을 확인했다.
- 새 produce_dev_restore_test에만 복원했다(mysql 종료 코드 0). 원본과 검증용 DB의 문자셋·정렬 규칙은 utf8mb4·utf8mb4_unicode_ci다. account 2행, client 1행, setting 1행, 나머지 6개 0행의 전체 데이터와 구조를 대조했다.
- 일부 SHOW CREATE TABLE 출력에 복원본의 열 문자셋이 명시적으로 표시됐다. 해당 표기만 정규화한 DDL과 INFORMATION_SCHEMA의 실제 열 문자셋·정렬 규칙, 타입·NULL·기본값·자동 증가를 별도로 대조했고 모두 일치했다. PK·FK·UNIQUE·CHECK·INDEX도 동일했다.
- 복원 이후 원본 덤프를 다시 비교해 변경이 없음을 확인했다. 검증용 DB는 보존했다. 원본 스키마 동기화는 실행하지 않았다.


### 2026-12-01 · STEP 03-2 스키마 동기화

- soomin 및 produce_dev(MySQL 8.0.46)를 확인했다. 실행 코드에 lead_days 참조가 없었으며, 직전 원본 덤프와 기존 검증 백업 및 복원본의 구조·데이터가 일치했다.
- 승인된 순서대로 setting.safety_rate 추가, auth_session 생성, refresh_token 생성, setting.lead_days 삭제를 적용했다. 각 문장 직후 검증했고, 실제 실행 SQL을 sql/step03_2_erd_v2_7.sql에 기록했다.
- 실제 테이블은 9개에서 11개로 증가했다. account 2행, client 1행, setting 1행의 유지 대상 값과 나머지 기존 테이블의 구조 및 전체 데이터를 대조했다. safety_rate는 0.0500이며 신규 테이블은 각각 0행이다.
- 신규 테이블의 타입, PK·FK(RESTRICT)·UNIQUE·INDEX, InnoDB와 정렬 규칙을 검증했다. RTR CHECK 8개는 모델에만 있다. 공통 Base 13개 유지, 팀 협업 모델 4개는 DB 미생성, 레거시 2개는 보존 상태다.
- FastAPI의 DB 상태 확인 및 OpenAPI 요청은 각각 HTTP 200이었다. Python과 백업·검증용 DB는 변경하지 않았고, CSV 적재와 RTR 서비스 구현 및 Git 업로드는 수행하지 않았다.


### 2026-12-01 · STEP 04 마스터 초기 적재 코드

- data/마스터_적재.py를 구현했다. 기본 모드에서 파일 위치 기준으로 두 CSV를 확인하며, 실제 적용은 --apply 옵션에서만 수행한다. 기존 수집 스크립트와 CSV는 유지했다.
- 원본 UTF-8 BOM 파일에서 product 135행, auction_price 150,861행을 구성했다. 코드의 앞자리 0, 소비기한 4~21일, 기준 날짜 이후를 포함한 전체 경락가와 freq 미저장을 확인했다.
- 인메모리 SQLite에서 전체 적재 및 재실행(추가 0건), 기존 품종·가격 충돌, 후속 배치 SQL 오류 시 전체 롤백을 검증했다. 임시 CSV 오류 사례 10개와 앱 import·OpenAPI 로딩도 확인했다.
- produce_dev 읽기 전용 재조회 결과 product와 auction_price는 각각 0행이다. STEP 04에서 실제 MySQL 적재 및 스키마 변경은 수행하지 않았다.


### 2026-12-01 · STEP 05 마스터 실제 초기 적재

- soomin과 produce_dev(MySQL 8.0.46)를 확인했다. 적재 및 재실행 직전에 다른 활성 DB 작업·쓰기 트랜잭션·활성 DB 이벤트가 없음을 확인했고, 실행 중인 가격 수집·적재 Python 프로세스도 사전에 점검했다.
- 기존 검증 백업과 복원용 DB를 보존하고, 최신 11개 테이블을 포함한 신규 백업을 Git 외부 사용자 전용 경로에 생성했다. mysqldump 종료 코드 0, 13,882바이트, SHA-256 재조회, 11개 테이블 정의 및 기존 데이터 구간을 검증했다.
- 지정 가상환경에서 기본 검증 및 --apply를 실행했다. product 0→135행, auction_price 0→150,861행, 최초 15.4초였다. 같은 명령 재실행은 8.7초, 신규 삽입은 두 테이블 모두 0행이다.
- CSV와 모든 복합 키·값 및 품종별 경락가 건수를 대조했다. 기간은 2021-01-04~2026-11-21, 소비기한은 4~21일이며 코드의 앞자리 0을 보존했다. NULL·키 중복·FK 누락은 0건이다.
- 기준일 2026-10-30 가격 97행, 기준일 포함 최근 7일(10-24~10-30) 101품종, 기준일 이후 1,537행을 확인했다. 최근 평균은 151/00 3,036.00원, 152/00 1,650.17원, 211/98 504.00원이다.
- 전체 스키마 및 적재 대상 외 모든 테이블의 데이터가 적재 전후 동일했다. FastAPI DB 상태 확인 및 OpenAPI는 HTTP 200이었다. 기존 Python·CSV·스키마 변경, 수집 실행, Git 업로드는 수행하지 않았다.


### 2026-12-01 · STEP 06-A RTR 핵심 서비스

- rtr_service.py에 로그인 세션·최초 토큰, Refresh Token 회전과 재사용 폐기, RTR Access JWT 검증, 단일 로그아웃, 호출자 트랜잭션에 참여하는 계정 일괄 폐기를 구현했다. 기존 auth_service와 라우터는 유지했다.
- 실제 UTC와 60·120·240분 정책, UUID 세션 및 SHA-256 다이제스트를 사용한다. 쓰기 시 client→account→auth_session→refresh_token 순서로 잠그며 재사용은 폐기를 커밋한 뒤 일반 401을 반환한다.
- 신규 격리 MySQL 8.0.46의 최종 테스트 9개가 통과했다. 두 독립 연결에서 토큰 조회 후 동시 회전을 시도해 성공 한 건, 401 한 건, 계열 폐기 커밋을 확인했다. 회전 실패 롤백, 만료 경계, 개별 만료 이후 재사용, 로그아웃, 일괄 폐기·재활성화, 엄격한 클레임 검증과 기존 로그인·내 계정 조회도 확인했다.
- 테스트 스키마는 별도 이름으로 생성·보존했다. produce_dev 읽기 전용 확인은 account 2, client 1, setting 1, product 135, auction_price 150861, 인증 테이블 각 0행이다. 운영 스키마와 restore_test는 수정하지 않았다.
- RTR 서비스는 로그인·권한 검사 라우터에 미연결이다. STEP 06-B에서 쿠키·CSRF·갱신·로그아웃을 연결한다. DB CHECK 8개, 폐기 사유 및 비활성 오류 우선순위 등 팀 검토 조건은 보류 상태를 유지한다.


### 2026-12-01 · STEP 06-B RTR API 및 공통 인증

- 로그인에 세션과 Refresh 쿠키 발급을 연결하고, 갱신·로그아웃을 추가했다. /me 및 기존 팀원 API는 기존 authenticate_token 호출을 통해 RTR 세션을 검사한다. 팀원 라우터 파일은 수정하지 않았다.
- API 명세안대로 Origin·X-CSRF-Protection, 자격 증명 CORS, HttpOnly·SameSite=Strict·경로 제한과 남은 수명 내 Max-Age, 토큰 응답 no-store를 적용했다. RTR_ENV 기본은 production(Secure), 허용 Origin은 명시 설정이 필요하다. local의 루프백 HTTP에서만 Secure 예외를 적용한다. 실제 .env는 수정하지 않았다.
- 신규 격리 MySQL에서 서비스 및 ASGI HTTP 테스트 15개를 통과했다. 대표 관리자 API 4종의 관리자 200·거래처 403·구형 토큰 401, 로그인·내 계정·회전·재사용·로그아웃·절대 만료·비활성 거래처·쿠키·CSRF·CORS·422·OpenAPI를 확인했다. 별도로 환경 설정 사례 6개를 검증했다.
- 기존 tests/ 제외 규칙은 유지하고 이미 추적 중인 test_refresh_token.py를 확장했다. httpx2 미설치로 기존 TestClient 스위트는 실행하지 않았다. 구형 JWT를 발급하는 기존 테스트 픽스처에는 새 계약에 맞춘 별도 갱신이 필요하다.
- produce_dev는 읽기 전용으로 확인했다. account 2, client 1, setting 1, product 135, auction_price 150861, 인증 테이블 각 0행이다. 팀 검토 항목과 RTR DB CHECK 8개는 보류했고, Git 변경 명령은 실행하지 않았다.


### 2026-12-01 · STEP 07 거래처 관리

- 빈 거래처 스키마·서비스·라우터를 채우고 기존 require_admin과 RTR 세션 팩토리를 연결했다. API 9 목록, 11 부분 수정, 12 비밀번호 초기화를 구현했다. API 10은 거래처·계정 및 최초 계약 초안 헤더의 원자적 생성까지 완료했다. 추천가와 최초 품종 계약 줄은 STEP 10 의존성으로 남았다.
- 목록은 기준일 이하 첫 주문일을 집계하고 미기록 record_days는 0으로 처리한다. 예측 API의 첫 출고 주문일과 구분한다. produce_dev에 customer_order가 없어 빈 이력 대신 503 ORDER_HISTORY_UNAVAILABLE을 반환하는 것을 읽기 전용으로 확인했다.
- 등록 ID는 setting 단일 행 잠금 아래 표준 접두어의 숫자 최대값을 기준으로 발급한다. 테스트 식별자는 제외하며, 로그인 중복 사전 검사와 DB UNIQUE 경쟁을 모두 409로 처리한다. 계약 종료일은 현재 14일 주기의 끝이다.
- 담당자 이름은 연결된 user 계정 표시 이름에 동기화한다. 비활성화와 비밀번호 초기화는 client→account→auth_session 순으로 잠그고 같은 트랜잭션에서 세션을 폐기한다. 재활성화 시 이전 세션을 되살리지 않는다. 초기화 필드는 new_password, 최소 1바이트·최대 72바이트는 현재 구현상 가정이다.
- 신규 격리 MySQL에서 거래처 9개 및 기존 RTR 15개 테스트가 모두 통과했다. 독립 연결로 중복 등록, 비활성화와 갱신, 비밀번호 초기화와 로그인의 경합을 확인했고, 강제 오류 시 등록·비활성화·초기화 롤백도 검증했다. 환경 설정 6개, OpenAPI 및 FastAPI DB 상태 확인도 통과했다.
- test_clients.py는 기존 tests/ 규칙으로 Git 제외되며 규칙은 유지했다. httpx2가 필요한 기존 TestClient 스위트는 실행하지 않았다. produce_dev의 스키마나 데이터에 쓰지 않았고 기존 행 수, 마스터 135·150861행, 인증 테이블 0행을 읽기 전용 확인했다.


### 2026-12-01 · STEP 07-A RTR 회귀 테스트 호환성

- 입고·재고·통계·대시보드·기존 인증 테스트의 로그인에 테스트용 Origin과 CSRF 헤더를 전달하고, 읽기 및 RTR 세션 쓰기 의존성을 테스트별 인메모리 SQLite로 연결했다. SQLite에서만 Refresh Token PK를 INTEGER로 선언해 자동 증가를 재현했다. 기존 업무 단언과 구형 JWT 거부 검증은 유지했다.
- 원본 DB 연결을 차단한 상태에서 입고 5, 재고 3, 통계 5, 대시보드 2개가 통과했다. 별도 신규 MySQL에서 RTR 15개와 거래처 9개가 통과했다. 설정 6개와 OpenAPI 로딩도 확인했다.
- FastAPI 0.165.0·Starlette 1.10.0을 확인했다. 현재 httpx2와 httpx가 없어 기존 TestClient 인증 6개는 미실행이다. 패키지 설치 및 requirements 변경은 하지 않았다.
- backend/.gitignore 끝 줄바꿈만 복원했고 tests/ 제외 규칙은 추가하지 않았다. 팀원 업무 코드와 동작은 변경하지 않았다. produce_dev에 쓰지 않았고 마스터 및 인증 테이블 건수가 동일함을 읽기 전용으로 확인했다.


### 2026-12-01 · Git 업로드 전 최종 회귀 확인

- 사용자가 CMD에서 httpx2 2.17.0, httpcore2 2.17.0, truststore 0.10.5 설치를 확인했다. pip check는 No broken requirements found였으며 app.tests.test_auth는 6/6 통과했다(Ran 6 tests in 2.024s / OK). 위 STEP 07-A의 기존 인증 미실행 상태는 이 결과로 해소됐다.
- 이전 검증과 합산해 기존 업무 15/15, RTR 15/15, 거래처 9/9, 환경설정 6/6, 기존 인증 6/6으로 총 51/51을 확인했다.
- 별도 테스트 의존성 관리 파일이 없어 새 파일을 추가하지 않았다. 테스트 환경에서만 `D:\semi\venv\Scripts\python.exe -m pip install httpx2==2.17.0`으로 설치한다. 운영 requirements.txt는 유지한다.
- API 9는 개발 DB의 customer_order 의존성이 남아 있고, API 10은 최초 계약 초안 헤더까지 부분 완료다.
- 최종 검토에서 원본 MySQL 연결을 차단한 상태로 기존 인증 6개를 재실행해 모두 통과했다. Git 등록 후보 20개의 민감정보 패턴 검사와 Python 구문 검사 및 git diff --check도 통과했다.


### 2026-12-02 · STEP 08 운영 설정 API

- 관리자 RTR 권한을 재사용해 API 13 GET 및 14 PATCH /api/admin/settings를 등록했다. id=1 운영 설정과 기존 14일 상수를 사용하며, 행이 없으면 503 SETTING_UNAVAILABLE을 반환한다.
- PATCH는 base_margin·min_margin·safety_rate만 부분 변경한다. 단일 행 잠금 아래 저장하고 커밋 후 반환한다. 빈 요청은 기존 값을 반환하고 계약·주문·재고는 건드리지 않는다.
- DECIMAL(5,4)와 유한수 검증을 적용했다. 음수 금지, safety_rate 0~1은 구현상 정책이며 base_margin·min_margin은 자료형 범위 외 별도 상한·순서 제약을 추가하지 않았다.
- 격리 MySQL에서 신규 설정 7개와 기존 거래처·RTR 24개가 최종 통과했다. 원본 DB에서 제공되는 값과 데이터 건수는 읽기 전용으로 확인했다. 모델과 스키마, 운영 데이터, 기존 백업·복원 DB는 변경하지 않았다.
- API 15와 기준일 변경에 따르는 업무 동작은 STEP 11에서 진행한다. Git 변경 명령은 실행하지 않았다.

### 2026-12-02 · STEP 08-A OpenAPI 요청 스키마 정합성 보완

- PATCH 요청의 비율 필드 생략을 허용하면서 명시적인 null은 거부하도록 기존 동작을 유지했다. Pydantic 2.14.4의 SkipJsonSchema[None]과 Field(default_factory=lambda: None)를 사용해 OpenAPI의 null 타입 및 default: null 표시를 제거했다.
- 실제 FastAPI OpenAPI의 PATCH 요청 참조 스키마를 검사했다. 세 비율 필드는 필수가 아니며 null 타입과 null 기본값을 표시하지 않는다. 빈 객체 및 부분 수정은 성공하고 명시적인 null은 422를 반환한다. 기존 Decimal 정밀도와 입력 범위 검증은 유지했다.
- 격리 MySQL에서 운영 설정 7개, 거래처 관리 9개, RTR 인증 15개가 모두 통과했다. 총 31/31개, 실행 시간 16.677초였다. produce_dev에는 쓰기 작업을 하지 않았다.
- ClientUpdate의 여섯 필드에서도 동일한 OpenAPI 불일치를 확인했다. 거래처 관리 스키마는 수정하지 않고 후속 보완 대상으로 남겼다.


### 2026-12-02 · STEP 09 품종 및 경락가 조회

- API 2는 공통 RTR 인증으로 전체 품종과 분류·이름 필터를 제공한다. LIKE 특수문자는 일반 문자로 검색하고 코드는 문자열로 유지한다.
- API 42는 관리자 RTR 인증을 재사용한다. 조회 이력은 기준일까지 제한하고, P7·P3는 조회 기간과 별개로 기준일을 포함한 7일·3일 내 실제 가격으로 계산한다. P7만 이전 가격으로 대체하며, 기준일까지 가격이 전혀 없으면 null이다. 내부 평균은 Decimal, 응답은 ROUND_HALF_UP으로 정수화한다.
- 입고 조회와 동일하게 종료일만 있으면 그 날짜부터 29일을 소급한 시작일을 사용한다. 기준일로 종료일을 제한한 뒤 범위가 비면 prices는 빈 배열이다.
- 신규 가격 테스트 6개, 운영 설정 7개, 거래처 9개, RTR 15개, 기존 인증 6개가 통과했다. 총 43개, 20.814초. 회귀 중 공용 픽스처의 품종과 비활성 거래처 403 정책에 맞춰 신규 테스트를 수정했다.
- produce_dev 읽기 전용 검증 결과 품종 135개, 가격 150,861건, 기준일 2026-10-30이다. 대표 품종 151/00, 152/00, 211/98의 P7은 각각 3036.00, 1650.17, 504.00원으로 STEP 05와 일치했다. 152/04는 2026-06-08 가격 2750원을 P7으로 사용했고 P3는 null이었다.
- 기존 STEP 08-A 기록은 유효한 UTF-8 파일 안에 물음표 문자로 저장된 손상이 확인됐다. 해당 기록은 수정하지 않았다.
- STEP 09 후속 수정으로 조회 서비스 파일명을 `price_service.py`로 바로잡고 라우터 및 테스트 참조를 갱신했다. 서비스 구현은 파일 해시로 동일함을 확인했다. 격리 테스트 43개(25.461초)와 OpenAPI 검증을 통과했다.


### 2026-12-02 · STEP 10-A 계약 추천가 계산 및 예측 연동

- sellable_product_keys는 기준일에 유효하고 잔량이 있는 재고 또는 최근 7일의 실제 경락가가 있는 품종을 복합키로 조회한다. P7 과거 대체는 판매 가능 판정에 사용하지 않는다.
- recommend_product와 recommend_client_products는 기존 price_averages의 Decimal P7과 정확한 기준일의 PriceForecast를 사용한다. use_model=0이면 P2를 P7으로 대체하고 저장된 완충분·변동성은 유지한다. 기준일까지 가격이 없는 품종은 거래처 목록에서 제외하고, 예측 누락이나 저장 범위 오류는 조합을 중단한다.
- calculate_recommended_price는 C=(P7+P2)/2, A=(P7+P2*(1+b))/2*(1+m), B=max(P7,P2)*(1+min_margin), m=base_margin+margin_adj를 계산한다. max(A,B)를 10원 단위 ROUND_HALF_UP으로 반올림한다. 기존 계약 주기와 최초 헤더 생성은 유지했다.
- 순수 계산 5개와 신규 격리 MySQL 2개가 통과했다. 첫 격리 실행에서 계정 FK 테이블 누락을 확인해 픽스처를 보완했다. user_order_detail.py의 router ImportError로 STEP 09 회귀 43개는 재실행하지 않았다.
- produce_dev 읽기 전용 조회에서 품종 135개, 가격 150861건, 기준일 2026-10-30, 미래 가격 1537건, P7 산출 가능 135품종, 최근 7일 가격 조건 충족 101품종을 확인했다. inventory_lot 및 price_forecast가 없어 전체 판매 가능 수, 예측 분포, 실제 추천 가능 수는 산출하지 못했다.
- PriceForecast는 예측 조회 시 가져오며, 해당 시점에 공통 Base.metadata에 등록된다. 공용 모델 등록 파일은 그대로다. 예측 누락 처리 정책과 완충분 30% 제안 대비 DB 허용 범위 0~1은 팀 협의 사항이다.
- main.py와 database.py는 작업 전후 해시 및 Git diff로 동일함을 확인했다. STEP 10-B에서는 호출자 트랜잭션에서 최초 계약 줄 저장에 결과를 연결한다. API 10은 부분 완료이며 신규 API 등록 및 Git 작업은 보류했다.


### 2026-12-02 · STEP 10-B 최초 계약 초안 줄 저장

- 기존 API 10의 create_client에서 설정 잠금·중복 검사·거래처 및 계정 생성 후 최초 계약 헤더를 flush하고, add_draft_contract_lines로 STEP 10-A 추천 결과를 저장한다. 계약 줄까지 flush한 후 기존 201 응답을 반환한다. 기준일 2026-10-30의 최초 계약은 2026-11-01까지이며 valid_from은 시작일과 같다.
- 거래처·계정·헤더·줄은 동일 트랜잭션으로 저장한다. 예측 행과 재고·예측 테이블 누락은 503 CONTRACT_RECOMMENDATION_UNAVAILABLE, 잘못된 계산·저장 오류는 공통 500, 로그인 ID 중복은 기존 409다. 입력 오류 원문이나 DB 정보는 응답에 넣지 않는다.
- 예측 누락 시 전체 등록 중단과 정상 후보 0개인 경우 빈 초안 허용은 잠정 정책이다. API 19 명세는 빈 계약 확정을 400으로 정한다. 신규 거래처에 첫 계약만 만들므로 기존 동일 거래처와 기간이 겹치지 않으며 기존 복합 UNIQUE를 유지한다.
- STEP 10-A 7개와 STEP 10-B 격리 서비스 5개가 통과했다. 총 12개, 4.344초. 계약 줄 값, 기존 주문·계약 보존, 예측 누락, 필수 테이블 누락, flush 후 오류와 PK 충돌 롤백, 독립 연결에서 동시 등록 및 로그인 ID 중복을 검증했다.
- 기존 거래처·가격 HTTP 픽스처를 갱신했다. 주문 상세 라우터 ImportError로 기존 관련 43개는 미실행이다. API 10의 저장 경로는 구현했고 HTTP 201 통합 확인은 남아 있다.
- produce_dev에는 계약 헤더·줄 테이블이 있고 재고·예측 테이블은 여전히 없다. 읽기 전용으로 확인했다. main.py와 database.py는 SHA-256과 Git diff가 작업 전후 일치했다. A/B 변경은 로컬에 보존했다.


### 2026-12-02 · STEP 10-AB 통합 검증

- soomin HEAD 6dc909f에서 FastAPI import와 OpenAPI 생성에 성공했다. OpenAPI 경로는 24개이며 주문 상세 라우터도 등록되었다.
- 핵심 55개 수집 후 기존 인증 6개, 계약 계산·저장 12개, 분리 실행한 RTR 15개가 통과했다. 거래처 9개·설정 7개·품종 및 경락가 6개는 하위 픽스처가 inventory_lot을 재생성해 미실행이다. 테스트 본문 실패 0개, 클래스 초기화 오류 1개다. 팀원 업무 테스트 15개는 별도로 모두 통과했다.
- 보충 API 10 검증은 격리 MySQL에서 HTTP 201 및 기존 응답 필드, 거래처·계정·헤더·계약 줄 저장, use_model=0의 pred_price NULL, 401·403·409·503과 롤백을 확인했다. 보충 검증은 55개 합계에 포함하지 않았다.
- 첫 통합 실행은 보충 HTTP 검증 포함 17.344초였고, RTR 분리 실행은 7.645초였다. 원본 DB 엔진 연결을 차단했다. 공용 파일 해시와 Git diff는 변경되지 않았다.
- 테스트 초기화 수정은 사용자 승인 대기다. 예측 누락·빈 초안 정책과 재고·예측 데이터 연동은 기존 후속 사항이다. Push와 PR 생성은 최종 재검증까지 보류한다.


### 2026-12-02 · STEP 10-AB-1 테스트 픽스처 중복 생성 수정

- RefreshTokenTest가 생성하는 inventory_lot을 ClientAPITest의 생성 목록에서 제거했다. 테스트 검증과 서비스 로직은 유지했다.
- 핵심 회귀 55/55개(24.199초), 팀원 업무 API 15/15개(8.562초)가 이번 격리 실행에서 통과했다. 실패와 미실행은 각각 0개다. 기존 팀원 15/15 결과는 별도 이전 기록이다.
- 기존 API 10 HTTP 테스트에서 201과 계약 줄 저장, 관리자 권한 및 중복 로그인 409를 다시 확인했다. 이전 보충 HTTP의 503 및 NULL 예측가 검증은 별도이며, 이번 계약 서비스 회귀에서도 누락 시 롤백과 NULL 저장을 확인했다.
- 원본 DB 엔진 연결을 차단했고 FastAPI import와 OpenAPI 24개 경로를 확인했다. 공용 파일은 작업 전후 SHA-256과 Git diff로 확인했다.


### 2026-12-02 · STEP 10-C 계약 관리 및 기본 조회

- API 3 현재 계약, API 16 계약 목록, API 17 계약 상세, API 20 기간 중 계약 변경을 연결했다. 최신 유효 줄 선택은 _latest_by_product로 공유한다. API 3은 최신 줄이 판매 중단이면 품종을 제외하고 관리자 필드를 반환하지 않는다.
- 창구별 RTR 권한을 재사용했다. API 16은 client_id, status, date로 조회하며 date는 시작일과 종료일 양쪽을 포함한다. 목록 상세 계약은 명세 요약만 있고 프론트엔드 호출부가 없어 헤더 배열로 제공한다. API 17은 모든 이력과 저장된 추천 근거를 반환한다. 미래 초안의 current는 명세 예시대로 시작일 기준이며 판매 중단 상태도 최신 줄로 표시한다.
- API 20은 설정과 계약 헤더를 순서대로 잠근다. 기존 품종 변경은 직전 추천 근거를 복사하고 같은 날짜 줄만 갱신한다. 신규 품종은 판매 가능 판정 및 STEP 10-A 추천을 재사용하며 예측 누락은 503으로 롤백한다. 판매 중단 품종 재추가는 409이며 가격과 판매 중단을 함께 제출하면 400이다. 목록 형식, 미래 초안 current, 변경 응답 형식 및 재추가 정책은 팀 확인 사항이다.
- 신규 6개(4.656초), 기존 핵심 55개(23.915초), 팀원 업무 15개(8.585초)로 총 76개가 통과했다. 실패와 미실행은 각 0개다. 독립 MySQL 연결의 동일 날짜 변경과 기존 주문 단가·금액 보존을 확인했다. OpenAPI 경로는 28개다.
- main.py는 두 라우터 import와 등록만 추가했다. database.py는 작업 전후 SHA-256이 동일하다. 테스트에서 원본 엔진 연결을 차단했고 개발 DB에 쓰지 않았다. STEP 10-AB에서 검증한 API 10을 포함하면 Backend 1 26/31개, 단독 담당 16/20개다.


### 2026-12-02 · STEP 10-C-1 및 STEP 10-D 계약 관리 보완

- 12월 2일자 명세에 따라 API 20은 최신 유효 줄이 중단 상태면 추천 근거를 오늘 기준으로 다시 계산해 재개한다. 과거 이력과 주문 단가는 보존하며 당일 줄만 갱신한다. 기존 재개 409 단언은 최신 명세의 성공 검증으로 바꿨다. 미래 적용 줄만 존재하면 409다.
- API 18은 초안의 가격 변경·삭제·추가를 한 트랜잭션에서 처리한다. 추가는 계약 시작일부터 유효하며 오늘 추천가를 사용한다. 응답은 추가·가격 변경 후 남아 있는 줄의 배열이다. 상충하는 작업은 400, 같은 요청의 중복 품종은 DUPLICATE_ITEM이다.
- API 21은 활성 거래처의 현재 확정 계약에만 추가·재개하고 판매 중이면 건너뛴다. 설정 행 잠금 뒤 대상 계약을 잠그고, 한 계약이라도 실패하면 모두 롤백한다. API 43은 판매 중단과 미등록 후보를 구분하며 미래 적용 줄만 있는 품종과 초안의 기존 품종은 제외한다. 가격 이력 없는 후보는 제외하며 예측 행 누락은 기존 503 정책을 유지한다.
- 격리 MySQL 및 SQLite에서 계약 API 11개(기존 6개와 신규 5개, 10.733초), 기타 핵심 55개(34.605초), 팀원 업무 API 15개(12.545초)가 통과했다. 총 81개, 실패·미실행 0개다. 첫 계약 테스트에서 테스트 간 미래 줄 잔존으로 실패한 건은 격리 픽스처 정리로 해결했다.
- OpenAPI 경로 31개, 원본 DB 엔진 차단, 공용 파일 SHA-256 및 Git diff를 검증했다. main.py와 database.py 및 API 40은 그대로다. 완료 진행률은 Backend 1 29/31개, 단독 담당 19/20개다.


### 2026-12-02 · STEP 10-E 계약 확정

- 관리자 API 19 POST /api/admin/contracts/{contract_id}/confirm을 추가했다. 설정 행과 계약 헤더를 잠근 뒤 신규 확정 시 거래처 행도 잠근다. 확정 시 상태·관리자·실제 UTC 시각만 저장하고 API 17의 상세 응답을 재사용한다.
- 재확정은 기존 확정 정보를 보존하며 200을 반환한다. 빈 초안·비활성 거래처는 400 BAD_REQUEST, 없는 계약은 404, 같은 거래처의 다른 계약과 기간이 겹치면 409 CONTRACT_OVERLAP이다. 기간 중첩 검사는 초안도 포함하며 양쪽 끝을 포함한다. 겹치지 않는 미래 초안의 사전 확정은 허용한다.
- API 19 신규 테스트 5개와 기존 81개가 통과했다. 계약 테스트 16개 10.395초, 기타 핵심 55개 24.600초, 팀원 업무 15개 8.548초로 총 86개, 43.543초다. 실패와 미실행은 각 0개다. 동시 확정과 flush 후 실패 시 롤백, 기존 가격·추천 근거 보존을 확인했다.
- OpenAPI 32개 경로와 API 17·19의 동일 응답 스키마를 확인했다. 기존 미커밋 변경을 보존했고 공용 파일 해시가 일치했다. 테스트는 원본 DB 엔진을 차단한 격리 환경에서 수행했다.
- Backend 1 전체 30/31개, 단독 담당 20/20개 완료다. STEP 10-C-1, STEP 10-D, STEP 10-E는 통합 검토를 위해 로컬에 유지했다.


### 2026-12-03 · STEP 10-F 거래처 목록 명세 반영

- develop 6b13130의 명세 변경 cdd45c9에 맞춰 API 9 목록 응답에 manager, phone, address, order_count를 추가했다. API 10·11 응답은 유지했다.
- order_count는 거래처별 집계에서 기준일까지 접수·출고 주문만 세고, 취소 주문은 제외한다. 주문이 없는 경우 0을 반환한다. 기존 first_order_date와 record_days의 계산, 활성 필터, 정렬, 권한 및 오류 응답을 유지했다.
- API 12의 new_password, UTF-8 1~72바이트, bcrypt 해시, 세션 폐기 및 HTTP 204가 최신 명세와 일치해 구현을 유지했다.
- 기존 목록 테스트를 확장해 거래처별 주문 수(2·0·1), 취소·미래 주문 제외, 연락처 정보 수정 반영 및 API 11 응답 유지 등을 확인했다. 원본 엔진의 연결을 차단한 격리 환경에서 전체 86개가 통과했다(43.956초). 실패·미실행은 0개이며 OpenAPI 38개 경로와 신규 필드 타입·필수 여부를 확인했다.
- main.py와 database.py의 SHA-256은 작업 전후 동일하다. 기존 기록과 API 완료 집계(Backend 1 30/31개, 단독 담당 20/20개)를 보존했다.


### 2026-12-03 · STEP 11-B 기준 날짜 검증 및 재고 폐기

- 내부 stage_base_date_change가 설정 행을 잠근 뒤 날짜를 검증한다. 과거와 2026-12-10 초과는 400 BAD_DATE다. 여러 날 이동과 동일 날짜 요청을 허용한다. 아직 API 15 라우트는 등록하지 않았다.
- discard_expired_lots는 입고일이 새 기준일 이하이고 소비기한이 지난 잔량 보유 로트를 출고와 같은 정렬 순서로 잠근다. 새 기준일에 잔량 전량을 폐기하고 해당 품종의 일별 집계에만 신규 폐기량을 반영한다. 판매량·매출은 유지하고 유효 로트 잔량으로 마감 재고를 재계산한다.
- 로트에 다른 날짜의 기존 폐기 이력과 잔량이 함께 있으면 일자 하나만 저장할 수 있는 모델에서 기존 기록을 잃지 않도록 409 LOT_STATE로 중단한다. 해당 정책은 후속 확인 대상이다. 하위 서비스는 커밋·롤백을 직접 하지 않는다.
- 격리 환경에서 신규 7개(0.778초), 기존 86개(53.727초)로 총 93개 통과, 실패·미실행 0개다. 독립 MySQL 연결의 동일 날짜 요청에서 폐기 한 번과 flush 후 전체 롤백을 확인했다. OpenAPI에 기준 날짜 변경 라우트가 없는 것도 검증했다.
- 원본 DB 엔진 연결을 차단했다. 공용 파일, 팀원 코드, 모델, CSV에는 변경이 없다. 입고·소비기한 수정 경로와의 잠금 조율은 후속 확인 사항이다. STEP 11-C의 자동 초안 생성 및 STEP 11-D의 전체 연결은 진행하지 않았다.


### 2026-12-03 · STEP 11-C 다음 계약 초안 자동 생성

- stage_renewal_drafts는 호출자가 잠근 설정의 목표 기준일과 기존 14일 주기를 사용한다. 다음 시작까지 1~3일인 경우에만 해당 다음 주기의 초안을 만든다. 건너뛴 주기를 소급 생성하지 않으며 계약 종료일을 시연 종료일로 자르지 않는다. 현재 주기에서 12월 10일에는 다음 시작까지 4일이라 생성하지 않는다.
- 기존 계약 ID 및 중첩 검사를 재사용한다. 양 끝이 같은 초안·확정 계약은 보존하고, 기간이 다른 중첩 계약은 409 CONTRACT_OVERLAP이다. 설정을 잠근 호출자 아래 계약과 활성 거래처를 키 순서로 잠근다.
- add_draft_contract_lines를 재사용해 목표 기준일 재고·P7·정확한 날짜의 예측과 거래처 수익률을 반영한다. 줄은 다음 계약 시작일에 적용된다. 기존 빈 초안 및 예측 누락 정책을 유지한다. 하위 서비스는 독립 커밋·롤백을 하지 않는다.
- 지정 검증 항목 18개에 대응해 신규 테스트 메서드 9개(0.753초)와 기존 93개(43.400초)를 실행해 102개 모두 통과했다. 독립 MySQL 연결에서 중복이 없었고, 두 번째 거래처 예측 누락 시 앞서 flush한 초안·줄과 날짜가 롤백됐다.
- 원본 DB 엔진 연결을 차단했다. main.py·database.py 해시가 일치하고 11-B 및 LOT_STATE 방어를 보존했다. API 15는 아직 공개하지 않았다. 11-D에서 날짜 전환·폐기 뒤 같은 세션의 설정 객체로 초안 생성을 호출하고 기존 오류 응답 정책을 연결한다.


### 2026-12-03 · STEP 11-D API 15 기준 날짜 변경 통합

- 작업 시작 시 API 15 라우트는 등록되지 않았다. 기존 관리자 설정 라우터에 PUT /api/admin/settings/base-date를 추가했다. main.py 및 database.py의 작업 전후 SHA-256은 같다.
- 같은 세션과 트랜잭션에서 11-B의 날짜 검증·폐기·집계와 11-C의 갱신 초안 생성을 실행한다. 커밋 성공 뒤 base_date, drafts_created, lots_discarded, discarded_qty를 반환한다. 예측 누락은 기존 503 정책을 재사용하며 전체 롤백한다.
- 신규 HTTP 통합 테스트 3개와 기존 102개가 모두 통과했다. 총 105개, 45.952초, 실패·미실행 0개다. 정상 처리·동일 날짜 재요청, 권한·입력·중첩 오류, 두 번째 거래처 실패 후 날짜·재고·집계·계약 전체 롤백을 확인했다.
- 앱 OpenAPI 44개 경로 및 API 15의 요청·응답 스키마를 검증했다. 원본 DB 엔진 연결을 차단한 상태로 테스트했다. API 구현 기준 Backend 1 전체 31/31개, 단독 담당 20/20개다. 원본 DB와 Git 업로드 작업은 수행하지 않았다.


### 2026-12-03 · STEP 11-E-1 개발용 SQL 정리

- backend1_dev.sql은 선택된 개발 스키마에서만 실행된다. 기존 customer_order DDL을 보존하고 inventory_lot, daily_sales, price_forecast, sales_forecast, order_line의 CREATE TABLE IF NOT EXISTS를 FK 순서에 맞춰 추가했다.
- 현재 account 기반 전체·관리자·거래처·테스트 계정 및 테이블·기준일·예측 범위·계약·폐기 대상 조회를 정리했다. users 조회와 이전 ALTER·DROP INDEX·UPDATE·COMMIT, 개발 DB 선택 및 생성 예시는 주석 처리했다.
- 신규 격리 MySQL 두 스키마에서 공식 모델 생성 결과와 비교했다. 전체 실행 구문 18개를 두 번 성공적으로 실행했고, 여섯 테이블의 구조와 기존 테이블의 구조·행 수 보존을 확인했다. 데이터 시드는 넣지 않았으며 실제 produce_dev에 연결하지 않았다.
- SQL 및 진행 문서만 이번에 수정했다. 기존 API·테스트 코드 유지로 Python 회귀 테스트는 재실행하지 않았다. 앞선 회귀 결과는 105/105다.
