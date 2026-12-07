# ERD 테이블 정의서

정리일: 2026-12-05 (v2.8, 품종 추가 요청 `item_request`) · 기준: 요구사항 정의서 v3.0, `가상데이터_컬럼정의서.md` · DB: MySQL 8 (utf8mb4)

## 바뀐 점

### v2.8 (2026-12-05): 품종 추가 요청

- **새 테이블 `item_request` (17절):** 계약 품종을 거래처 최근 4주 주문 품종으로 줄이면서(`가격계약_근거.md` 결정 8), 거래처가 계약에 없는 품종을 요청하고 담당자가 반영·거절하는 기록이 필요해졌다. 테이블은 17개(업무 15 + 인증 2).
- 이미 있는 DB는 `backend/sql/step04_item_request.sql`을 한 번 실행한다.

### v2.7 (2026-12-01): RTR 확정, 인증 테이블 2개

- **근거:** 소수민(백엔드 1)의 RTR 명세 전달사항(2026-12-01, `RTR_설계안.md` 기준). RTR 도입과 시간(액세스 토큰 60분, 리프레시 토큰 최대 120분, 로그인 세션 최대 240분)은 확정이다. CHECK 제약·폐기 사유·보존 기간 같은 세부는 제안대로 적었고 팀 검토 뒤 확정한다.
- **15절 `refresh_token`(family_id 방식) → 15절 `auth_session` + 16절 `refresh_token`:** 로그인 한 번에 세션 1행, 토큰을 발급·회전할 때마다 토큰 1행. 예전 `family_id`는 `session_id`가 대신하고, 폐기는 세션 단위로 한다. 액세스 토큰(JWT)은 저장하지 않는다. `account`와 다른 테이블은 바뀌지 않는다. 테이블은 16개(업무 14 + 인증 2).
- **선택 기능이 아니게 됨:** "RTR을 안 넣으면 액세스 토큰 8시간★ 하나" 안은 없어졌다.
- **같이 맞춘 것:** 14절 확인 API 응답을 204로(API 명세 36번과 같게), 11절 `end_stock_qty`는 더하지 않고 다시 계산(API 명세 '정해야 할 것' 6과 같게), 11절 과거 주문 CSV는 이 표를 바꾸지 않음(API 34번과 같게).

### v2.6 (2026-11-30): 안전 재고 비율, in_date 삭제

- **`setting.safety_rate` 추가:** 발주량 추천의 안전 재고 비율(REQ-35). 기본값 0.05(5%, 2026-11-30 확정). 판매량 모델이 테스트 구간에서 2.1% 적게 예측해(Bias −2.1%) 그만큼 메우고 조금 여유를 둔다.
- **`inventory_lot.in_date` 삭제:** 경매 당일 입고라 항상 `auction_date`와 같다. 입고일이 필요한 곳은 `auction_date`를 쓴다. 소비기한 = `auction_date` + `shelf_days`.

### v2.5 (2026-11-30): 입고 소요일 없앰

- **`setting.lead_days` 삭제:** 실제로는 경매 당일 낙찰받아 당일 거래한다. 그래서 입고일 = 경매일이다. 입고일이 오늘 뒤인 입고 건(도착 예정)이 생기지 않아, 발주량 추천이 이미 산 물량을 또 추천하는 문제도 없어진다.
- **`lot.in_date`:** v2.5에서는 `in_date = auction_date`로 두었다가 v2.6에서 없앴다.

### v2.4 (2026-11-30): 선택 기능 RTR (v2.7에서 바뀜)

- **새 테이블 `refresh_token` (15절, 선택):** REQ-48(리프레시 토큰 순환)을 넣을 때만 만든다. 넣지 않으면 이 테이블 없이 액세스 토큰(8시간★) 하나만 쓴다. 다른 테이블은 바뀌지 않는다.

### v2.3 (2026-11-27): 시세 이탈 알림 확인 기록, 판매 가능 품종 7일

- **새 테이블 `price_alert_check` (14절):** REQ-31의 "같은 계약 줄은 admin이 확인할 때까지 한 번만 띄운다"를 지키려면 확인했다는 기록이 있어야 한다. 사용자 결정으로 규칙을 그대로 두고 테이블을 넣었다. 알림 자체는 여전히 저장하지 않고 계산하며, 이 테이블은 "확인함"만 남긴다.
- **판매 가능 품종 7일 확정:** 소비기한 안 재고도 없고 최근 7일 안에 경락가도 없는 품종은 계약 초안에 넣지 않는다. 그래서 주문 목록에도 나오지 않는다. 10-30 기준 33품종이 빠지고, 그중 26품종은 30일 넘게 가격이 없다.
- **개발 DB:** 각자 PC의 MySQL 8에 같은 스키마를 만든다 (공용 서버 없음).

### v2.2 (2026-11-27): 계정 테이블 하나로

- **합침 `admin_account` + `client`의 로그인 컬럼 → `account`:** admin과 user를 한 테이블에 두고 `role`로 나눈다. 로그인 화면이 하나이고, 아이디 중복을 DB의 UNIQUE 하나로 막는다.
- **화면 분리:** 로그인 뒤 `role`이 admin이면 admin 화면만, user면 user 화면만 보인다. user는 admin 메뉴·화면·API를 볼 수 없다 (REQ-44).
- **뺌 `client.login_id`, `client.password_hash`:** `account`로 옮겼다. `client`에는 거래처 정보만 남는다.
- **바꿈 `confirmed_by`, `changed_by`:** FK 대상이 `admin_account`에서 `account`로 바뀌었다. admin 계정인지는 백엔드에서 확인한다.

### v2.1 (2026-11-27): 팀장 검토 반영

근거는 `검토보고서_반영근거.md`에 있다.

- **계약가 추천식:** 위험 완충분을 2주차 예측에만 붙인다. 바뀐 식은 아래 5절에 있다.
- **추가 `price_contract_line.is_active`:** 확정 뒤 판매를 멈출 때 행을 지우지 않는다. `is_active = 0`인 새 행을 추가한다.
- **추가 `customer_order.contract_id`:** 어느 계약 단가로 받은 주문인지 남긴다. `created_at`과 출고 CHECK도 넣었다.
- **추가 `inventory_lot.discarded_date`:** v1.1에서는 넣지 않았다. 폐기를 처리하는 날이 소비기한과 다를 수 있어서 이번에 넣었다.
- **추가 `price_contract` CHECK:** 확정 상태면 확정 시각이 있어야 한다.
- **추가 `price_forecast.volatile`:** "변동 큼" 표시를 예측 결과에도 둔다.
- **바꿈 시세 이탈 알림:** 기준원가에서 ±15% 벗어날 때가 아니라, 수익률이 최소 수익률 아래로 떨어질 때 띄운다.
- **바꿈 마스터 파일 이름:** `마스터 (2).csv`에서 `마스터.csv`로 통일했다.

### v2.0 (2026-11-27): 2주 가격 계약

납품가를 날마다 계산하지 않는다. 2주마다 거래처별 가격 계약으로 정한다 (요구사항 v3.0, REQ-11~14). 결정한 근거는 `가격계약_근거.md`에 있다.

- **추가 `price_contract`, `price_contract_line`**: 거래처별 2주 계약과 품종별 계약가.
  - 기간 중 가격을 바꾸면 줄을 덮어쓰지 않는다. 적용 시작일(`valid_from`)이 다른 새 행을 만든다.
- **삭제 `client_margin_history`**: 확정 가격이 계약에 남으므로 수익률 이력이 필요 없다.
- **되돌림 `client.margin_adj`**: 지금 적용 중인 조정값 하나만 둔다. 다음 계약 추천가부터 반영한다.
  - v1.1의 "다음 날 적용" 문제도 없어진다.
- **추가 `setting` 컬럼**:
  - `min_margin`: 최소 수익률 10%★
  - `contract_start`: 계약 주기의 첫 시작일. 이 날부터 14일씩 이어진다
- **바꿈 `price_forecast`**:
  - 일별 `target_date`를 없앴다. 모델은 2주차(D+8~D+14) 평균 하나를 낸다.
  - 품종별 위험 완충분(`buffer_rate`)과 모델 사용 여부(`use_model`)를 같이 둔다.
- **`order_line.unit_price`**: 주문일에 유효한 확정 계약가를 그대로 넣는다. 더는 계산하지 않는다.

### v1.1 (2026-11-27): 제미나이 검토 반영

내용과 근거는 `ERD_v1.1_변경근거.md`에 있다. 그때 넣은 PK 순서, CHECK·UNIQUE, BIGINT, VARCHAR(255) 해시, 인덱스는 그대로 둔다. `client_margin_history` 관련 내용만 v2.0에서 바뀌었다.

## 컬럼 정의서와 다른 점

- **이름 중복 제거.** CSV에는 읽기 편하라고 `item_name`·`kind_name`·`category`를 여러 번 넣었다. DB에서는 `product` 테이블에만 둔다. 다른 테이블은 `item_code`와 `kind_code`로 연결한다.
- **새로 넣은 테이블**은 요구사항을 채우려고 만들었다.
  - `account`: admin·user 로그인과 역할 (REQ-01, 44)
  - `price_contract`, `price_contract_line`: 가격 계약 (REQ-11~14)
  - `auction_price`: 마스터 CSV를 넣는 곳 (REQ-11, 31, 33)
  - `sales_forecast`, `price_forecast`: 예측 결과 저장 (REQ-40)
  - `price_alert_check`: 시세 이탈 알림 확인 기록 (REQ-31)
  - `auth_session`, `refresh_token`: 로그인 세션과 리프레시 토큰 순환 (REQ-48)
- **새로 넣은 컬럼.** `setting`에 `base_date`(REQ-38), `min_margin`, `contract_start`(REQ-10)를 넣었다.
- **테이블로 두지 않은 것.** 아래 기능은 저장하지 않고 요청할 때 계산한다.
  - 알림: 소비기한 임박, 재고 부족, 시세 이탈 (REQ-29~31)
  - 발주량 추천 (REQ-35)
  - 주문서 PDF (REQ-06)
  - 계약 수익성 비교 (REQ-27)
  - 판매 가능 품종 (REQ-12): 계약 초안을 만들 때 계산한다

## ERD

```mermaid
erDiagram
    client ||--o{ price_contract : "2주 계약"
    client ||--o| account : "user 계정"
    account |o--o{ price_contract : "확정한 관리자"
    price_contract ||--|{ price_contract_line : "품종별 계약가"
    account |o--o{ price_contract_line : "바꾼 관리자"
    price_contract_line ||--o| price_alert_check : "시세 이탈 알림 확인"
    account |o--o{ price_alert_check : "확인한 관리자"
    account ||--o{ auth_session : "로그인 세션"
    client ||--o{ item_request : "품종 추가 요청"
    product ||--o{ item_request : ""
    account |o--o{ item_request : "처리한 관리자"
    auth_session ||--o{ refresh_token : "토큰 갱신 이력"
    product ||--o{ price_contract_line : ""
    client ||--o{ customer_order : "주문"
    price_contract ||--o{ customer_order : "주문 단가 근거"
    customer_order ||--|{ order_line : "주문 줄"
    product ||--o{ order_line : ""
    product ||--o{ auction_price : "경락가"
    product ||--o{ inventory_lot : "입고 건"
    product ||--o{ daily_sales : "하루 합계"
    product ||--o{ sales_forecast : ""
    client ||--o{ sales_forecast : "거래처별 예측"
    product ||--o{ price_forecast : ""

    account {
        varchar account_id PK
        varchar login_id UK
        enum role
        varchar client_id FK
    }
    setting {
        tinyint id PK
        date base_date
        date contract_start
    }
    client {
        varchar client_id PK
        decimal margin_adj
    }
    price_contract {
        varchar contract_id PK
        varchar client_id FK
        date start_date
        date end_date
        enum status
        varchar confirmed_by FK
    }
    price_contract_line {
        varchar contract_id PK,FK
        varchar item_code PK,FK
        varchar kind_code PK,FK
        date valid_from PK
        int unit_price
        varchar changed_by FK
    }
    product {
        varchar item_code PK
        varchar kind_code PK
    }
    auction_price {
        varchar item_code PK,FK
        varchar kind_code PK,FK
        date price_date PK
    }
    customer_order {
        varchar order_id PK
        varchar client_id FK
        varchar contract_id FK
    }
    order_line {
        varchar order_id PK,FK
        smallint line_no PK
        varchar item_code FK
        varchar kind_code FK
    }
    inventory_lot {
        varchar lot_id PK
        varchar item_code FK
        varchar kind_code FK
    }
    daily_sales {
        varchar item_code PK,FK
        varchar kind_code PK,FK
        date sales_date PK
    }
    sales_forecast {
        date base_date PK
        varchar item_code PK,FK
        varchar kind_code PK,FK
        varchar client_id PK,FK
        date target_date PK
    }
    price_forecast {
        date base_date PK
        varchar item_code PK,FK
        varchar kind_code PK,FK
    }
    price_alert_check {
        varchar contract_id PK,FK
        varchar item_code PK,FK
        varchar kind_code PK,FK
        date valid_from PK,FK
        varchar checked_by FK
    }
    auth_session {
        binary session_id PK
        varchar account_id FK
    }
    refresh_token {
        bigint token_id PK
        binary session_id FK
        int generation
        binary token_hash UK
    }
    item_request {
        int request_id PK
        varchar client_id FK
        varchar item_code FK
        varchar kind_code FK
        varchar handled_by FK
    }
```

`product`는 `item_code`와 `kind_code` 두 컬럼을 합친 키로 연결된다.

## 표 읽는 법

| 칸 | 뜻 |
| --- | --- |
| 키 | PK = 기본 키, FK = 외래 키, UK = 중복 불가. PK가 여러 컬럼이면 표에 적힌 순서가 PK 순서다 |
| NULL | N = 비울 수 없음, Y = 비울 수 있음 |

## 1. account — 로그인 계정, admin·user 공통 (REQ-01, 44, 46)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| account_id | VARCHAR(10) | PK | N | | 계정 번호. admin은 AD-001, user는 US-001 |
| login_id | VARCHAR(30) | UK | N | | 로그인 아이디. admin·user를 통틀어 중복 불가 |
| password_hash | VARCHAR(255) | | N | | bcrypt 해시 |
| role | ENUM('admin','user') | | N | | 역할. 로그인 뒤 보여 줄 화면과 부를 수 있는 API를 정한다 |
| name | VARCHAR(30) | | N | | 화면에 보일 이름. admin은 직원 이름, user는 거래처 담당자 이름 |
| client_id | VARCHAR(10) | FK → client, UK | Y | | user 계정의 거래처. admin은 비움 |
| created_at | DATETIME | | N | CURRENT_TIMESTAMP | 만든 시각 |

- `CHECK ((role = 'admin' AND client_id IS NULL) OR (role = 'user' AND client_id IS NOT NULL))`
- 거래처 하나에 user 계정 하나다 (`client_id` UK). MySQL의 UNIQUE는 NULL을 여러 개 허용하므로 admin은 여러 명 둘 수 있다.
- `client_id` FK에는 ON DELETE 동작을 걸지 않는다. MySQL 8은 참조 동작이 있는 FK 컬럼에 CHECK를 걸 수 없다. 거래처는 지우지 않고 `active = 0`으로 멈춘다.
- 사용 중지는 `client.active` 하나로 한다. user가 로그인하거나 API를 부를 때 그 거래처의 `active`를 확인한다. admin 계정을 끄는 기능은 요구사항에 없다.

## 2. setting — 유통업체 설정, 1행만 (REQ-10, 38)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| id | TINYINT | PK | N | 1 | 항상 1. `CHECK (id = 1)` |
| base_margin | DECIMAL(5,4) | | N | 0.2500 | 기본 수익률 ★ |
| min_margin | DECIMAL(5,4) | | N | 0.1000 | 최소 수익률 ★. 계약가 추천의 하한 (REQ-11) |
| safety_rate | DECIMAL(5,4) | | N | 0.0500 | 안전 재고 비율 5% (2026-11-30 확정). 발주량 추천에서 예측 판매량에 곱해 더한다 (REQ-35) |
| contract_start | DATE | | N | | 계약 주기의 첫 시작일. 계약 기간은 이 날부터 14일씩 이어진다 |
| base_date | DATE | | N | | 기준 날짜('오늘'). 시연 기본값은 2026-10-30(금). 데이터 마지막 날(11-21)의 3주 전인 10-31이 토요일이라 하루 당겼다 (2026-11-27 결정) |

지금 계약 기간의 시작일 = `contract_start + 14 × FLOOR((base_date − contract_start) / 14)`.

## 3. client — 거래처 (REQ-08, 09). 로그인 정보는 `account`에 있다

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| client_id | VARCHAR(10) | PK | N | | 거래처 번호 (CL-001) |
| name | VARCHAR(50) | | N | | 상호 |
| manager | VARCHAR(30) | | N | | 담당자 |
| phone | VARCHAR(20) | | N | | 연락처 |
| address | VARCHAR(200) | | N | | 납품 주소 |
| margin_adj | DECIMAL(5,4) | | N | 0.0000 | 수익률 조정값(+a). 음수도 됨. 다음에 만드는 계약의 추천가부터 반영 (REQ-09) |
| active | TINYINT(1) | | N | 1 | 1 = 거래 중, 0 = 사용 중지 |
| created_date | DATE | | N | | 등록일 |

## 4. price_contract — 거래처별 2주 가격 계약 (REQ-12, 14)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| contract_id | VARCHAR(20) | PK | N | | 계약 번호 (CT-20261030-CL001, 17자) |
| client_id | VARCHAR(10) | FK → client | N | | 거래처 |
| start_date | DATE | | N | | 계약 시작일. 보통 주기 시작일이고, 새 거래처는 등록일 (REQ-08) |
| end_date | DATE | | N | | 계약 종료일 (그날 포함). 주기 시작일 + 13 |
| status | ENUM('초안','확정') | | N | '초안' | 초안 = 시스템이 만든 것(REQ-14), 확정 = admin이 확정한 것(REQ-12) |
| confirmed_by | VARCHAR(10) | FK → account (ON DELETE SET NULL) | Y | | 확정한 관리자 (role = admin) |
| confirmed_at | DATETIME | | Y | | 확정한 시각 |

- `UNIQUE (client_id, start_date)`: 한 거래처에 같은 기간 계약은 하나다.
- `CHECK (end_date >= start_date)`
- `CHECK (status = '초안' OR confirmed_at IS NOT NULL)`: 확정 상태면 확정 시각이 있어야 한다.
- 주문할 수 있는 계약 = `status = '확정' AND start_date <= 주문일 <= end_date`. 없으면 그 거래처는 주문할 수 없다 (REQ-14).
- 계약을 찾을 때는 언제나 `start_date <= :d AND end_date >= :d`로 찾는다. 새 거래처의 첫 계약은 주기 시작일이 아니라 등록일에 시작하기 때문이다 (REQ-08).
- **사용 중지 거래처:** `client.active = 0`인 거래처는 계약 기간이 남아도 로그인과 주문을 막는다. 갱신 초안(REQ-14)도 `active = 1`인 거래처만 만든다.
- **계약 마지막 날에 접수한 주문:** 다음 날 출고해도 된다. 단가는 접수할 때 정해졌기 때문이다 (REQ-16).

## 5. price_contract_line — 품종별 계약가 (REQ-11~13)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| contract_id | VARCHAR(20) | PK, FK → price_contract | N | | 계약 |
| item_code | VARCHAR(6) | PK, FK → product | N | | |
| kind_code | VARCHAR(2) | PK, FK → product | N | | |
| valid_from | DATE | PK | N | | 이 가격이 적용되는 첫날. 처음 줄은 계약 시작일, 기간 중 수정·추가는 그날 |
| recent_price | INT | | N | | P7 = 최근 7일 평균 경락가 (원/kg). 7일 안에 가격이 없으면 가장 최근 경락가 (재고만 있어 판매 가능한 품종일 때만 생김) |
| pred_price | INT | | Y | | P̂2 = 2주차 예측. 모델을 쓰지 않는 품종은 비움 |
| buffer_rate | DECIMAL(5,4) | | N | 0.0000 | 위험 완충분 (0~0.30★) |
| base_cost | INT | | N | | 기준원가 C = (P7 + P̂2) ÷ 2. P̂2가 없으면 P7. 완충분을 붙이기 전 값으로, 화면에 근거로 보여 준다 |
| suggested_price | INT | | N | | 추천가 (REQ-11). 10원 단위 |
| unit_price | INT | | N | | 확정 계약가 = 이 기간 납품가 (원/kg). admin이 고칠 수 있음 |
| volatile | TINYINT(1) | | N | 0 | 1 = 완충분이 상한(30%★)에 걸린 "변동 큼" 품종 |
| reason | VARCHAR(200) | | Y | | 기간 중 수정·추가 사유 (REQ-13) |
| changed_by | VARCHAR(10) | FK → account (ON DELETE SET NULL) | Y | | 수정한 관리자 (role = admin). 시스템이 만든 줄은 비움 |
| is_active | TINYINT(1) | | N | 1 | 1 = 판매, 0 = 이 날부터 판매 중단. 중단할 때는 `is_active = 0`인 새 행을 추가한다 |
| changed_at | DATETIME | | N | CURRENT_TIMESTAMP | 만든·바꾼 시각 |

- 계약가 추천식 (REQ-11, m = base_margin + client.margin_adj):
  `suggested_price = ROUND(MAX((P7 + P̂2 × (1 + b)) ÷ 2 × (1 + m), MAX(P7, P̂2) × (1 + min_margin)), -1)`
  - 완충분 b는 2주차 예측 오차에서 나온 값이라 2주차 예측에만 붙인다. 1주차 P7은 이미 아는 시세다.
- 어느 날의 계약가 = 그 계약에서 `valid_from <= 그날`인 행 중 `valid_from`이 가장 늦은 행.
- 같은 날 두 번 바꾸면 그날 행을 덮어쓴다. `valid_from`이 같기 때문이다. 이미 접수된 주문은 `order_line.unit_price`에 값이 남아 있어서 바뀌지 않는다.
- 줄을 빼는 것(REQ-12)은 확정하기 전 초안에서만 한다.
- 확정 뒤에 팔지 않으려면 `valid_from = 오늘`, `is_active = 0`인 행을 추가한다. 행을 지우면 수정 이력이 깨진다. 계약 수익성 비교(REQ-27)는 출고 금액 ÷ 출고량으로 계산하므로 계약 줄을 쓰지 않는다.
- 그날 `is_active = 0`인 품종은 주문할 수 없다.
- 중단 행의 가격 열(`recent_price`~`unit_price`)은 직전 행 값을 그대로 복사한다. NOT NULL과 CHECK(`unit_price > 0`) 때문이다.
- `CHECK (unit_price > 0 AND suggested_price > 0 AND buffer_rate BETWEEN 0 AND 1)`

## 6. product — 품종 (REQ-02, 19)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| item_code | VARCHAR(6) | PK | N | | 품목 코드 (마스터, 최대 5자, `J` 코드 포함) |
| kind_code | VARCHAR(2) | PK | N | | 품종 코드 (마스터, 글자) |
| item_name | VARCHAR(20) | | N | | 품목명 |
| kind_name | VARCHAR(30) | | N | | 품종명 |
| category | VARCHAR(10) | | N | | 채소, 나물, 과일, 버섯, 서류 |
| unit | VARCHAR(5) | | N | 'kg' | 단위 |
| shelf_days | TINYINT | | N | | 소비기한 기준 일수 (4~21) |
| market | VARCHAR(10) | | N | | 경락가를 가져오는 시장 (가락도매 또는 가락정산). 품종마다 하나로 고정 |
| rank_code | VARCHAR(2) | | N | | 마스터 등급 코드 |

135행이다. 마스터에서 품종마다 시장과 등급이 하나씩이라 이 테이블에 둔다 (2026-11-27 135품종 모두 확인).

## 7. auction_price — 경락가, `마스터.csv`를 넣는 곳 (REQ-11, 12, 31, 33)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| item_code | VARCHAR(6) | PK, FK → product | N | | |
| kind_code | VARCHAR(2) | PK, FK → product | N | | |
| price_date | DATE | PK | N | | 마스터 `date` |
| price | INT | | N | | 경락가 (원/kg). 마스터 `price` |

- 인덱스: (price_date). 그날 전체 품종 가격을 볼 때 쓴다.
- 마스터 150,861행을 그대로 넣는다. (날짜, 품목, 품종)이 겹치는 행은 없다.
- 쓰는 곳:
  - 최근 7일 평균(P7)
  - 판매 가능 품종 판정 (최근 7일 안에 가격 있음, v2.3에서 확정)
  - 시세 이탈 알림 (최근 3일 평균)
  - 도매가 예측 학습
- **매일 넣기 (REQ-47, 2026-11-27 정함):** `data/수집/가격_갱신.py`를 하루 한 번 예약 실행한다.
  - 가진 마지막 날의 7일 전부터 오늘까지 다시 받아 `INSERT ... ON DUPLICATE KEY UPDATE`로 덮어쓴다. 늦게 올라온 값과 실패한 날이 다음 실행에서 채워진다.
  - 경매가 없는 날(일요일·공휴일)은 행을 만들지 않는다. 0으로 채우면 P7 같은 평균이 틀린다.
  - API 응답 원본은 파일로 보관하고, 실행 결과는 로그 파일에 남긴다. 그래서 테이블을 더 만들지 않는다. 마지막 갱신일은 `MAX(price_date)`.
  - 기준 날짜 뒤의 행은 읽지 않으므로, 매일 들어와도 시연(10-30)에는 영향이 없다.

## 8. customer_order — 주문(주문서) (REQ-04~07, 15~17)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| order_id | VARCHAR(20) | PK | N | | 주문 번호 (ORD-20261030-0001) |
| client_id | VARCHAR(10) | FK → client | N | | 주문한 거래처 |
| contract_id | VARCHAR(20) | FK → price_contract | N | | 주문일에 유효한 확정 계약. 주문 단가의 근거 (REQ-04, 27) |
| order_date | DATE | | N | | 주문일 |
| status | ENUM('접수','출고','취소') | | N | '접수' | 상태 |
| shipped_date | DATE | | Y | | 출고일. 출고일 때만 채움 |
| created_at | DATETIME | | N | CURRENT_TIMESTAMP | 접수한 시각 |

- 인덱스: (client_id, order_date), (status, order_date).
- `CHECK ((status = '출고' AND shipped_date IS NOT NULL AND shipped_date >= order_date) OR (status <> '출고' AND shipped_date IS NULL))`
- `contract_id`의 계약은 같은 거래처의 확정 계약이어야 한다. 이 검사는 백엔드에서 한다.
- 취소는 `접수` 상태에서만 된다. 출고한 주문은 취소·수정하지 않는다.
- `order`는 SQL 예약어라서 테이블 이름을 `customer_order`로 했다.

## 9. order_line — 주문 줄 (REQ-04, 06)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| order_id | VARCHAR(20) | PK, FK → customer_order | N | | 주문 번호 |
| line_no | SMALLINT | PK | N | | 줄 번호 |
| item_code | VARCHAR(6) | FK → product | N | | |
| kind_code | VARCHAR(2) | FK → product | N | | |
| qty | INT | | N | | 수량 (kg) |
| unit_price | INT | | N | | 주문일에 유효한 확정 계약가 (원/kg). `price_contract_line.unit_price`를 복사 |
| amount | BIGINT | | N | | qty × unit_price |

- `UNIQUE (order_id, item_code, kind_code)`: 한 주문에 같은 품종은 한 줄만 둔다.
- 계약가를 주문할 때 복사해 둔다. 그래서 나중에 계약가가 바뀌어도 지난 주문 금액과 주문서 PDF는 그대로다.
- 계약에 없는 품종과, 그날 유효한 행이 `is_active = 0`인 품종은 넣을 수 없다. 이 검사는 백엔드에서 한다 (REQ-04).

## 10. inventory_lot — 입고 건 = 경매 낙찰 내역 (REQ-18~24)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| lot_id | VARCHAR(20) | PK | N | | 입고 건 번호 (LOT-20261030-000001, 19자) |
| item_code | VARCHAR(6) | FK → product | N | | |
| kind_code | VARCHAR(2) | FK → product | N | | |
| auction_date | DATE | | N | | 경매에서 산 날 = 입고일 (경매 당일 입고) |
| expire_date | DATE | | N | | 소비기한 = auction_date + shelf_days |
| in_qty | INT | | N | | 입고량 (kg) |
| in_price | INT | | N | | 낙찰가 (원/kg). 계약 수익성 비교(REQ-27)의 실제 원가 |
| total_amount | BIGINT | | N | | in_qty × in_price |
| current_qty | INT | | N | | 남은 양 |
| discarded_qty | INT | | N | 0 | 폐기량 |
| discarded_date | DATE | | Y | | 폐기를 처리한 날. 폐기 손실 금액(REQ-26)을 기간으로 묶을 때 쓴다 |

- 인덱스: (item_code, kind_code, expire_date). 선입선출 출고(REQ-23), 임박 알림(REQ-29), 판매 가능 품종 판정(REQ-12)에 쓴다.
- `CHECK (in_qty > 0 AND current_qty >= 0 AND discarded_qty >= 0 AND current_qty + discarded_qty <= in_qty)`

## 11. daily_sales — 품종별 하루 합계 (REQ-25, 28, 32, 37)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| item_code | VARCHAR(6) | PK, FK → product | N | | |
| kind_code | VARCHAR(2) | PK, FK → product | N | | |
| sales_date | DATE | PK | N | | 날짜 |
| sold_qty | INT | | N | 0 | 판매량 = 그날 출고된 order_line.qty 합계 |
| sales_amount | BIGINT | | N | 0 | 매출 = 그날 출고된 order_line.amount 합계 |
| discarded_qty | INT | | N | 0 | 폐기량 |
| end_stock_qty | INT | | N | | 마감 재고 |

- 인덱스: (sales_date). 그날 전체 품종 합계(대시보드)에 쓴다.
- 이 표는 주문에서 계산할 수 있지만, 집계·대시보드·예측 학습에 빠르게 쓰려고 저장한다.
- 입고·출고·폐기를 처리할 때 같은 트랜잭션에서 이 표도 고친다. 없으면 넣는다. `sold_qty`·`sales_amount`·`discarded_qty`는 더하고, `end_stock_qty`는 더하거나 빼지 않고 그날 남은 양 합계로 다시 계산한다 (API 명세 '정해야 할 것' 6).
- 과거 주문 기록 CSV(REQ-28, API 34번)는 주문 테이블에만 넣고 이 표는 바꾸지 않는다. 가상 데이터 기간의 이 표는 `일별_판매폐기.csv`로 따로 적재한다 (2026-12-01 정함). 그래서 34번으로만 올린 과거 기간은 이 표를 읽는 집계·대시보드에 나오지 않는다.

## 12. sales_forecast — 판매량 예측 결과 (REQ-32, 34, 40)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| base_date | DATE | PK | N | | 예측한 기준 날짜 |
| item_code | VARCHAR(6) | PK, FK → product | N | | |
| kind_code | VARCHAR(2) | PK, FK → product | N | | |
| client_id | VARCHAR(10) | PK, FK → client | N | | 거래처 |
| target_date | DATE | PK | N | | 예측 대상 날짜 (base_date + 1~7일 ★) |
| pred_qty | DECIMAL(10,2) | | N | | 예측 주문량 (kg) |

- 기록이 28일 ★보다 적은 거래처는 행을 만들지 않는다. 화면에서는 "예측 불가"로 보여 준다 (REQ-34).
- 품종별 판매량 예측은 거래처 행을 합해서 구한다. PK가 (기준 날짜, 품종) 순서라 이 합계에 PK를 쓴다.

## 13. price_forecast — 도매가 예측 결과 (REQ-11, 33, 40, 42)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| base_date | DATE | PK | N | | 예측한 기준 날짜 |
| item_code | VARCHAR(6) | PK, FK → product | N | | |
| kind_code | VARCHAR(2) | PK, FK → product | N | | |
| pred_price | INT | | N | | 2주차(base_date + 8~14일) 평균 경락가 예측 (원/kg) |
| buffer_rate | DECIMAL(5,4) | | N | | 위험 완충분. 검증 기간에 실제가 예측보다 높았던 비율의 80%★ 분위수, 0~0.30★ |
| use_model | TINYINT(1) | | N | | 1 = 계약가 추천에 모델을 씀, 0 = 검증 기간에 기준선보다 못해 P7을 씀 (REQ-42) |
| volatile | TINYINT(1) | | N | 0 | 1 = 완충분이 상한에 걸렸거나 검증 기록이 없는 "변동 큼" 품종 |
| model_version | VARCHAR(30) | | N | | 모델 파일 이름 (예: produce_price_w2_lgbm) |

- `buffer_rate`와 `use_model`은 품종마다 모델을 학습할 때 한 번 정한다. 화면과 계약 초안이 한 행만 읽으면 되도록, 기준 날짜마다 같은 값을 넣어 둔다.
- 기준선은 P7(최근 7일 평균)이다. `use_model = 0`인 품종은 P7 기준선의 오차로 `buffer_rate`를 계산한다.
- 2025년 검증 기록이 없는 품종은 `use_model = 0`, `buffer_rate = 0.30`, `volatile = 1`로 둔다. admin이 직접 가격을 정한다.
- **재학습 (2026-11-27 정함):** 도매가 예측 모델은 6개월마다 다시 학습한다. 그때 `buffer_rate`·`use_model`·`volatile`도 다시 계산하고 `model_version`을 바꾼다. 그 사이에는 학습 없이 매일 예측만 넣는다.

## 14. price_alert_check — 시세 이탈 알림 확인 기록 (REQ-31, v2.3)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| contract_id | VARCHAR(20) | PK, FK → price_contract_line | N | | |
| item_code | VARCHAR(6) | PK, FK → price_contract_line | N | | |
| kind_code | VARCHAR(2) | PK, FK → price_contract_line | N | | |
| valid_from | DATE | PK, FK → price_contract_line | N | | 확인한 계약 줄의 `valid_from` |
| checked_by | VARCHAR(10) | FK → account (ON DELETE SET NULL) | Y | | 확인한 관리자 (role = admin) |
| checked_at | DATETIME | | N | CURRENT_TIMESTAMP | 확인한 시각 |

- FK `(contract_id, item_code, kind_code, valid_from)` → `price_contract_line`, ON DELETE CASCADE. 계약 줄 PK와 같은 4개 컬럼이다.
- 알림은 저장하지 않는다. 시세 이탈 조건이 맞는 계약 줄 중 이 테이블에 행이 없는 줄만 알림으로 보여 준다.
- admin이 계약가를 바꾸면 `valid_from`이 새 날짜인 줄이 생긴다. 새 줄에는 확인 기록이 없으므로, 새 가격도 위험하면 알림이 다시 뜬다.
- 같은 날 다시 바꾸면 그날 줄을 덮어쓰므로(5절) 확인 기록이 그대로 남는다. 확인한 뒤 같은 날 가격을 고친 경우라 다시 띄우지 않아도 된다.
- 확인 API(36번)는 같은 줄을 두 번 확인해도 204를 돌려주고 바꾸지 않는다 (`INSERT IGNORE`).
- 처음에는 비어 있다. 가상 데이터 CSV는 없다.

## 15. auth_session — 로그인 세션 (REQ-48, v2.7)

로그인(API 1번) 한 번에 1행을 만든다. 같은 계정이 여러 곳에서 로그인하면 세션도 여러 개다. 폐기는 세션 단위로 한다 (예전 `family_id` 역할).

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| session_id | BINARY(16) | PK | N | | 서버가 만드는 UUID. 액세스 토큰의 `sid`에는 UUID 글자로 넣는다 |
| account_id | VARCHAR(10) | FK → account | N | | 로그인한 계정 |
| created_at | DATETIME(6) | | N | | 처음 로그인한 UTC 시각 |
| absolute_expires_at | DATETIME(6) | | N | | 처음 로그인 + 240분. 갱신해도 늘지 않는다 |
| last_refreshed_at | DATETIME(6) | | Y | | 마지막으로 갱신에 성공한 시각 |
| revoked_at | DATETIME(6) | | Y | | 세션을 폐기한 시각 (처음 한 번만 적는다) |
| revocation_reason | VARCHAR(24) | | Y | | 폐기 사유 (아래 표) |

- FK `account_id` → `account.account_id`, ON DELETE RESTRICT. 문자 집합·정렬 규칙은 `account.account_id`와 같게 한다.
- 인덱스: (account_id, revoked_at) 계정의 세션을 한꺼번에 폐기할 때, (absolute_expires_at) 정리 작업에 쓴다.
- UNIQUE는 두지 않는다. 한 계정이 여러 곳에서 로그인할 수 있다.
- CHECK (설계안 후보, 팀 검토 뒤 확정):

```sql
CHECK (absolute_expires_at > created_at)
CHECK (last_refreshed_at IS NULL OR
       (last_refreshed_at >= created_at AND last_refreshed_at < absolute_expires_at))
CHECK (revoked_at IS NULL OR revoked_at >= created_at)
CHECK ((revoked_at IS NULL AND revocation_reason IS NULL) OR
       (revoked_at IS NOT NULL AND revocation_reason IS NOT NULL))
CHECK (revocation_reason IS NULL OR revocation_reason IN
       ('logout', 'token_reuse', 'client_disabled', 'password_reset'))
```

| 폐기 사유 | 언제 | 폐기 범위 |
| --- | --- | --- |
| `logout` | 로그아웃 (API 45번) | 지금 세션만. 다른 곳의 로그인은 그대로 |
| `token_reuse` | 이미 쓴 리프레시 토큰이 다시 옴 | 그 세션 |
| `client_disabled` | 거래처 사용 중지 (API 11번) | 그 계정의 모든 세션 |
| `password_reset` | admin이 비밀번호를 바꿈 (API 12번) | 그 계정의 모든 세션 |

- 사용 중지·비밀번호 변경과 세션 폐기는 같은 트랜잭션에서 한다. 거래처를 다시 사용으로 바꿔도 폐기한 세션은 되살리지 않는다. SQL로 직접 상태를 바꾸는 운영 경로의 폐기 방법은 따로 정한다.
- 세션이 끝난 시각 = `absolute_expires_at`과 `revoked_at` 중 이른 것.
- **시각은 `setting.base_date`가 아니라 서버 실제 UTC 시각이다.** 기준 날짜는 시연용 '오늘'이고, 토큰·세션 만료는 실제 시간으로 센다. `DATETIME(6)` 값은 애플리케이션이 직접 넣는다.
- 처음에는 비어 있다. 가상 데이터 CSV는 없다.

## 16. refresh_token — 리프레시 토큰 갱신 이력 (REQ-48, v2.7)

로그인할 때 첫 토큰(generation 1)을, 갱신(API 44번)할 때마다 다음 세대 토큰을 1행씩 넣는다.

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| token_id | BIGINT UNSIGNED | PK | N | AUTO_INCREMENT | |
| session_id | BINARY(16) | FK → auth_session, UK(session_id, generation) | N | | 속한 로그인 세션 |
| generation | INT UNSIGNED | UK(session_id, generation) | N | | 처음 1, 갱신할 때마다 +1 |
| token_hash | BINARY(32) | UK | N | | 토큰 원문의 SHA-256 다이제스트. 원문은 저장하지 않는다 |
| issued_at | DATETIME(6) | | N | | 발급한 UTC 시각 |
| expires_at | DATETIME(6) | | N | | MIN(발급 + 120분, 세션의 `absolute_expires_at`) |
| used_at | DATETIME(6) | | Y | | 갱신에 써서 소모된 시각. 값이 있는 토큰이 다시 오면 재사용(탈취)으로 본다 |

- FK `session_id` → `auth_session.session_id`, ON DELETE RESTRICT.
- UNIQUE: (token_hash), (session_id, generation). 세션으로 찾을 때는 복합 UNIQUE의 앞 컬럼을 쓰므로 `session_id` 단독 인덱스는 두지 않는다.
- `account_id`, `family_id`, `revoked_at`은 두지 않는다. 계정과 폐기 상태는 세션에서 찾는다.
- CHECK (설계안 후보, 팀 검토 뒤 확정):

```sql
CHECK (generation >= 1)
CHECK (expires_at > issued_at)
CHECK (used_at IS NULL OR (used_at >= issued_at AND used_at < expires_at))
```

- 토큰 원문은 안전한 32바이트 난수로 만든 불투명 문자열이다. 원문·쿠키·Authorization 헤더는 로그에 남기지 않는다. 계정 비밀번호는 그대로 bcrypt다.
- 쓸 수 있는 토큰 = `used_at IS NULL`이고 `expires_at`이 지나지 않았고, 세션이 폐기·만료되지 않은 것.
- 갱신(44번): 해시로 토큰을 찾은 뒤 쓰기 트랜잭션에서 `client`(거래처면) → `account` → `auth_session` → `refresh_token` 순서로 `SELECT ... FOR UPDATE`로 잠그고 다시 확인한다. 세션 여러 개를 잠글 때는 PK 순서다. 지금 토큰에 `used_at`을 적고, generation + 1 새 행을 넣고, 세션의 `last_refreshed_at`을 고친다. 한 트랜잭션이다.
- 재사용 감지: 살아 있는 세션에 `used_at`이 있는 토큰이 오면, 그 토큰의 만료와 관계없이 세션을 폐기(`token_reuse`)한다. 폐기를 먼저 커밋한 뒤 401을 돌려준다 (예외로 롤백돼 폐기 기록이 사라지지 않게). 같은 토큰으로 동시에 갱신하면 하나만 성공하고 나머지는 재사용으로 처리된다.
- 두 테이블 모두 InnoDB. 다른 테이블을 봐야 하는 조건(토큰 만료가 세션 절대 만료를 넘지 않음 등)은 서비스 코드에서 확인한다.
- 보존 (제안): 세션이 살아 있는 동안은 소모·만료된 토큰도 지우지 않는다 (재사용 감지에 필요). 세션이 끝나고 7일 지나면 `refresh_token` → `auth_session` 순서로 지운다. 정리는 하루 한 번이고 선택이다. 시연 기간에는 하지 않아도 된다.
- 처음에는 비어 있다. 가상 데이터 CSV는 없다.

## 17. item_request — 품종 추가 요청 (REQ-12, 13, v2.8)

| 컬럼 | 타입 | 키 | NULL | 기본값 | 설명 |
| --- | --- | --- | --- | --- | --- |
| request_id | INT AUTO_INCREMENT | PK | N | | |
| client_id | VARCHAR(10) | FK → client | N | | 요청한 거래처 |
| item_code | VARCHAR(6) | FK → product | N | | |
| kind_code | VARCHAR(2) | FK → product | N | | |
| memo | VARCHAR(200) | | Y | | 거래처가 남긴 말 (필요한 양·시기) |
| status | ENUM('요청','반영','거절') | | N | '요청' | |
| requested_at | DATETIME | | N | | 요청 시각 |
| handled_by | VARCHAR(10) | FK → account (ON DELETE SET NULL) | Y | | 처리한 관리자 |
| handled_at | DATETIME | | Y | | 처리 시각 |
| reply | VARCHAR(200) | | Y | | 담당자 답 (거절 사유 등) |

- 인덱스: `(client_id, status)` 내 요청·중복 확인, `(status, requested_at)` admin 처리 대기 목록.
- 요청할 수 있는 품종: 판매 가능 품종 중 그 거래처의 진행 중 계약에서 판매 중이 아닌 품종. 같은 품종의 `요청` 상태 행이 있으면 또 요청할 수 없다 (서비스에서 확인, 409).
- 반영: 같은 트랜잭션에서 그 거래처의 진행 중 계약에 API 20 추가·재개와 같은 계산으로 줄을 넣는다 (`reason` = `거래처 요청 #번호`). 이미 판매 중이면 줄은 그대로 두고 상태만 바꾼다. 다음 계약 초안에는 넣지 않는다.
- 처음에는 비어 있다. 가상 데이터 CSV는 없다.

## CSV → 테이블

| CSV | 테이블 | 적재 규칙 |
| --- | --- | --- |
| `마스터.csv` | auction_price, product의 이름·시장·등급 | `freq` 열(모두 `day`)은 넣지 않는다. 코드 열(`item_code`, `kind_code`, `rank_code`)은 글자로 읽는다 |
| 품종_소비기한.csv | product의 category·shelf_days | |
| 거래처.csv | client | `margin_adj`는 `client.margin_adj`로 넣는다 |
| 계정.csv | account | admin 1줄 + 거래처마다 user 1줄. 비밀번호는 bcrypt 해시로 넣는다 |
| 설정.csv | setting | CSV에 `base_date`·`min_margin`·`contract_start`가 없으면 적재할 때 넣는다 |
| 계약.csv, 계약_상세.csv | price_contract, price_contract_line | `contract_start`부터 14일 간격으로 만든다. CSV의 이름 열(`item_name`·`kind_name`)은 넣지 않는다 |
| 주문.csv, 주문_상세.csv | customer_order, order_line | `unit_price`는 그 주문일에 유효한 계약가와 같아야 한다 |
| 입고_로트.csv | inventory_lot | |
| 일별_판매폐기.csv | daily_sales | CSV `date` → `sales_date` (`date`는 예약어와 겹쳐서 피함) |
| 가격예측.csv | price_forecast | 머신러닝 담당이 노트북(`vegemachine.ipynb`) 모델로 만든다. 예측·완충분·모델 사용 여부가 함께 들어 있다 |

## 팀 확인

- **기준 날짜 (2026-11-27에 정함).** 10-30(금)으로 한다. 3주 전인 10-31(토)은 가락정산 42품종만 가격이 있고, 10-30에는 97품종이 있다. `contract_start` 2023-11-06(월)이면 10-30은 10-19~11-01 계약 안이고, 다음 계약(11-02~11-15) 초안을 만드는 날이다. 그래서 시연 첫 화면에서 초안 → 확정 흐름을 바로 보여 줄 수 있다.
- **운영 DB에 넣을 데이터 범위.** 11-21까지 차감한 재고를 넣으면 기준 날짜에 보여 줄 임박·폐기 로트가 이미 0이다. 운영 DB에는 기준 날짜까지만 넣고, 뒤 3주는 예측 평가용으로 따로 두는 안이 있다.
- **위험 완충분 자료.** 성능 리포트에는 품종별 "실제가 예측보다 높았던 비율"과 품종별 기준선 비교가 없다. 머신러닝 담당이 만들어야 `buffer_rate`, `use_model`을 채울 수 있다.
- **`daily_sales`에 거래가 없는 날도 행을 만들지.** 재고만 있고 출고·폐기가 없는 날이다.
- **계정 테이블 (v2.2에서 정함).** 하나로 합치고 `role`로 나눈다.
- **RTR 세부 (v2.7, 팀 검토).** 15·16절의 CHECK 제약, 폐기 사유 4개, 보존 7일·하루 한 번 정리는 소수민 제안대로 적었다. 쿠키·CSRF 값은 API 명세 공통 규칙에 있다. 팀 검토 뒤 확정한다.
- **과거 주문 CSV와 `daily_sales` (12-01 정함).** 과거 주문 CSV(API 34번)는 주문 테이블에만 넣는다. 가상 데이터 기간의 `daily_sales`는 `일별_판매폐기.csv`로 적재한다 (11절).
- **시세 이탈 알림 확인 기록 (v2.3에서 정함).** "한 번만" 규칙을 두고 `price_alert_check`를 넣는다.
- **가격이 7일 넘게 없는 품종 (v2.3에서 정함).** 재고도 없으면 판매 가능 품종이 아니어서 계약·주문 목록에서 빠진다.
- 아이디 자리수 등 VARCHAR 길이는 제안 값이다. 화면 설계와 맞춰 정한다.
