# ERD v1.1 변경 내용과 근거 (검증 요청용)

- 정리일: 2026-11-27
- 대상 문서: `ERD_테이블정의서.md` v1.1 (DB: MySQL 8, utf8mb4)
- 바탕: `제미나이가 제안한 수정사항.md` (2026-11-26)
- **v2.0 안내 (2026-11-27)**: 2주 가격 계약을 도입하면서 `client_margin_history`는 지우고 `client.margin_adj`를 되돌렸다. 1-1절은 더 이상 쓰지 않는다. 자세한 내용은 `가격계약_근거.md`와 `ERD_테이블정의서.md` v2.0에 있다. 나머지 절(PK 순서, 제약, 타입)은 그대로 유효하다.
- **v2.1 안내 (2026-11-27, 팀장 검토)**: 2절에서 받지 않았던 `inventory_lot.discarded_date`를 넣었다. 폐기 처리일이 소비기한보다 늦을 수 있기 때문이다. 마스터 파일 이름은 `마스터.csv`로 통일했다. 근거는 `검토보고서_반영근거.md`에 있다.
- **v2.2 안내 (2026-11-27)**: 6번 "계정 테이블"은 하나로 합치기로 했다 (`account`, `role`로 admin·user 구분). 3절 표의 `admin_account`와 `client`의 로그인 컬럼은 더 쓰지 않는다.
- 이 문서의 목적: 제안을 어떻게 처리했는지(받음 / 안 받음 / 팀 결정으로 넘김)와 그 근거를 적었다. 이 판단이 맞는지 다시 검증받으려고 만들었다.

## 0. 마스터 CSV로 확인한 사실

제안에 나온 숫자 중 ERD 결정에 쓴 것은 `마스터 (2).csv`(150,861행)로 다시 확인했다 (pandas, 코드 열은 글자로 읽음).

| 확인한 것 | 결과 | 제안 내용과 같은가 |
| --- | --- | --- |
| 열 목록 | `date, rank_code, market, price, freq, item_code, kind_code, item_name, kind_name` | 같음 (`freq` 있음) |
| `freq` 값 | 모든 행 `day` | 같음 |
| 품종 수 / 품종별 시장·등급 개수 | 135품종, 품종마다 `market` 1개, `rank_code` 1개 | 같음 |
| 글자 최대 길이 | item_code 5, kind_code 2, item_name 7, kind_name 12, rank_code 2 | 같음 |
| 최고 가격 | 67,114원 | 같음 |
| 마지막 날 | 2026-11-21 (토). 3주 전 = 2026-10-31 | 같음 |
| 2026-10-30 (금) | 가락도매 53 + 가락정산 44 = 97품종 | 같음 |
| 2026-10-31 (토) | 가락정산 42품종만 | 같음 |
| 2026-11-01 (일) | 0품종 | 같음 |
| 10-31 기준 마지막 가격이 언제인지 | 1일 안 99품종 / 7일보다 오래됨 33품종 / 그중 39~201일 전 26품종 | 26품종은 같음. 제안의 "30~201일"은 실제로 39~201일 |

## 1. 받은 제안 (ERD에 반영)

### 1-1. `client.margin_adj` 삭제, 이력 테이블에서만 읽기

- **제안**: "다음 날 적용" 규칙과 `client.margin_adj`(최근 이력 값을 바로 넣음)가 충돌한다.
- **결정**: `client.margin_adj` 컬럼을 뺐다. 조정값은 항상 `client_margin_history`에서 읽는다.
- **근거**:
  - 오늘 바꾼 값은 `start_date`가 내일이다. 그런데 `client`에 바로 덮어쓰면 오늘 주문에 그 값이 쓰인다.
  - 컬럼을 동기화하는 방법도 있다. 하지만 그러려면 기준 날짜가 바뀔 때마다 다시 맞춰야 한다. 컬럼을 없애는 쪽이 단순하고 틀릴 곳이 없다.
- **규칙**:
  - 어느 날의 조정값 = `start_date <= 그날`인 행 중 `start_date`가 가장 늦은 행.
  - 주문할 때는 주문일을 넣는다. 화면에 지금 값을 보여 줄 때는 `setting.base_date`를 넣는다.
  - 거래처를 등록할 때 첫 행을 만든다 (`start_date` = 등록일, `changed_by` = NULL).
  - 같은 날 두 번 바꾸면 `start_date`가 같으므로 그 행을 덮어쓴다 (PK `(client_id, start_date)`).

```sql
-- 주문일 :d 의 조정값
SELECT margin_adj FROM client_margin_history
WHERE client_id = :c AND start_date <= :d
ORDER BY start_date DESC LIMIT 1;
```

### 1-2. 납품가 반올림

- **결정**: `order_line.unit_price = ROUND(경락가 × (1 + base_margin + margin_adj))`. 데이터 생성, 백엔드, 화면이 모두 같은 식을 쓴다.
- **근거**: 식의 결과는 소수인데 컬럼은 INT다. 반올림 방식이 다르면 CSV와 화면 금액이 1원씩 어긋난다.
- **base_margin 이력은 두지 않는다**: 납품가를 주문 줄에 저장하므로 지난 주문 금액은 바뀌지 않는다. 다시 계산할 일이 없다.

### 1-3. PK 순서 변경

| 테이블 | 전 | 후 | 추가 인덱스 | 근거 |
| --- | --- | --- | --- | --- |
| auction_price | (price_date, item_code, kind_code) | (item_code, kind_code, price_date) | (price_date) | 가장 많은 조회는 "이 품종의 이 날짜 이전 최근 가격"이다. 품종을 앞에 두면 PK 범위 검색 한 번으로 끝난다. 그날 전체 품종 가격은 날짜 인덱스로 찾는다 |
| daily_sales | (sales_date, item_code, kind_code) | (item_code, kind_code, sales_date) | (sales_date) | 품종별 시계열(예측 학습, 추이 화면)이 PK를 그대로 쓴다. 그날 대시보드는 날짜 인덱스로 찾는다 |
| sales_forecast | (base_date, client_id, item_code, kind_code, target_date) | (base_date, item_code, kind_code, client_id, target_date) | 없음 | 발주량 추천은 거래처를 합친 품종별 합계다. 품종이 거래처 앞에 있으면 PK 앞부분으로 찾을 수 있다. 제안처럼 보조 인덱스를 추가하는 대신 순서만 바꿨다 |

### 1-4. 제약

| 테이블 | 제약 | 근거 |
| --- | --- | --- |
| setting | `CHECK (id = 1)` | 설정은 1행만 있어야 한다 |
| inventory_lot | `CHECK (in_qty > 0 AND current_qty >= 0 AND discarded_qty >= 0 AND current_qty + discarded_qty <= in_qty)` | 선입선출 차감 버그로 재고가 음수가 되는 것을 DB에서 막는다 |
| order_line | `UNIQUE (order_id, item_code, kind_code)` | 한 주문에 같은 품종이 두 줄이면 주문서 PDF와 재고 확인이 헷갈린다 |

MySQL은 8.0.16부터 CHECK를 실제로 검사한다.

### 1-5. 타입

| 컬럼 | 전 | 후 | 근거 |
| --- | --- | --- | --- |
| order_line.amount | INT | BIGINT | 넘칠 일은 없다 (1,000kg × 67,114원 ≈ 6,700만). 다른 금액 컬럼(total_amount, sales_amount)과 타입을 맞춰 합계 계산에서 형 변환을 없앤다 |
| admin_account.password_hash, client.password_hash | CHAR(60) | VARCHAR(255) | Spring Security `DelegatingPasswordEncoder`는 `{bcrypt}` 머리말 8자를 붙여 68자가 된다. 그러면 CHAR(60)에 안 들어간다 |

### 1-6. 인덱스·관계

- **customer_order**: 인덱스 `(status)`를 `(status, order_date)`로 바꿨다. admin이 접수 주문을 날짜순으로 보는 화면에 맞춘다. `(client_id, order_date)`는 그대로 둔다.
- **client_margin_history.changed_by**: FK에 `ON DELETE SET NULL`을 걸었다. 컬럼이 NULL을 허용하므로, 관리자를 지워도 이력이 남는다.

### 1-7. 문서 수정

- `product.market` 설명: "가락도매, 없으면 가락정산"을 "품종마다 하나로 고정"으로 바꿨다 (0절에서 확인).
- CSV 적재 규칙:
  - `freq` 열은 넣지 않는다.
  - 코드 열은 글자로 읽는다 (`kind_code` `00` 보존).
  - CSV `date` → `sales_date`.
  - `설정.csv`에 `base_date`가 없으면 적재할 때 넣는다 (마스터 마지막 날 − 21일).
  - `거래처.csv`의 `margin_adj`는 이력 첫 행으로 넣는다.
- ERD 그림:
  - 복합 PK 컬럼을 모두 적었다.
  - `admin_account |o--o{ client_margin_history` 관계선을 넣었다.

## 2. 받지 않은 제안

| 제안 | 이유 |
| --- | --- |
| `lot_id` VARCHAR(30) | 예시 `LOT-20261030-000001`은 19자라 VARCHAR(20)에 들어간다. 하루 100만 건 넘게 입고할 일은 없다 |
| `order_id` VARCHAR(30) | 예시 `ORD-20261030-0001`은 17자다 |
| `item_name`·`kind_name` VARCHAR(50) | 마스터 최대 길이가 7자·12자다. 지금 20·30으로 충분하다. 새 품종은 마스터에서만 들어온다 |
| `shelf_days`, `lead_days` TINYINT UNSIGNED | 값 범위(4~21, 1~수 일)가 TINYINT(−128~127) 안에 있다. 음수를 막아야 한다면 UNSIGNED보다 CHECK가 뜻이 분명하다 |
| `active` BOOLEAN | MySQL에서 BOOLEAN은 TINYINT(1)과 똑같다. 바꿔도 달라지는 것이 없다 |
| `admin_account.active` | 관리자를 지우거나 끄는 기능이 요구사항에 없다. FK 문제는 `ON DELETE SET NULL`로 풀었다 |
| `inventory_lot.discarded_date` | 폐기는 소비기한이 지난 로트의 남은 양이다. 날짜별 폐기량은 `daily_sales.discarded_qty`에 남는다. 로트의 폐기일이 필요해지면 그때 넣는다. **(v2.1에서 넣음)** |
| `daily_sales.in_qty` | 그날 입고량은 `inventory_lot`를 `in_date`로 합하면 된다. 재고 흐름 검증은 이 합계로 한다 |
| 출고 로트 매핑 테이블 | 요구사항 v2.0에서 취소는 `접수` 상태에서만 된다. 출고한 주문은 되돌리지 않으므로 어느 로트에서 뺐는지 기록할 필요가 없다 |
| `customer_order` `(order_date)` 단독 인덱스, `(status, shipped_date)` | 거래처 3곳 규모라 인덱스 효과가 없다. 매출 집계는 `daily_sales`에서 한다 |

## 3. 팀이 정할 것 (ERD로 정할 수 없음)

1. **기준 날짜**: 10-30(금, 97품종)으로 할지, 10-31(토, 42품종)로 두고 가락도매 품종은 전날 가격을 쓸지 정한다. 요구사항 REQ-33의 "데이터 마지막 날의 3주 전"을 고칠지도 함께 정한다. → **10-30으로 정함 (2026-11-27)**
2. **운영 DB 범위**: 11-21까지 차감한 재고를 넣으면, 기준 날짜에 보여 줄 임박·폐기 로트가 이미 0이다. 기준 날짜까지만 넣고 뒤 3주는 평가용으로 뺄지 정한다. 기준 날짜를 앞으로 옮기는 시연(REQ-33)과 함께 정해야 한다.
3. **수익률 적용 시점**: 거래처 조정값은 다음 날부터, 기본 수익률은 바로 적용된다. 하나로 맞출지 정한다.
4. **오래 가격이 없는 품종**: "최근 가격" 규칙만 쓰면 11월에 4월 가격으로 주문을 받는다. 7일★ 넘게 가격이 없는 품종(10-31 기준 33품종)을 주문 목록에서 뺄지 정한다. → **빼기로 정함 (2026-11-27, ERD v2.3).** 10-30 기준으로도 33품종이다
5. **`daily_sales` 빈 날 행**: 재고만 있고 출고·폐기가 없는 날도 행을 만들지 정한다.
6. **계정 테이블**: 로그인 화면이 하나면 합친다(아이디 중복을 DB에서 막음). 화면이 둘이면 지금처럼 `admin_account`와 `client`를 따로 둔다.

## 4. ERD v1.1 요약 (바뀐 곳 **굵게**)

| 테이블 | PK | 주요 컬럼 | 인덱스·제약 |
| --- | --- | --- | --- |
| admin_account | admin_id | login_id UK, **password_hash VARCHAR(255)**, name, created_at | |
| setting | id | base_margin DECIMAL(5,4), lead_days TINYINT, base_date DATE | **CHECK (id = 1)** |
| client | client_id | name, manager, phone, address, login_id UK, **password_hash VARCHAR(255)**, active, created_date (**margin_adj 삭제**) | |
| client_margin_history | (client_id, start_date) | margin_adj, changed_by | changed_by FK **ON DELETE SET NULL** |
| product | (item_code, kind_code) | item_name, kind_name, category, unit, shelf_days, **market (품종별 고정)**, rank_code | |
| auction_price | **(item_code, kind_code, price_date)** | price INT | **(price_date)** |
| customer_order | order_id | client_id, order_date, status ENUM('접수','출고','취소'), shipped_date | (client_id, order_date), **(status, order_date)** |
| order_line | (order_id, line_no) | item_code, kind_code, qty, **unit_price = ROUND(...)**, **amount BIGINT** | **UNIQUE (order_id, item_code, kind_code)** |
| inventory_lot | lot_id | item_code, kind_code, auction_date, in_date, expire_date, in_qty, in_price, total_amount, current_qty, discarded_qty | (item_code, kind_code, expire_date), **수량 CHECK** |
| daily_sales | **(item_code, kind_code, sales_date)** | sold_qty, sales_amount, discarded_qty, end_stock_qty | **(sales_date)** |
| sales_forecast | **(base_date, item_code, kind_code, client_id, target_date)** | pred_qty DECIMAL(10,2) | |
| price_forecast | (base_date, item_code, kind_code, target_date) | pred_price INT | |

전체 컬럼 정의는 `ERD_테이블정의서.md`에 있다.

## 5. 검증해 줬으면 하는 것

1. 1-1: `client.margin_adj`를 없애고 이력에서 읽는 방식에 빠진 경우가 있는가? (등록일 이전 주문, 같은 날 두 번 변경, 기준 날짜를 앞으로 옮기기)
2. 1-3: PK 순서 변경이 조회 패턴에 맞는가? `sales_forecast`에서 보조 인덱스 대신 PK 순서만 바꾼 것이 충분한가?
3. 2절: 받지 않은 이유 중 틀린 것이 있는가? 특히 `discarded_date`와 출고 로트 매핑을 뺀 판단.
4. 이 ERD로 요구사항 v2.2(REQ-01~41) 중 저장할 곳이 없는 기능이 있는가?
5. 0절 숫자와 다르게 나오는 것이 있는가?
