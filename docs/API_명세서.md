# 청과물 재고·발주 관리 API 명세서

Nov 27, 2026 · @김진욱

## 공통 규칙

백엔드는 FastAPI, 응답은 JSON, 인증은 JWT입니다. 기준은 요구사항 정의서 v3.0과 `ERD_테이블정의서.md` v2.7(12-01, RTR)이고, ★은 제안 값입니다.

| 항목 | 규칙 |
| --- | --- |
| 기본 주소 | `/api`. 액세스 토큰 없이 부르는 API는 로그인(1번)·토큰 갱신(44번)·로그아웃(45번) 셋. 44·45번은 리프레시 토큰 쿠키로 확인합니다 |
| 계정 | admin과 user는 같은 `account` 테이블에서 `role`로 나눕니다 (ERD v2.2). user 계정은 `client_id`로 거래처와 이어집니다 |
| URL 나누기 | user 전용은 `/api/user/...`, admin 전용은 `/api/admin/...`, 둘 다 쓰는 것은 `/api/auth/...`와 `/api/products` |
| 인증 (REQ-43) | 헤더 `Authorization: Bearer <액세스 토큰>`. 액세스 토큰은 60분(`expires_in` 3600). 서버는 JWT 서명·만료·`token_use`를 보고, `sid` 세션이 그 계정의 것이고 살아 있는지, 거래처가 사용 중인지 확인합니다. 토큰이 없거나 만료되면 401이고, 세션이 만료·폐기되면 JWT 시간이 남아 있어도 401 |
| RTR (REQ-48) | 리프레시 토큰은 HttpOnly 쿠키로만 주고 갱신(44번)할 때마다 새 것으로 바꿉니다. 리프레시 토큰은 최대 120분, 로그인 세션은 처음 로그인부터 최대 240분(갱신해도 늘지 않음). 저장은 ERD 15절 `auth_session`·16절 `refresh_token`. 토큰·세션 시각은 기준 날짜가 아니라 서버 실제 UTC 시각입니다. 토큰 원문·쿠키·Authorization 헤더는 로그에 남기지 않습니다 |
| 토큰 내용 | HS256. `sub`(account\_id), `role`(`admin` / `user`), `client_id`(user만), `sid`(로그인 세션 UUID), `token_use`(`access`), `iat`, `exp`(= `iat` + 3600). `sid`가 없는 예전 토큰은 401이고 다시 로그인합니다 |
| 쿠키·CSRF | 쿠키 `refresh_token`: HttpOnly, Secure(HTTPS 운영), SameSite=Strict, Path=`/api/auth`, Domain 없음, Max-Age 최대 7200(남은 토큰·세션 시간만큼). 1·44·45번은 `Origin`이 허용한 프론트 주소이고 `X-CSRF-Protection: 1` 헤더가 있어야 합니다. 아니면 403 `CSRF_FAILED`. 토큰 응답은 `Cache-Control: no-store`. CORS는 `allow_credentials=True`, 허용 주소를 정확히(`*` 안 됨), 커스텀 헤더 허용. 프론트 axios는 `withCredentials: true`. 같은 사이트 배포 기준이고, 로컬 HTTP 개발에서는 Secure만 끌 수 있습니다 |
| 역할 권한 (REQ-44) | `/api/admin` 라우터 전체에 admin 검사를 한 번 겁니다 (FastAPI `APIRouter(dependencies=[...])`). user 토큰이면 어떤 admin API도 403이고 데이터는 주지 않습니다. `/api/user`도 같은 방식으로 user만 받습니다 |
| 화면 나누기 | 로그인 응답의 `role`로 admin 화면(`/admin/...`)과 user 화면 중 하나만 엽니다. user에게는 admin 메뉴·라우트를 만들지 않고, 주소를 직접 쳐도 user 첫 화면으로 보냅니다. admin 화면 코드는 React `lazy`로 나눠 user 브라우저가 내려받지 않게 합니다 |
| API 문서 | FastAPI `/docs`는 모든 API를 보여 줍니다. 시연·배포 때는 끕니다 (`FastAPI(docs_url=None, redoc_url=None)`) |
| 거래처 분리 (REQ-45) | user API는 토큰의 client\_id로만 찾습니다. 다른 거래처의 주문·PDF를 요청하면 403이 아니라 404 |
| 사용 중지 | 거래처가 `active = 0`이면 로그인은 틀린 비밀번호와 같은 401, 이미 받은 토큰으로 부르거나 갱신하면 403 `ACCOUNT_INACTIVE`. 사용 중지(11번)·비밀번호 변경(12번) 때 그 계정의 로그인 세션을 모두 폐기합니다 |
| 오늘 | 모든 API에서 '오늘'은 서버 시계가 아니라 `setting.base_date`(기준 날짜)입니다. 경락가·입고 등 오늘 뒤의 데이터는 읽지 않습니다 (DB에는 11-21까지 있음) |
| 유효 계약 | `start_date <= 오늘 <= end_date`이고 `status = '확정'`인 그 거래처의 계약. 계약을 만들거나 확정할 때 같은 거래처의 기간이 겹치면 409 |
| 동시 처리 | 주문 접수·출고·폐기는 트랜잭션 하나로 하고, 그 품종의 입고 건을 `SELECT ... FOR UPDATE`로 잠급니다 |
| 같은 요청 반복 | 이미 출고·취소·확정된 것을 다시 요청하면 200과 지금 상태를 돌려주고 아무것도 바꾸지 않습니다 (버튼을 두 번 눌렀을 때) |
| 이름 짓기 | JSON 키는 DB 컬럼 이름 그대로 snake\_case (`item_code`, `unit_price`) |
| 값 형식 | 날짜 `YYYY-MM-DD`, 시각 `YYYY-MM-DD HH:MM:SS`, 금액 원 단위 정수, 수량 kg 정수, 비율 소수(0.25 = 25%). 예측 주문량 `pred_qty`만 소수 |
| 반올림 | `Decimal`의 `ROUND_HALF_UP`. 파이썬 `round()`는 쓰지 않습니다 (`round(4125, -1)`이 4120이 됨) |
| 코드 | `item_code`·`kind_code`는 글자입니다. `"00"`을 숫자 0으로 바꾸지 않습니다 |
| 목록 | 쪽 나누기(페이지네이션)는 하지 않습니다. 기간(`from`·`to`)을 안 주면 오늘까지 최근 30일이고, 양 끝 날짜를 포함합니다 |

**오류 응답**은 `{"detail": {"code": "NO_CONTRACT", "message": "확정된 계약이 없어 주문할 수 없습니다"}}` 모양입니다. 화면은 `message`를 보여 주고, 다르게 처리할 때는 `code`로 나눕니다. FastAPI 기본 422도 같은 모양으로 바꾸는 예외 처리기를 하나 두고, 칸별 메시지는 `fields`에 넣습니다. 아래 절에서 `400 "메시지"`라고 적은 곳은 그 `message`입니다.

| HTTP | code | 언제 |
| --- | --- | --- |
| 400 | `NO_CONTRACT`, `NOT_IN_CONTRACT`, `SALES_STOPPED`, `DUPLICATE_ITEM`, `CSV_INVALID`, `BAD_DATE`, `BAD_REQUEST` | 업무 규칙에 맞지 않음. `NOT_IN_CONTRACT`는 계약 줄 추가·재개 때 판매 불가·경락가 없는 품종에도 씁니다. `BAD_REQUEST`는 요청 값끼리 맞지 않을 때입니다 (20번 가격과 중단을 같이 보냄 등) |
| 401 | `INVALID_CREDENTIALS`, `UNAUTHORIZED` | 로그인 실패(사용 중지 거래처 포함) / 액세스 토큰 없음·서명 오류·만료·용도 다름, 리프레시 토큰 없음·모름·만료·폐기·재사용, 세션 만료·폐기 |
| 403 | `FORBIDDEN`, `ACCOUNT_INACTIVE`, `CSRF_FAILED` | user가 admin API 호출(반대도), 사용 중지 거래처의 토큰 사용·갱신, Origin·CSRF 헤더 확인 실패(1·44·45번, 새 코드 제안) |
| 404 | `NOT_FOUND` | 없거나 다른 거래처 것 |
| 409 | `ORDER_STATE`, `CONTRACT_STATE`, `CONTRACT_OVERLAP`, `INSUFFICIENT_STOCK`, `LOGIN_ID_EXISTS`, `LOT_DUPLICATE` | 지금 상태에서 할 수 없음 (출고된 주문 취소, 재고가 모자란 출고 등) |
| 422 | `VALIDATION_ERROR` | 입력 형식 오류 (수량에 글자·소수, 날짜 형식) |

인증 401의 메시지는 하나입니다: `"인증이 만료되었거나 유효하지 않습니다. 다시 로그인해 주세요."` 리프레시 토큰 재사용도 같은 401이고, 재사용이었다는 것은 세션의 폐기 사유에만 남깁니다.

## API 목록

API는 54개입니다 (42·43번은 박솔원 명세에서 보충, 44·45번은 RTR, 46~49번은 user 계약 내역·문서 받기 2026-12-04, 50~54번은 구매 통계·품종 추가 요청 2026-12-05). 기능 요구사항 38개가 모두 어느 API에든 들어갑니다. 권한은 공통(로그인한 누구나)·user·admin이고, 담당은 WBS를 따른 제안입니다.

| # | 기능 | 메서드 | URL | 요청 값 | 응답 값 | 권한 | REQ | 담당 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 로그인 | POST | `/api/auth/login` | 아이디, 비밀번호 | 액세스 토큰, 역할, 이름, 리프레시 토큰 쿠키 | 없음 | 01, 48 | 소수민 |
| 2 | 품목 조회 | GET | `/api/products` | 분류, 검색어 | 품종 목록 | 공통 | 02 | 소수민 |
| 3 | 내 계약 품목·계약가 | GET | `/api/user/contract` | 없음 | 계약 기간, 품종별 계약가 (재고 수량은 안 줌) | user | 03 | 소수민 |
| 4 | 주문하기 | POST | `/api/user/orders` | 품종·수량 목록 | 주문 번호, 줄별·총금액 | user | 04 | 박솔원 |
| 5 | 내 주문 목록 | GET | `/api/user/orders` | 기간, 상태 | 주문 목록 | user | 05 | 박솔원 |
| 6 | 내 주문 상세 | GET | `/api/user/orders/{order_id}` | 없음 | 주문과 주문 줄 | user | 05, 45 | 박솔원 |
| 7 | 주문서 PDF | GET | `/api/user/orders/{order_id}/pdf` | 없음 | PDF 파일 | user | 06, 45 | 박솔원 |
| 8 | 주문 취소 (user) | POST | `/api/user/orders/{order_id}/cancel` | 없음 | 바뀐 상태 | user | 07 | 박솔원 |
| 9 | 거래처 목록 | GET | `/api/admin/clients` | 사용 여부 | 거래처 목록 (담당자·연락처·주소, 적용 수익률, 첫 주문일, 주문 수 포함) | admin | 08 | 소수민 |
| 10 | 거래처 등록·계정 발급 | POST | `/api/admin/clients` | 상호, 담당자, 연락처, 주소, 아이디, 초기 비밀번호, 조정값 | 거래처, 함께 만든 계약 번호 | admin | 08, 46 | 소수민 |
| 11 | 거래처 수정·사용 중지·수익률 조정 | PATCH | `/api/admin/clients/{client_id}` | 바꿀 칸만 | 바뀐 거래처 | admin | 08, 09 | 소수민 |
| 12 | 거래처 비밀번호 바꾸기 | PUT | `/api/admin/clients/{client_id}/password` | 새 비밀번호 | 없음 (204) | admin | 08, 46 | 소수민 |
| 13 | 설정 조회 | GET | `/api/admin/settings` | 없음 | 수익률, 최소 수익률, 안전 재고 비율, 계약 주기, 기준 날짜 | admin | 10, 38 | 소수민 |
| 14 | 기본 설정 바꾸기 | PATCH | `/api/admin/settings` | 바꿀 값만 | 바뀐 설정 | admin | 10 | 소수민 |
| 15 | 기준 날짜 정하기·하루 넘기기 | PUT | `/api/admin/settings/base-date` | 날짜 | 새 날짜, 새로 만든 초안·폐기 건수 | admin | 38, 14, 24 | 미정 |
| 16 | 계약 목록 | GET | `/api/admin/contracts` | 거래처, 상태, 날짜 | 계약 목록 | admin | 12, 14 | 소수민 |
| 17 | 계약 상세 (추천 근거 포함) | GET | `/api/admin/contracts/{contract_id}` | 없음 | 계약, 품종별 P7·P̂2·완충분·추천가·계약가 | admin | 11, 12 | 소수민 |
| 18 | 초안 고치기 | PATCH | `/api/admin/contracts/{contract_id}/lines` | 품종별 계약가, 빼기 또는 추가 | 바뀐 줄 | admin | 12 | 소수민 |
| 19 | 계약 확정 | POST | `/api/admin/contracts/{contract_id}/confirm` | 없음 | 확정한 계약 | admin | 12 | 소수민 |
| 20 | 기간 중 수정·판매 중단·재개 | POST | `/api/admin/contracts/{contract_id}/changes` | 품종, 새 계약가 또는 중단, 사유 | 추가한 줄 | admin | 13 | 소수민 |
| 21 | 모든 계약에 품종 추가·재개 | POST | `/api/admin/contracts/current/items` | 품종, 사유 | 거래처별 추가·재개한 줄, 건너뛴 계약 | admin | 13 | 소수민 |
| 22 | 주문 목록 (전체) | GET | `/api/admin/orders` | 기간, 거래처, 상태 | 주문 목록, 재고 부족 표시 | admin | 15, 17 | 박솔원 |
| 23 | 주문 상세 (admin) | GET | `/api/admin/orders/{order_id}` | 없음 | 주문 줄, 줄별 차감할 입고 건 미리보기, 모자란 양 | admin | 16, 17 | 박솔원 |
| 24 | 출고 | POST | `/api/admin/orders/{order_id}/ship` | 없음 | 출고일, 품종별로 줄인 입고 건 | admin | 16, 23 | 박솔원 |
| 25 | 주문 취소 (admin) | POST | `/api/admin/orders/{order_id}/cancel` | 없음 | 바뀐 상태 | admin | 07 | 박솔원 |
| 26 | 입고 등록 (낙찰 내역 CSV) | POST | `/api/admin/lots/upload` | CSV 파일, `confirm` | 저장 건수, 오류 줄, 이미 입고된 것과 같은 줄 | admin | 18, 19, 20 | 소수민 |
| 27 | 입고 건 목록 | GET | `/api/admin/lots` | 품종, 입고 기간, 남은 것만, 폐기된 것만 | 입고 건 목록 | admin | 20 | 소수민 |
| 28 | 소비기한 고치기 | PATCH | `/api/admin/lots/{lot_id}` | 소비기한 | 바뀐 입고 건 | admin | 19 | 소수민 |
| 29 | 품종별 재고 | GET | `/api/admin/inventory` | 분류, 검색어 | 품종별 총 재고·출고 전 주문·쓸 수 있는 재고·임박 양 | admin | 21 | 소수민 |
| 30 | 소비기한별 재고 | GET | `/api/admin/inventory/{item_code}/{kind_code}` | 없음 | 소비기한 이른 순 입고 건, 경매일·입고량·잔량, 남은 일수 | admin | 22 | 소수민 |
| 31 | 판매·폐기 집계 | GET | `/api/admin/reports/sales` | 기간, 분류 | 품종별 판매량·매출·폐기량·폐기율 | admin | 25 | 소수민 |
| 32 | 폐기 손실 금액 (선택) | GET | `/api/admin/reports/discard-loss` | 기간 | 품종별 손실 금액, 합계 | admin | 26 | 소수민 |
| 33 | 계약 수익성 비교 (선택) | GET | `/api/admin/reports/contract-profit` | 기간 | 품종별 계약가·평균 입고가·수익률 | admin | 27 | 소수민 |
| 34 | 과거 주문 기록 등록 | POST | `/api/admin/order-history/upload` | CSV 파일 | 저장 건수, 오류 줄 | admin | 28 | 소수민 |
| 35 | 알림 목록 | GET | `/api/admin/alerts` | 종류 | 알림 목록 | admin | 14, 29, 30, 31 | 박솔원 |
| 36 | 시세 이탈 알림 확인 | POST | `/api/admin/alerts/price/confirm` | 계약 번호, 품종, valid\_from | 없음 (204) | admin | 31 | 박솔원 |
| 37 | 판매량 예측 | GET | `/api/admin/forecasts/sales` | 거래처, 품종 | 날짜별 예측 주문량, 예측 불가 거래처 | admin | 32, 34 | 박솔원 |
| 38 | 도매가 예측 | GET | `/api/admin/forecasts/prices` | 분류, 품종 | 2주차 예측, 오늘 가격 대비 등락률 | admin | 33 | 박솔원 |
| 39 | 발주량 추천 | GET | `/api/admin/recommendations` | 분류 | 품종별 추천 발주량과 근거 | admin | 35, 36 | 박솔원 |
| 40 | 대시보드 | GET | `/api/admin/dashboard` | 기간, 단위(주·월), 묶음(분류·품종·거래처), 거래처 | 요약 카드 값, 기간별 판매량·매출, 거래처별 매출 | admin | 37 | 소수민 |
| 41 | 내 계정 정보 | GET | `/api/auth/me` | 없음 | 역할, 이름, 거래처 번호 | 공통 | 01 | 소수민 |

- 자동으로 도는 일(계약 초안 REQ-14, 폐기 처리 REQ-24)은 따로 API가 없습니다. 기준 날짜를 바꿀 때(15번) 함께 돈니다.
- 선입선출 차감(REQ-23)은 출고(24번) 안에서 합니다.
- 추천가 계산(REQ-11)은 초안을 만들 때 하고, 결과는 17번으로 봅니다.

박솔원 명세에서 보충한 API:

| # | 기능 | 메서드 | URL | 요청 값 | 응답 값 | 권한 | REQ | 담당 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 42 | 경락가 이력 | GET | `/api/admin/products/{item_code}/{kind_code}/prices` | 기간 | 날짜별 경락가, 오늘 기준 P7·최근 3일 평균 | admin | 11, 31 | 소수민 |
| 43 | 계약 추가 후보 | GET | `/api/admin/contracts/{contract_id}/candidates` | 없음 | 판매 가능한데 이 계약에서 판매 중이 아닌 품종(없음·중단)과 오늘 기준 추천가 | admin | 12, 13 | 소수민 |

RTR(REQ-48, 리프레시 토큰 순환) API. 2026-12-01 도입 확정:

| # | 기능 | 메서드 | URL | 요청 값 | 응답 값 | 권한 | REQ | 담당 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 44 | 토큰 갱신 | POST | `/api/auth/refresh` | 리프레시 토큰 쿠키 | 새 액세스 토큰, 새 리프레시 토큰 쿠키 | 없음 | 48 | 소수민 |
| 45 | 로그아웃 | POST | `/api/auth/logout` | 리프레시 토큰 쿠키 | 없음 (204) | 없음 | 48 | 소수민 |
| 46 | 내 계약 목록 | GET | `/api/user/contracts` | 없음 | 확정 계약 목록 | user | 03 | 김진욱 |
| 47 | 내 계약 상세 | GET | `/api/user/contracts/{contract_id}` | 없음 | 품종별 계약가·기간 중 변경 | user | 03 | 김진욱 |
| 48 | 주문서 여러 건 PDF | GET | `/api/user/order-pdfs?ids=` | 주문 번호(쉼표) | PDF 파일 | user | 06 | 김진욱 |
| 49 | 계약서 PDF | GET | `/api/user/contracts/{contract_id}/pdf` | 없음 | PDF 파일 | user | 03 | 김진욱 |
| 50 | 품종별 구매 통계 | GET | `/api/user/order-stats?from=&to=` | 기간 (최대 366일) | 품종별 주문 횟수·수량·금액·마지막 주문, 월별 금액 | user | 05 | 김진욱 |
| 51 | 요청할 수 있는 품종 | GET | `/api/user/requestable-items` | 없음 | 판매 가능한데 지금 계약에 없는 품종 | user | 12, 13 | 김진욱 |
| 52 | 내 품종 추가 요청 목록 | GET | `/api/user/item-requests` | 없음 | 요청·상태·담당자 답 | user | 12, 13 | 김진욱 |
| 53 | 품종 추가 요청 | POST | `/api/user/item-requests` | 품종, 남길 말 | 만든 요청 (201) | user | 12, 13 | 김진욱 |
| 54 | 품종 추가 요청 목록·처리 | GET, POST | `/api/admin/item-requests?status=`, `/api/admin/item-requests/{request_id}/decision` | 상태 / 반영·거절, 답 | 요청 목록 / 처리한 요청 | admin | 12, 13 | 김진욱 |

## 인증·계정·거래처

### 1. 로그인 `POST /api/auth/login`

하나의 주소로 admin과 user가 모두 로그인합니다. 서버는 `account`에서 `login_id`로 찾고, 비밀번호와 역할을 확인합니다.

```json
// 요청
{ "login_id": "client_a", "password": "pass1234" }

// 응답 200
// + 헤더 Set-Cookie: refresh_token=...; HttpOnly; Secure; SameSite=Strict; Path=/api/auth; Max-Age=7200
{ "access_token": "eyJhbGciOi...", "token_type": "bearer", "expires_in": 3600,
  "account": { "account_id": "US-001", "role": "user", "name": "담당자A",
               "client_id": "CL-001", "client_name": "거래처A" } }
```

- admin이면 `role`은 `admin`이고 `client_id`·`client_name`은 `null`입니다.
- 아이디·비밀번호가 틀리거나 사용 중지 거래처면 모두 401 `INVALID_CREDENTIALS` `"아이디 또는 비밀번호가 맞지 않습니다"`. 어느 쪽이 틀렸는지, 계정이 멈춘 건지는 알려 주지 않습니다.
- 요청에는 `Origin`(허용한 프론트 주소)과 `X-CSRF-Protection: 1` 헤더가 있어야 합니다. 아니면 403 `CSRF_FAILED`.
- 성공하면 `auth_session` 1행과 첫 `refresh_token`(generation 1)을 한 트랜잭션으로 만들고, 커밋한 뒤 응답합니다. 리프레시 토큰은 본문이 아니라 `Set-Cookie`로 줍니다.
- 화면은 `role`을 보고 admin 화면이나 user 화면 하나만 엽니다. 새로고침하면 메모리의 액세스 토큰이 없어지므로 44번으로 다시 받고 41번으로 계정을 확인합니다.
- 41번 `GET /api/auth/me` 응답은 위 `account`에 `base_date`를 더한 것입니다. user 화면도 '오늘'을 이 값으로 보여 줍니다 (설정 API는 admin 전용). 41번은 `Authorization: Bearer <액세스 토큰>`으로 부르고, 서버는 공통 규칙 '인증'대로 JWT와 세션을 확인합니다.
- 사용 중지된 거래처가 이미 받은 토큰도 막습니다. user API는 부를 때마다 `client.active`를 확인해 403 `ACCOUNT_INACTIVE`를 돌려줍니다.

### 44. 토큰 갱신 `POST /api/auth/refresh` (REQ-48)

```http
POST /api/auth/refresh
Cookie: refresh_token=<리프레시 토큰>
Origin: http://localhost:5173
X-CSRF-Protection: 1
```

```json
// 요청 본문 없음
// 응답 200 (+ 헤더 Set-Cookie: refresh_token=<새 리프레시 토큰>; ...)
{ "access_token": "eyJ...", "token_type": "bearer", "expires_in": 3600 }
```

- 지금 토큰에 `used_at`을 적고 다음 세대(generation + 1) 토큰을 만드는 일을 한 트랜잭션으로 합니다. 새 리프레시 토큰은 쿠키로 줍니다.
- 리프레시 토큰 만료 = MIN(발급 + 120분, 세션 절대 만료). 세션 절대 만료(처음 로그인 + 240분)는 갱신해도 늘지 않습니다. 그 뒤에는 다시 로그인해야 합니다. 갱신 없이 120분이 먼저 지나도 다시 로그인합니다.
- 이미 쓴 토큰이 다시 오면 탈취로 보고, 그 토큰의 만료와 관계없이 그 세션을 폐기(`token_reuse`)합니다. 폐기를 먼저 커밋한 뒤 401을 돌려줍니다. 같은 토큰으로 동시에 갱신하면 하나만 성공하고 나머지는 재사용으로 처리됩니다. 성공 응답을 못 받아 같은 토큰을 다시 보낸 경우에도 다시 로그인해야 합니다.
- 쿠키 없음, 모르는 토큰, 만료, 폐기, 재사용, 세션 만료는 모두 401 `UNAUTHORIZED`입니다. 재사용인지는 응답에 드러내지 않습니다.
- 사용 중지 거래처의 토큰이면 403 `ACCOUNT_INACTIVE`, Origin·CSRF 헤더가 틀리면 403 `CSRF_FAILED`입니다.
- 화면: API가 401을 받으면 44번을 한 번 부르고 원래 요청을 한 번만 다시 보냅니다. 여러 요청·브라우저 탭이 동시에 401을 받아도 갱신은 한 번에 하나만 보냅니다. 두 번 보내면 두 번째가 재사용으로 걸려 로그아웃됩니다. 44번도 실패하면 로그인 화면으로 갑니다.
- 액세스 토큰은 화면 메모리에만 둡니다. localStorage·sessionStorage에는 토큰을 넣지 않습니다. 새로고침하면 44번으로 다시 받습니다.

### 45. 로그아웃 `POST /api/auth/logout` (REQ-48)

- 요청 본문은 없습니다. 리프레시 토큰 쿠키와 Origin·CSRF 헤더를 확인합니다.
- 지금 세션만 폐기(`logout`)하고 쿠키를 지운 뒤 204를 돌려줍니다. 다른 곳에서 로그인한 세션은 그대로입니다. 쿠키를 지울 때는 만들 때와 같은 이름·Path·Domain을 씁니다.
- 쿠키가 없거나 이미 끝난 세션이어도 204입니다. CSRF 확인 실패만 403입니다.
- 폐기를 커밋한 뒤 시작하는 API 요청은 막힙니다. 남은 액세스 토큰도 세션이 폐기돼 401이 됩니다. 이미 처리 중인 요청까지 멈추지는 않습니다.
- 화면은 메모리의 액세스 토큰을 지웁니다.
- 11번으로 거래처를 사용 중지하거나 12번으로 비밀번호를 바꾸면, 같은 트랜잭션에서 그 계정의 세션을 모두 폐기합니다(`client_disabled`, `password_reset`). 다시 사용으로 바꿔도 폐기한 세션은 되살리지 않습니다.

### 2. 품목 조회 `GET /api/products?category=서류&q=고구마`

```json
[ { "item_code": "151", "kind_code": "00", "item_name": "고구마", "kind_name": "밤",
    "category": "서류", "unit": "kg", "shelf_days": 21 } ]
```

두 값 모두 없으면 135품종 전체입니다. `q`는 품목명·품종명에서 찾습니다.

### 9. 거래처 목록 `GET /api/admin/clients?active=1`

```json
[ { "client_id": "CL-001", "name": "거래처A", "manager": "담당자A", "phone": "010-0000-0001",
    "address": "서울시 송파구", "login_id": "fresh_mart01", "margin_adj": 0.02,
    "applied_margin": 0.27, "first_order_date": "2024-01-01", "record_days": 1033,
    "order_count": 771, "active": 1, "created_date": "2024-01-01" } ]
```

- `manager`·`phone`·`address`는 거래처 화면에 보여 주고 11번 수정 칸을 채우는 데 씁니다 (2026-12-02 추가, 화면설계서 SCR-09).
- `order_count`는 취소를 뺀 주문 수입니다 (2026-12-02 추가).

- `applied_margin` = 기본 수익률 + 그 거래처 조정값입니다 (REQ-09).
- `first_order_date`는 그 거래처의 첫 주문일이고, 주문이 없으면 `null`입니다. `record_days` = 오늘 − 첫 주문일입니다. 28일★보다 작으면 판매량 예측에서 빠집니다 (REQ-34).

### 10. 거래처 등록·계정 발급 `POST /api/admin/clients`

```json
// 요청
{ "name": "거래처C", "manager": "담당자C", "phone": "010-0000-0003",
  "address": "경기도 OO시", "login_id": "client_c", "password": "init1234",
  "margin_adj": 0.00 }

// 응답 201
{ "client_id": "CL-003", "name": "거래처C", "login_id": "client_c",
  "margin_adj": 0.00, "active": 1, "created_date": "2026-10-27",
  "contract_id": "CT-20261027-CL003" }
```

- `client`와 `account`(role = user, `client_id` = 새 거래처) 행을 한 트랜잭션으로 만듭니다. 계정의 `name`은 담당자 이름입니다.
- 비밀번호는 bcrypt 해시로만 저장하고, 어떤 응답에도 넣지 않습니다 (REQ-46).
- `login_id`가 이미 있으면 409 `LOGIN_ID_EXISTS`. admin·user가 한 테이블이라 UNIQUE 하나로 막힙니다.
- `created_date`는 기준 날짜입니다.
- 등록과 함께 등록일부터 지금 계약 기간 끝까지의 계약을 `초안`으로 만듭니다 (REQ-08). admin이 확정해야 그 거래처가 주문할 수 있습니다.

### 11. 거래처 수정 `PATCH /api/admin/clients/{client_id}`

바꿀 칸만 보냅니다. 바꿀 수 있는 칸은 `name`, `manager`, `phone`, `address`, `margin_adj`, `active`입니다.

```json
{ "margin_adj": 0.05 }
```

- `margin_adj`를 바꾸면 다음에 만드는 계약의 추천가부터 반영합니다. 이미 확정한 계약과 지금 초안은 바꾸지 않습니다 (REQ-09).
- `active: 0`으로 바꾸면 그 거래처는 로그인·주문이 막히고 다음 초안에서 빠집니다. 같은 트랜잭션에서 그 계정의 로그인 세션을 모두 폐기합니다(`client_disabled`). 거래처는 지우지 않습니다.

### 12. 거래처 비밀번호 바꾸기 `PUT /api/admin/clients/{client_id}/password`

```json
{ "new_password": "init5678" }
```

- 응답 204. 비밀번호 규칙은 10번과 같습니다(UTF-8 1\~72바이트, bcrypt 해시로만 저장). 바꾸면 그 계정의 로그인 세션을 모두 폐기합니다(`password_reset`) (2026-12-02, 백엔드 구현에 맞춰 적음).
- 아이디(`login_id`)는 바꿀 수 없습니다. 비밀번호는 12번으로 따로 바꾸고, 바꾸면 그 계정의 로그인 세션을 모두 폐기합니다(`password_reset`).

### 15. 기준 날짜 `PUT /api/admin/settings/base-date`

```json
// 요청: 하루 넘기기는 화면이 지금 날짜 + 1을 보냅니다
{ "base_date": "2026-10-31" }

// 응답 200
{ "base_date": "2026-10-31", "drafts_created": 0,
  "lots_discarded": 4, "discarded_qty": 210,
  "contracts_confirmed": 0, "lots_added": 0, "orders_added": 0, "orders_shipped": 0, "ship_failed": 0 }
```

- 시연 DB(`demo_stage_*` 테이블이 있는 DB, 2026-12-07)에서는 지난 날짜부터 새 날짜까지 **하루씩** 아래를 돌리고 합계를 돌려줍니다. 그 밖의 DB 에서는 뒤 5칸이 0입니다.
  - 그날 경락가 반영 → 아래 1·2 (예측값을 먼저 만들고 초안) → 그날 시작하는 초안 자동 확정 → 그날 입고 로트·주문(그 계약가로) 넣기 → 데이터상 그날 출고할 주문을 24번과 같은 코드로 출고(재고 부족이면 `ship_failed`, 접수로 남김) → 재고 있는 품종의 그날 일별 행 채우기.
  - 2026-12-10(시연 끝)을 넘는 날짜는 시작 전에 400 `BAD_DATE`.

날짜를 바꾸면 서버가 그 자리에서 두 가지를 돌립니다. 알림·예측·추천은 조회할 때 새 날짜로 계산하므로 따로 할 일이 없습니다.

1. 폐기 처리 (REQ-24): 소비기한이 새 날짜 전인데 남은 양이 있는 입고 건을 폐기합니다. `discarded_date`는 새 기준 날짜입니다.
2. 계약 초안 (REQ-14): 다음 계약 시작이 3일★ 안으로 들어오면(다음 계약 시작 3일 전부터, 11-02 시작이면 10-30) 사용 중인 거래처마다 초안을 만듭니다. 이미 있으면 다시 만들지 않습니다.

날짜는 앞으로만 갈 수 있습니다. 뒤로 돌리면 출고·폐기를 되돌려야 해서 400을 돌려줍니다. 시연을 처음부터 다시 하려면 DB를 다시 적재합니다.

## 가격 계약

계약은 초안일 때만 줄을 고치거나 지울 수 있고, 확정 뒤에는 새 줄을 더하기만 합니다. 확정 계약의 기록은 지우지 않습니다 (ERD v2.1).

### 3. 내 계약 품목·계약가 `GET /api/user/contract`

```json
{ "contract_id": "CT-20261019-CL001", "start_date": "2026-10-19", "end_date": "2026-11-01",
  "items": [
    { "item_code": "151", "kind_code": "00", "item_name": "고구마", "kind_name": "밤",
      "category": "서류", "unit_price": 4120 },
    { "item_code": "152", "kind_code": "01", "item_name": "감자", "kind_name": "수미(노지)",
      "category": "서류", "unit_price": 2350 } ] }
```

- `items`는 오늘 유효한 줄만입니다. 품종마다 `valid_from <= 오늘`인 줄 중 가장 늦은 줄이고, 그 줄이 `is_active = 0`이면 빠집니다.
- `orderable_qty`(주문 가능 수량) 같은 재고 수량은 거래처에 주지 않습니다 (2026-11-30). 경매 당일 입고로 채울 수 있어 주문은 재고와 관계없이 모두 받고, 모자란 양은 admin이 재고 부족 알림(REQ-17)과 발주량 추천(REQ-35)으로 채웁니다.
- 유효 계약이 없으면 `contract_id`가 `null`이고 `items`는 빈 목록입니다. 화면은 "확정된 계약이 없어 주문할 수 없습니다"를 보여 줍니다.

### 17. 계약 상세 `GET /api/admin/contracts/{contract_id}`

```json
{ "contract_id": "CT-20261102-CL001", "client_id": "CL-001", "client_name": "거래처A",
  "start_date": "2026-11-02", "end_date": "2026-11-15", "status": "초안",
  "confirmed_by": null, "confirmed_at": null, "margin": 0.28,
  "lines": [
    { "item_code": "151", "kind_code": "00", "item_name": "고구마", "kind_name": "밤",
      "valid_from": "2026-11-02", "recent_price": 3000, "pred_price": 3100,
      "buffer_rate": 0.05, "base_cost": 3050, "suggested_price": 4000, "unit_price": 4000,
      "volatile": 0, "is_active": 1, "reason": null, "changed_by": null, "current": true } ] }
```

- `lines`에는 수정 기록까지 모든 줄이 들어 있습니다. 품종·`valid_from` 순서이고, 오늘 적용되는 줄이 `current: true`입니다.
- `margin` = 기본 수익률 + 그 거래처 조정값입니다. 추천 근거로 화면에 보여 줍니다.
- `pred_price`가 `null`이면 모델을 쓰지 않은 품종입니다. `volatile: 1`이면 화면에 '변동 큼'을 표시합니다.
- 추천가 식은 `ROUND(MAX((P7 + P̂2 × (1 + b)) ÷ 2 × (1 + m), MAX(P7, P̂2) × (1 + min_margin)), -1)`입니다. 서버는 초안을 만들 때 한 번 계산해 저장합니다.

### 18. 초안 고치기 `PATCH /api/admin/contracts/{contract_id}/lines`

```json
{ "lines": [
    { "item_code": "151", "kind_code": "00", "unit_price": 3950 },
    { "item_code": "152", "kind_code": "01", "remove": true },
    { "item_code": "411", "kind_code": "05", "add": true } ] }
```

- 초안에만 쓸 수 있습니다. 확정된 계약이면 409입니다.
- `remove: true`인 줄은 지웁니다. 초안은 아직 주문에 쓰이지 않아 기록을 남길 필요가 없습니다.
- `add: true`는 초안에 없는 품종을 넣습니다 (2026-12-02). 실수로 뺀 품종을 되돌리거나 43번 후보에서 고른 품종을 넣을 때 씁니다. `valid_from`은 계약 시작일이고, 추천 근거는 20번 품종 추가와 같은 방법으로 오늘 기준으로 계산합니다. `unit_price`를 비우면 추천가를 씁니다.
  - 판매 가능하지 않거나 경락가가 없으면 400 `NOT_IN_CONTRACT`, 이미 초안에 있는 품종이면 400 `DUPLICATE_ITEM`입니다.
- `unit_price`는 0보다 커야 합니다. 추천가보다 낮아도 막지 않습니다. admin이 정하는 값이기 때문입니다.

### 19. 계약 확정 `POST /api/admin/contracts/{contract_id}/confirm`

- `status`를 `확정`으로 바꾸고 `confirmed_by`(토큰 `sub`의 account\_id)·`confirmed_at`을 채웁니다.
- 이미 확정한 계약이면 200과 지금 상태를 돌려주고 확정 정보는 바꾸지 않습니다. 줄이 하나도 없거나 거래처가 사용 중지면 400입니다.
- 응답은 17번과 같은 형식입니다.

### 20. 기간 중 수정·판매 중단 `POST /api/admin/contracts/{contract_id}/changes`

```json
// 가격 바꾸기
{ "item_code": "151", "kind_code": "00", "unit_price": 4400, "reason": "시세 상승 반영" }
// 판매 중단
{ "item_code": "152", "kind_code": "01", "is_active": 0, "reason": "출하 종료" }
// 판매 재개 (중단한 품종, unit_price를 비우면 오늘 추천가)
{ "item_code": "152", "kind_code": "01", "reason": "출하 재개" }
```

- 확정 계약에만 쓸 수 있고, 오늘이 계약 기간 안이어야 합니다. 아니면 409입니다.
- `valid_from = 오늘`인 새 줄을 더합니다. 다른 칸(`recent_price`\~`suggested_price`, `volatile`)은 직전 줄에서 복사하고, `changed_by`는 토큰 `sub`의 account\_id입니다.
- 판매 중단 줄도 `unit_price`는 직전 값을 복사합니다 (NOT NULL, CHECK 때문).
- 같은 품종에 오늘 날짜 줄이 이미 있으면 그 줄을 고칩니다 (PK가 같아서).
- 계약에 없는 품종이면 추가합니다. 이때는 서버가 오늘 기준으로 추천가를 계산하고, `unit_price`를 비우면 추천가를 씁니다.
- **판단 기준은 "오늘 이 계약에서 판매 중인가" 하나입니다 (2026-12-02, 20·21·43번 공통).** 등록한 적이 있는지는 보지 않습니다.
  - 판매 중: 가격 변경 또는 중단. 가격 변경에는 `unit_price`가 필요합니다 (없으면 400 `BAD_REQUEST`).
  - 판매 중단: 중단이 아닌 요청이면 **재개**합니다. `valid_from = 오늘`, `is_active = 1`인 새 줄을 더하고, 추천 근거(`recent_price`\~`suggested_price`, `volatile`)는 오늘 기준으로 다시 계산합니다. 그사이 시세가 바뀌었을 수 있어서 중단 전 값을 복사하지 않습니다. `unit_price`를 비우면 추천가를 씁니다. 같은 날 중단했다가 재개하면 그날 줄을 덮어씁니다.
  - 계약에 없음: 추가.
  - 추가·재개는 43번과 같은 판매 가능 검사를 합니다. 판매 가능하지 않거나 경락가가 없으면 400 `NOT_IN_CONTRACT`입니다.
- 가격과 `is_active: 0`을 같이 보내면 400 `BAD_REQUEST`, 계약에 없는 품종을 중단하면 400 `NOT_IN_CONTRACT`, 오늘보다 뒤에 적용되는 줄만 있는 품종이면 409 `CONTRACT_STATE`입니다.
- `reason`은 필수입니다. 이미 접수된 주문은 접수 때 가격 그대로입니다.

### 21. 모든 계약에 품종 추가 `POST /api/admin/contracts/current/items`

```json
// 요청
{ "item_code": "411", "kind_code": "05", "reason": "출하 시작" }

// 응답 201
{ "added": [ { "contract_id": "CT-20261019-CL001", "unit_price": 5390, "resumed": false },
             { "contract_id": "CT-20261019-CL002", "unit_price": 5180, "resumed": true } ],
  "skipped": [ { "contract_id": "CT-20261019-CL003", "reason": "이미 판매 중" } ] }
```

- 오늘 유효한 확정 계약 전부(사용 중인 거래처)에 20번의 '품종 추가'·'재개'를 한 번에 합니다. 계약가는 거래처별 추천가입니다.
- 계약마다 20번과 같은 기준으로 판단합니다 (2026-12-02): 오늘 **판매 중인 계약만** 건너뛰고 `skipped`에 이유와 함께 넣습니다. 중단된 계약은 재개(`resumed: true`), 없는 계약은 추가(`resumed: false`)합니다.
- 품종이 판매 가능하지 않거나 경락가가 없으면 400 `NOT_IN_CONTRACT`입니다. 한 트랜잭션이라 한 계약이라도 실패하면 모두 되돌립니다.
- 이미 만들어 둔 다음 기간 초안에는 넣지 않습니다. 필요하면 18번 `add`로 넣습니다.

### 42. 경락가 이력 `GET /api/admin/products/{item_code}/{kind_code}/prices?from=2026-10-01&to=2026-10-30`

```json
{ "item_code": "151", "kind_code": "00", "market": "가락도매",
  "p7": 3230, "p3": 3000,
  "prices": [ { "price_date": "2026-10-29", "price": 3000 },
              { "price_date": "2026-10-30", "price": 3000 } ] }
```

- 계약 화면에서 추천가 근거(P7)와 시세 이탈 근거(최근 3일 평균)를 그래프로 보여 줄 때 씁니다.
- `to`는 오늘보다 늦게 줄 수 없습니다. 늦으면 오늘로 자릅니다.
- `p7`은 7일 안에 가격이 없으면 가장 최근 경락가, `p3`는 3일 안에 없으면 `null`입니다.

### 43. 계약 추가 후보 `GET /api/admin/contracts/{contract_id}/candidates`

```json
[ { "item_code": "411", "kind_code": "05", "item_name": "사과", "kind_name": "부사",
    "recent_price": 4000, "pred_price": 4100, "buffer_rate": 0.08,
    "suggested_price": 5390, "volatile": 0, "stopped": false } ]
```

- 오늘 판매 가능한 품종(소비기한 안 재고가 있거나 최근 7일 안에 경락가가 있음. 7일 넘게 가격이 없고 재고도 없는 품종은 빠짐, ERD v2.3) 중 이 계약에 판매 중인 줄이 없는 품종입니다. 판매 중단한 품종도 들어가고 `stopped: true`로 표시합니다 (화면에서 '재개'로 보여 줌).
- 추천가는 이 계약 거래처의 수익률로 계산합니다.
- 고른 품종을 넣는 곳 (2026-12-02): 초안이면 18번 `add`, 기간 안 확정 계약이면 20번(한 계약)이나 21번(모든 계약)입니다. 확정했지만 기간 밖인 계약은 넣을 곳이 없어 409 `CONTRACT_STATE`입니다.
- 경락가가 한 번도 없는 품종은 추천가를 만들 수 없어 넣지 않습니다.

## 주문·출고

주문은 접수 때 계약가를 복사해 금액을 고정하고, 재고는 출고할 때만 줄입니다. '소비기한 안'은 `expire_date >= 오늘`입니다.

### 4. 주문하기 `POST /api/user/orders`

```json
// 요청
{ "lines": [ { "item_code": "151", "kind_code": "00", "qty": 120 },
             { "item_code": "152", "kind_code": "01", "qty": 80 } ] }

// 응답 201
{ "order_id": "ORD-20261030-0001", "contract_id": "CT-20261019-CL001",
  "order_date": "2026-10-30", "status": "접수", "total_amount": 682400,
  "lines": [
    { "line_no": 1, "item_code": "151", "kind_code": "00", "item_name": "고구마", "kind_name": "밤",
      "qty": 120, "unit_price": 4120, "amount": 494400 },
    { "line_no": 2, "item_code": "152", "kind_code": "01", "item_name": "감자", "kind_name": "수미(노지)",
      "qty": 80, "unit_price": 2350, "amount": 188000 } ] }
```

서버가 확인하는 순서입니다. 하나라도 걸리면 주문은 만들지 않습니다.

1. 오늘 유효한 확정 계약이 없으면 400 `"확정된 계약이 없어 주문할 수 없습니다"`.
2. 품종이 계약에 없거나 오늘 줄이 `is_active = 0`이면 400. 메시지에 품종명을 넣습니다.
3. `qty`는 1 이상 정수. 같은 품종이 두 번 있으면 400.

- `unit_price`는 그 품종의 오늘 계약가, `contract_id`는 그 계약입니다. 주문일은 기준 날짜입니다.
- 재고보다 많아도 접수합니다. 예전 `after_stock: true` 필드는 뺐습니다. 거래처에는 재고를 알리지 않습니다 (2026-11-30).
- 주문 번호는 `ORD-주문일-그날 순번 4자리`입니다.

### 5·6. 내 주문 목록·상세

`GET /api/user/orders?from=2026-10-01&to=2026-10-30&status=접수`

```json
[ { "order_id": "ORD-20261030-0001", "order_date": "2026-10-30", "status": "출고",
    "shipped_date": "2026-10-30", "total_amount": 682400, "line_count": 2 } ]
```

- 값을 비우면 걸러내지 않습니다. 주문일 늦은 순입니다.
- 상세 `GET /api/user/orders/{order_id}`는 4번 응답과 같은 형식에 `shipped_date`를 더합니다.
- 다른 거래처의 주문 번호면 404입니다 (REQ-45).

### 7. 주문서 PDF `GET /api/user/orders/{order_id}/pdf`

- 응답은 `application/pdf`, 파일 이름은 `주문번호.pdf`입니다.
- 담는 것: 주문 번호, 거래처명, 주문일, 품종·수량(kg)·계약가·금액, 총금액, 상태.
- 취소된 주문은 409, 다른 거래처 주문은 404입니다.

### 8·25. 주문 취소

- user는 `/api/user/orders/{order_id}/cancel`, admin은 `/api/admin/orders/{order_id}/cancel`을 씁니다. 하는 일은 같습니다.
- `접수`일 때만 취소됩니다. 출고된 주문은 409, 이미 취소된 주문은 200(그대로)입니다.
- 응답: `{ "order_id": "ORD-20261030-0002", "status": "취소" }`

### 46·47. 내 계약 목록·상세 (2026-12-04)

`GET /api/user/contracts` · `GET /api/user/contracts/{contract_id}`

```json
// 46
[ { "contract_id": "CT-20261130-CL001", "start_date": "2026-11-30", "end_date": "2026-12-13",
    "state": "진행 중", "item_count": 102 } ]
// 47
{ "contract_id": "CT-20261130-CL001", "client_name": "거래처A", "start_date": "2026-11-30",
  "end_date": "2026-12-13", "state": "진행 중", "as_of": "2026-12-10",
  "items": [ { "item_code": "151", "kind_code": "00", "item_name": "고구마", "kind_name": "밤",
               "category": "서류", "unit_price": 4200, "is_active": 1,
               "history": [ { "valid_from": "2026-11-30", "unit_price": 3890, "is_active": 1 },
                            { "valid_from": "2026-12-03", "unit_price": 4200, "is_active": 1 } ] } ] }
```

- 확정한 계약만 보여 줍니다 (초안·다른 거래처 계약은 404). 목록은 시작일이 늦은 것부터입니다.
- `state`: 오늘이 기간 안이면 `진행 중`, 지났으면 `종료`, 시작 전이면 `예정`.
- `as_of`(계약가 기준일): 진행 중이면 오늘, 끝난 계약은 끝난 날, 예정이면 시작일. 품종마다 `valid_from <= as_of`인 줄 중 가장 늦은 줄이 `unit_price`·`is_active`이고, `history`는 그 품종의 줄 전체(오름차순)입니다. 판매 중단한 품종도 `is_active: 0`으로 들어갑니다.
- 원가·예측가·완충분·추천가·사유 같은 내부 값은 주지 않습니다. `item_count`는 줄이 있는 품종 수입니다(중단 포함).
- 시연 데이터의 지난 계약은 머리만 있고 줄이 없어 `items`가 빈 목록입니다.

### 48. 주문서 여러 건 PDF (2026-12-04)

`GET /api/user/order-pdfs?ids=ORD-20261210-0002,ORD-20261209-0002`

- 고른 주문서를 한 PDF로 묶습니다. 주문마다 새 쪽이고, 7번 한 건 PDF와 같은 모양입니다. 순서는 `ids` 순서(중복은 한 번).
- 최대 50건, 비었거나 넘으면 422 `VALIDATION_ERROR`. 하나라도 다른 거래처 주문이면 404, 취소된 주문이 있으면 409 `ORDER_STATE`(번호를 알려 줌).
- `/api/user/orders/{order_id}`와 겹치지 않게 `orders` 밖에 둡니다.

### 49. 계약서 PDF (2026-12-04)

`GET /api/user/contracts/{contract_id}/pdf`

- 47번 내용을 PDF로: 계약 번호·거래처·기간·상태·계약가 기준일, 품종별(분류·품종·계약가·비고) 표. 비고에는 판매 중단과 기간 중 변경(`12-03 4,200원`)을 적습니다.
- 7번과 같이 reportlab과 한글 글꼴(기본 `C:\Windows\Fonts\malgun.ttf`, `ORDER_PDF_FONT`로 바꿈)이 필요합니다. 없으면 503 `PDF_UNAVAILABLE`·`PDF_FONT_UNAVAILABLE`.

### 50. 품종별 구매 통계 (2026-12-05)

`GET /api/user/order-stats?from=2026-11-13&to=2026-12-10`

```json
{ "from_date": "2026-11-13", "to_date": "2026-12-10", "order_count": 25, "total_amount": 31574030,
  "items": [ { "item_code": "414", "kind_code": "07", "item_name": "포도", "kind_name": "수입", "category": "과일",
               "order_count": 5, "total_qty": 484, "total_amount": 5889800, "last_date": "2026-12-07", "last_qty": 125 } ],
  "months": [ { "month": "2026-11", "amount": 17765010 }, { "month": "2026-12", "amount": 13809020 } ] }
```

- 내 주문 중 취소를 뺀 것만 셉니다. `items`는 금액 큰 순, `months`는 주문이 있는 달만.
- `from`·`to` 둘 다 필요합니다. `from > to` 또는 366일을 넘으면 400 `BAD_REQUEST`.
- 주문하기 화면의 '자주 주문하는 품종'·'지난번 수량'도 이 API(최근 28일)로 계산합니다.

### 51~53. 품종 추가 요청 (user, 2026-12-05)

- 51 `GET /api/user/requestable-items`: 판매 가능 품종 중 내 진행 중 계약에서 판매 중이 아닌 품종. `requested: true`면 처리 전 요청이 이미 있습니다. 가격은 주지 않습니다.
- 52 `GET /api/user/item-requests`: 내 요청, 처리 전(`요청`) 먼저 그다음 최근 것부터 (최대 200건).
- 53 `POST /api/user/item-requests` `{ "item_code": "151", "kind_code": "00", "memo": "주 2회 10kg" }` → 201, 52번 한 줄 모양.
  - 51번 목록에 없는 품종이면 400 `NOT_REQUESTABLE`, 같은 품종의 처리 전 요청이 있으면 409 `DUPLICATE_REQUEST`. `memo`는 200자까지, 생략 가능.

```json
{ "request_id": 1, "client_id": "CL-001", "client_name": "거래처A", "item_code": "151", "kind_code": "00",
  "item_name": "고구마", "kind_name": "밤", "category": "서류", "memo": "주 2회 10kg", "status": "요청",
  "requested_at": "2026-12-05T14:03:11", "handled_at": null, "reply": null }
```

### 54. 품종 추가 요청 목록·처리 (admin, 2026-12-05)

- `GET /api/admin/item-requests?status=요청`: 모든 거래처 요청 (52번 모양). `status`를 비우면 전체.
- `POST /api/admin/item-requests/{request_id}/decision` `{ "action": "반영", "reply": "추가했습니다" }`
  - `반영`: 같은 트랜잭션에서 그 거래처의 진행 중 계약에 20번 추가·재개와 같은 계산(오늘 추천가)으로 넣습니다. 사유는 `거래처 요청 #번호`. 이미 판매 중이면 계약은 그대로 두고 상태만 바꿉니다. 다음 계약 초안에는 넣지 않습니다.
  - `거절`: 상태와 답만 남깁니다.
  - 이미 처리한 요청은 409 `ALREADY_HANDLED`, 진행 중 계약이 없으면 409 `NO_CURRENT_CONTRACT`, 예약된 변경이 있는 품종은 409 `FUTURE_ITEM`, 추천가를 못 내는 품종은 400 `NOT_IN_CONTRACT`.

### 22·23. 전체 주문 목록·상세 (admin)

`GET /api/admin/orders?from=&to=&client_id=CL-001&status=접수`

- 5번 목록 형식에 `client_id`, `client_name`, `short`를 더합니다.
- `short: true`는 접수 주문 중 어느 줄의 수량이 그 품종의 소비기한 안 재고보다 많다는 뜻입니다 (REQ-17).

`GET /api/admin/orders/{order_id}`은 줄마다 재고를 붙여 줍니다.

```json
{ "order_id": "ORD-20261030-0002", "client_id": "CL-001", "client_name": "거래처A",
  "order_date": "2026-10-30", "status": "접수", "total_amount": 470000,
  "lines": [
    { "line_no": 1, "item_code": "152", "kind_code": "01", "item_name": "감자", "kind_name": "수미(노지)",
      "qty": 200, "unit_price": 2350, "amount": 470000,
      "stock_qty": 120, "short": true, "short_qty": 80,
      "picks": [ { "lot_id": "LOT-20261030-000002", "expire_date": "2026-11-05", "qty": 120 } ] } ] }
```

- `short: true`인 줄은 재고가 모자랍니다. 경매에서 사서 입고 등록하면 그날 바로 출고할 수 있습니다 (입고 소요일 없음, 2026-11-30).
- `picks`는 지금 출고하면 줄일 입고 건 미리보기입니다. 24번 출고와 같은 순서(소비기한 빠른 순)로 계산하고 저장하지 않습니다. `short_qty` = 모자라는 양입니다 (REQ-16, 17).

### 24. 출고 `POST /api/admin/orders/{order_id}/ship`

```json
{ "order_id": "ORD-20261030-0001", "status": "출고", "shipped_date": "2026-10-30",
  "picked": [ { "item_code": "151", "kind_code": "00", "lot_id": "LOT-20261030-000001", "qty": 120 },
              { "item_code": "152", "kind_code": "01", "lot_id": "LOT-20261030-000002", "qty": 80 } ] }
```

- `접수`일 때만 됩니다. 취소된 주문은 409, 이미 출고된 주문은 200(재고를 다시 줄이지 않음)입니다. 계약 마지막 날 접수한 주문은 다음 날에도 접수 때 가격으로 출고합니다.
- 한 줄이라도 소비기한 안 재고가 모자라면 409이고, 아무것도 바꾸지 않습니다. 나눠 출고하지 않습니다.
- 선입선출 (REQ-23): 품종마다 소비기한이 가장 이른 입고 건부터 `current_qty`를 줄입니다. `picked`는 줄인 내역입니다.
- 같은 트랜잭션에서 오늘 `daily_sales`의 `sold_qty`·`sales_amount`를 더하고 `end_stock_qty`를 줄입니다.

## 입고·재고·집계

재고는 입고 건(`inventory_lot`)의 합입니다. '재고'는 `auction_date <= 오늘`이고 소비기한 안인 입고 건의 `current_qty` 합계입니다.

### 26. 입고 등록 `POST /api/admin/lots/upload`

`multipart/form-data`로 `file`(CSV, UTF-8) 하나를 보냅니다. 같은 줄 확인 뒤 다시 보낼 때는 `POST /api/admin/lots/upload?confirm=true`입니다.

```csv
item_code,kind_code,auction_date,in_qty,in_price
151,00,2026-10-30,900,3000
152,01,2026-10-30,1300,1800
```

```json
// 응답 201
{ "saved": 2, "lot_ids": ["LOT-20261030-000001", "LOT-20261030-000002"] }

// 응답 400: 한 줄이라도 틀리면 파일 전체를 저장하지 않음
{ "detail": { "code": "CSV_INVALID", "message": "CSV에 오류가 있습니다",
              "errors": [ { "row": 3, "message": "없는 품종 코드 (999/00)" } ] } }

// 응답 409: 이미 입고된 건과 같은 줄이 있음 (confirm=true 가 없을 때만). 아무것도 저장하지 않음
{ "detail": { "code": "LOT_DUPLICATE", "message": "이미 입고된 것과 같은 줄이 있습니다",
              "duplicates": [ { "row": 2, "lot_id": "LOT-20261030-000001" } ] } }
```

- 서버가 채우는 값 (REQ-19):
  - `expire_date` = `auction_date` + 품종의 `shelf_days` (경매 당일 입고라 입고일 칸은 따로 두지 않음)
  - `total_amount` = `in_qty` × `in_price`
  - `current_qty` = `in_qty`
- 같은 품종도 줄마다 입고 건을 따로 만듭니다 (REQ-20). 파일 안에 똑같은 줄이 여러 개여도 막지 않습니다. 경매는 출하자별로 따로 사서, 같은 날 같은 양·같은 값 낙찰이 실제로 생깁니다.
- 같은 낙찰 확인 (2026-12-02): 품종·경매일·입고량·낙찰가 네 값이 모두 같은 입고 건이 이미 있으면, 같은 파일을 또 올렸을 수 있으므로 409 `LOT_DUPLICATE`로 그 줄 번호와 기존 `lot_id`를 돌려줍니다. 화면은 "그래도 올릴까요?"를 묻고, 사용자가 올리기를 고르면 `confirm=true`로 다시 보내 저장합니다. 400 검사를 먼저 하고, 400 오류가 없을 때만 이 확인을 합니다. DB UNIQUE는 두지 않습니다(진짜 같은 낙찰도 넣을 수 있어야 해서). 경매 번호 열을 받으면 더 정확하지만 CSV·ERD가 바뀌어 하지 않습니다.
- 검사: 품종이 `product`에 있음, `in_qty`·`in_price`는 1 이상 정수, 날짜 형식, 경매일은 오늘 이전. 나중에 소비기한 일수를 바꿔도 이미 저장한 입고 건 날짜는 바꾸지 않습니다.

### 27·28. 입고 건 목록·소비기한 고치기

`GET /api/admin/lots?item_code=151&kind_code=00&from=2026-10-01&to=2026-10-30&remaining=true`

```json
[ { "lot_id": "LOT-20261030-000001", "item_code": "151", "kind_code": "00",
    "item_name": "고구마", "kind_name": "밤", "auction_date": "2026-10-30",
    "expire_date": "2026-11-20", "in_qty": 900, "in_price": 3000,
    "current_qty": 780, "discarded_qty": 0, "discarded_date": null } ]
```

- `from`·`to`는 경매일(입고일) 기준이고, `remaining=true`면 `current_qty > 0`인 건만입니다.
- `discarded=true`면 폐기된 건(`discarded_qty > 0`)만 주고, `from`·`to`는 **폐기일** 기준, 정렬은 폐기일 최근부터입니다. 재고·입고 화면 '폐기 내역' 탭이 씁니다 (2026-12-08). 손실 = `discarded_qty × in_price` (대시보드 이번 달 폐기 손실과 같은 계산).
- `PATCH /api/admin/lots/{lot_id}`은 `{ "expire_date": "2026-11-18" }`만 받습니다. `auction_date`보다 앞이거나 이미 폐기한 건이면 400입니다.

### 29. 품종별 재고 `GET /api/admin/inventory?category=서류&q=고구마`

```json
[ { "item_code": "151", "kind_code": "00", "item_name": "고구마", "kind_name": "밤",
    "category": "서류", "stock_qty": 780, "pending_qty": 120, "available_qty": 660, "expiring_qty": 0,
    "lot_count": 1, "nearest_expire": "2026-11-20" } ]
```

- `pending_qty` = 출고 전(`접수`) 주문 수량 합계, `available_qty` = `stock_qty` − `pending_qty`. 0보다 작으면 0으로 보냅니다.
- `expiring_qty` = 소비기한이 2일★ 안에 끝나는 입고 건의 남은 양 합계입니다 (화면의 '임박' 열, REQ-29).
- 재고가 없는 품종도 0으로 넣습니다.

### 30. 소비기한별 재고 `GET /api/admin/inventory/{item_code}/{kind_code}`

```json
[ { "lot_id": "LOT-20261030-000001", "auction_date": "2026-10-30", "in_qty": 900, "expire_date": "2026-11-20",
    "days_left": 21, "current_qty": 780, "in_price": 3000 } ]
```

소비기한 안이고 남은 양이 있는 건만, 소비기한 이른 순입니다. `days_left` = `expire_date` − 오늘. in\_qty(처음 입고량)와 current\_qty(잔량)를 같이 주므로 화면에 입고일·입고량·잔량을 함께 보여 줄 수 있습니다.

### 31\~33. 집계

세 API 모두 `from`·`to`(필수)와 `category`(선택)를 받고, 품종별 행과 `total`을 돌려줍니다.

| API | 품종별 값 | 계산 |
| --- | --- | --- |
| 31 판매·폐기 | `sold_qty`, `sales_amount`, `discarded_qty`, `in_qty`, `discard_rate` | 판매·폐기는 `daily_sales` 합계, 입고량은 기간 안 입고일의 `in_qty` 합계. 폐기율 = 폐기량 ÷ 입고량 |
| 32 폐기 손실 (선택) | `discarded_qty`, `loss_amount` | `discarded_date`가 기간 안인 입고 건의 `discarded_qty × in_price` 합계 |
| 33 계약 수익성 (선택) | `avg_contract_price`, `avg_in_price`, `margin_rate` | 평균 계약가 = 출고 금액 ÷ 출고량, 평균 입고가 = 입고 금액 ÷ 입고량, 수익률 = (계약가 − 입고가) ÷ 입고가. `client_id`로 거래처만 볼 수 있음 |

입고량이나 출고량이 0이면 비율은 `null`입니다.

### 34. 과거 주문 기록 등록 `POST /api/admin/order-history/upload`

```csv
client_id,order_date,item_code,kind_code,qty,unit_price
CL-001,2024-03-04,151,00,110,3900
```

- 같은 거래처·주문일의 줄을 주문 하나로 묶고, `출고` 상태(`shipped_date` = 주문일)로 저장합니다.
- 재고(입고 건)와 `daily_sales`는 바꾸지 않습니다 (REQ-28). 가상 데이터 기간의 `daily_sales`는 `일별_판매폐기.csv`로 따로 적재합니다 (ERD 11절, 12-01 정함).
- 그 날짜에 그 거래처의 확정 계약이 있어야 합니다. `contract_id`가 NOT NULL이기 때문입니다 (맨 아래 '정해야 할 것' 3).
- 오류 처리는 26번과 같습니다.

## 알림·예측·추천·대시보드

예측값은 머신러닝 담당이 미리 계산해 `sales_forecast`·`price_forecast`에 넣어 둡니다 (REQ-40). API는 읽기만 하고, 알림·추천은 조회할 때 오늘 기준으로 계산합니다.

- 오늘 `base_date`의 예측이 없으면 오늘 전 가장 늦은 `base_date`의 값을 씁니다. 응답의 `base_date`로 어느 날 예측인지 알려 줍니다. 예측이 하나도 없으면 base\_date는 null, 목록은 비워서 주고 0으로 채우지 않습니다.

### 35. 알림 목록 `GET /api/admin/alerts?type=price`

`type`을 비우면 다섯 종류를 모두 돌려줍니다. 읽음 상태는 두지 않습니다 (2026-11-30): 알림은 부를 때마다 계산하므로 원인이 풀리면(폐기·입고·출고) 목록에서 빠지고, 시세 이탈만 36번으로 확인합니다.

| type | 언제 뜨나 | 주는 값 | REQ |
| --- | --- | --- | --- |
| `expiry` | 소비기한까지 0\~2일★ 남고 남은 양이 있는 입고 건 | `lot_id`, 품종, `expire_date`, `days_left`, `current_qty` | 29 |
| `stock` | 출고 전 주문 > 소비기한 안 재고 (경매에서 사야 함). need\_qty = 모자라는 양 | 품종, `available_qty`, `need_qty` | 30 |
| `price` | 유효 계약 줄에서 최근 3일 평균 경락가 × (1 + 최소 수익률) > 계약가, 아직 확인 안 함 | 계약 번호, 거래처명, 품종, `valid_from`, `unit_price`, `recent3_price`, `margin_now` | 31 |
| `contract` | 확정하지 않은 초안 계약 | 계약 번호, 거래처명, `start_date` | 14 |
| forecast | 주문 기록이 28일★보다 적어 판매량 예측·발주 추천에서 빠진 거래처 | client\_id, 거래처명, record\_days | 34 |

```json
[ { "type": "price", "contract_id": "CT-20261019-CL002", "client_name": "거래처B",
    "item_code": "151", "kind_code": "00", "item_name": "고구마", "kind_name": "밤",
    "valid_from": "2026-10-19", "unit_price": 3800, "recent3_price": 3600, "margin_now": 0.0556 } ]
```

- `margin_now` = 계약가 ÷ 최근 3일 평균 − 1입니다. 예시는 지금 시세로 사면 수익률이 5.6%라는 뜻입니다.
- 최근 3일 평균은 오늘까지 3일(달력) 안에 있는 경락가 평균입니다. 그 안에 가격이 없으면 알림을 띄우지 않습니다.
- `stock`은 이미 받은 주문만 보고, 앞으로 팔릴 양은 39번 발주 추천에서 다룹니다. forecast 알림은 그 거래처 기록이 28일★이 되면 사라집니다.

### 36. 시세 이탈 알림 확인 `POST /api/admin/alerts/price/confirm`

```json
{ "contract_id": "CT-20261019-CL002", "item_code": "151", "kind_code": "00", "valid_from": "2026-10-19" }
```

- 확인한 계약 줄은 다시 띄우지 않습니다. admin이 가격을 고치면 `valid_from`이 다른 새 줄이 생기므로, 그 줄은 다시 알림 대상이 됩니다.
- 확인 기록은 ERD v2.3의 price\_alert\_check에 넣습니다. 같은 줄을 다시 확인해도 204이고 바꾸지 않습니다. admin이 계약가를 바꾸면 새 줄이 생겨서, 새 가격도 위험하면 알림이 다시 뜹니다.
- 응답 204. 같은 줄을 다시 확인해도 오류를 내지 않습니다.

### 37. 판매량 예측 `GET /api/admin/forecasts/sales?client_id=CL-001&item_code=151&kind_code=00`

```json
{ "base_date": "2026-10-30",
  "unpredictable_clients": [ { "client_id": "CL-003", "name": "거래처C", "record_days": 4 } ],
  "rows": [ { "client_id": "CL-001", "item_code": "151", "kind_code": "00",
              "target_date": "2026-10-31", "pred_qty": 118.5 } ] }
```

- 값을 비우면 모든 거래처·품종입니다. `group=item`이면 거래처를 합쳐 품종·날짜별 합계를 돌려줍니다 (REQ-32).
- 예측 불가 (REQ-34): 첫 출고 주문일부터 어제까지가 28일★보다 짧은 거래처입니다. `rows`에는 넣지 않습니다.

### 38. 도매가 예측 `GET /api/admin/forecasts/prices?category=서류`

```json
{ "base_date": "2026-10-30",
  "rows": [ { "item_code": "151", "kind_code": "00", "item_name": "고구마", "kind_name": "밤",
              "today_price": 3000, "pred_price": 3100, "change_rate": 0.0333,
              "use_model": 1, "volatile": 0 } ] }
```

- `today_price`는 오늘 또는 그 전 가장 최근 경락가, `change_rate` = `pred_price` ÷ `today_price` − 1입니다 (REQ-33).

### 39. 발주량 추천 `GET /api/admin/recommendations?category=서류`

```json
{ "base_date": "2026-10-30", "cover_days": 1, "safety_rate": 0.05,
  "excluded_clients": [ "CL-003" ],
  "rows": [ { "item_code": "152", "kind_code": "01", "item_name": "감자", "kind_name": "수미(노지)",
              "pred_qty": 260, "available_qty": 140, "safety_qty": 13, "recommend_qty": 133 } ] }
```

- `recommend_qty` = 앞으로 `cover_days`일 예측 판매량 합 + `safety_qty` − `available_qty`. 0보다 작으면 0입니다 (REQ-35). 경매 당일 입고라 입고 소요일은 없습니다 (2026-11-30).
- 여기서 `available_qty` = 소비기한 안 재고 − 출고 전 주문 − MAX(0, 소비기한이 오늘까지인 양 − 출고 전 주문)입니다. 출고는 소비기한이 빠른 로트부터 하므로 출고 전 주문이 임박 로트를 먼저 가져가고, 남는 임박 양만 뺍니다(두 번 빼지 않게). 29번과 달리 음수도 그대로 씁니다. 재고보다 많이 받은 주문까지 사게 하려는 것입니다.
- `pred_qty`, `available_qty`, `safety_qty`, `excluded_clients`가 추천 근거입니다 (REQ-36, 선택). 화면에서 숨기거나 보여 주기만 하면 됩니다.
- `cover_days`(다음 구매까지 일수) 1일★은 제안입니다. `safety_qty` = 예측 판매량 합 × `safety_rate`(5%, 2026-11-30 확정), kg 올림입니다. 판매량 모델이 테스트 구간에서 2.1% 적게 예측해(Bias −2.1%) 그만큼 메우고 조금 여유를 둔 값입니다.

### 40. 대시보드 `GET /api/admin/dashboard?from=2026-08-01&to=2026-10-30&unit=week&group=category`

```json
{ "summary": { "yesterday_sales": 3482000, "yesterday_ship_count": 18, "month_discard_loss": 412300,
               "month_discard_lots": 23, "pending_orders": 12, "short_orders": 2, "expiring_lots": 7 },
  "sales": [ { "period": "2026-10-26", "key": "서류", "sold_qty": 1840, "sales_amount": 6210000 } ],
  "clients": [ { "client_id": "CL-001", "name": "거래처A", "sales_amount": 48200000 } ] }

// group=client 일 때 sales 줄
{ "period": "2026-10-26", "key": "CL-001", "name": "거래처A", "sold_qty": 920, "sales_amount": 3105000 }
```

- `unit`은 `week` 또는 `month`입니다. `period`는 그 주의 월요일 또는 그 달의 1일입니다.
- `group`은 `category`(분류), `item`(품종), `client`(거래처)입니다. `item`이면 `key`가 `"151-00"` 형식이고 품종명을 함께 줍니다. `client`이면 `key`가 `"CL-001"`이고 `name`(거래처 이름)을 함께 줍니다 (2026-12-02).
- `client_id`(선택, 2026-12-02)를 주면 그 거래처 주문만 합칩니다. 예: `group=category&client_id=CL-001`은 거래처A의 분류별 흐름입니다. 없는 거래처면 404 `NOT_FOUND`입니다.
- 계산 원천: `group=client`이거나 `client_id`가 있으면 `daily_sales`에 거래처 열이 없어서, 출고 주문(`customer_order.status = '출고'`)의 `order_line`을 `shipped_date` 기준으로 합칩니다. 그 밖에는 지금처럼 `daily_sales`입니다. `daily_sales`도 그날 출고된 줄 합계라 전체 합은 같습니다.
- 판매가 없는 기간·거래처는 행을 만들지 않습니다. 주문이 없는 거래처(예: 새 거래처 C)는 `sales`에 나오지 않고, 화면은 받은 `key`만 선으로 그립니다.
- `clients`는 같은 기간 출고 주문 금액 합계입니다 (REQ-37). `group`·`client_id`와 상관없이 늘 모든 거래처를 줍니다.
- `summary`는 화면 위 카드 4개 값이고, `from`·`to`와 상관없이 기준 날짜로 계산합니다: 어제 출고 매출·건수, 이번 달 폐기 손실·건수, 접수 주문 수와 그중 재고가 모자란 주문 수, 소비기한 2일★ 안 입고 건 수 (REQ-26, 29, 30).

## API가 아닌 정기 작업

화면에서 부르지 않고, 서버와 따로 예약 실행합니다. 공공 API가 느리거나 죽어도 주문 화면에는 영향이 없습니다.

| 작업 | 주기 | 하는 일 | 담당 |
| --- | --- | --- | --- |
| 경락가 수집 (REQ-47) | 매일 | `data/수집/가격_갱신.py`. 마지막 날의 7일 전\~오늘을 다시 받아 `auction_price`에 덮어씁니다. 원본은 파일로 보관하고 결과는 로그에 남깁니다 | 이원효★ (제안) |
| 예측 넣기 (REQ-40) | 매일, 수집 뒤 | 판매량·도매가 예측을 그날 기준으로 계산해 `sales_forecast`·`price_forecast`에 넣습니다. 알림은 저장하지 않고 조회할 때 계산합니다 | 고대윤 |
| 도매가 모델 재학습 | 6개월마다 | 다시 학습하고 품종별 `buffer_rate`·`use_model`·`volatile`을 다시 계산합니다. `model_version`이 바뀝니다 | 고대윤 |

시연은 기준 날짜(10-30) 뒤의 데이터를 읽지 않으므로, 수집이 매일 돌아도 시연 결과는 바뀌지 않습니다. 실제 운영에서는 기준 날짜를 실제 오늘로 둡니다.

## 정해야 할 것

API를 정하다 보니 ERD에 없는 것 1개와 정하지 않은 규칙 7개가 나왔습니다. 1번은 정했고(11-27, ERD v2.3), 2번은 개발 전에 정해야 합니다. 8번은 12-01 RTR 명세로 정했고, 9~11번은 12-01 소수민 전달사항에서 나왔습니다(10·11번은 12-01 제안대로 정함). 12·13번은 12-02에 정했습니다. 나머지는 제안대로 가되 담당자가 확인합니다. 개발 DB는 각자 PC의 MySQL 8에 같은 스키마를 만들기로 정했습니다. 계정 테이블은 하나로 합치기로 정해서(ERD v2.2) 아이디 겹침 문제는 없어졌습니다.

| # | 정할 것 | 제안 | 확인할 사람 |
| --- | --- | --- | --- |
| 1 | 시세 이탈 알림을 "한 번만" 띄우려면 확인 기록을 두어야 하는데, ERD에 테이블이 없음 (36번) | 정함(11-27): ERD v2.3에 `price_alert_check` 추가: PK이자 FK `(contract_id, item_code, kind_code, valid_from)` → `price_contract_line`, `checked_by`(FK → account, ON DELETE SET NULL), `checked_at` | 이원효, 박솔원 |
| 2 | 기준 날짜 API(15번) 담당 | 백엔드 1(소수민 파트). 12-01 소수민 제안: 백엔드 1 안에서 다시 나눠 설정·가격 계약 담당이 15번과 공통 트랜잭션을, 입고·재고 담당이 폐기 처리 서비스를 맡습니다. 계약 초안과 폐기 처리는 같은 트랜잭션에서 잇고, 부르는 방법은 두 담당이 정합니다 | 팀 |
| 3 | 과거 주문 기록(34번)은 `contract_id`가 꼭 있어야 함. 플랫폼 전 기록에는 계약이 없음 | 가상 데이터는 `contract_start`부터 과거 계약을 만들어 MySQL에 직접 적재합니다. API는 확정 계약이 있는 날짜만 받고, 없으면 그 줄을 오류로 돌려줍니다 | 이원효, 소수민 |
| 4 | 발주량 추천의 다음 구매까지 일수(T)와 안전 재고 | T = 1일★(경매는 매일, 입고 소요일은 없앰 2026-11-30), 안전 재고 = 예측 × 5%(판매량 모델 Bias −2.1% 보정 + 여유, 2026-11-30 확정). 박솔원 명세는 입고 소요일 + 1일, 안전 재고 0 | 고대윤 |
| 5 | 예측값을 기준 날짜마다 미리 넣어 둘 범위 | 시연에서 날짜를 넘기므로 2026-10-30\~11-21 매일의 판매량·도매가 예측을 넣습니다. 없는 날은 직전 값을 씁니다 | 고대윤 |
| 6 | `daily_sales` 행을 언제 만드나 (ERD 팀 확인 "빈 날 행"과 같은 문제) | 출고·폐기·입고가 있는 날, 그 품종 행만 만들거나 고칩니다. `end_stock_qty`는 더하고 빼지 않고 그날 남은 양 합계로 다시 계산합니다 (박솔원 명세 방식) | 소수민 |
| 7 | 예측 불가의 "기록 28일★"을 무엇으로 셈지 | 첫 출고 주문일부터 어제까지의 일수. 주문이 있는 날 수로 세면 가끔 주문하는 거래처가 계속 빠집니다 | 고대윤 |
| 8 | 토큰 유효 시간, user 본인의 비밀번호 바꾸기 | 정함(12-01): RTR을 넣습니다. 액세스 토큰 60분, 리프레시 토큰 최대 120분, 로그인 세션 최대 240분 (소수민 RTR 명세, ERD v2.7). 비밀번호는 admin만 바꿉니다 (11-27 정함, REQ-08) | 소수민, 김진욱 |
| 9 | RTR 세부 | CHECK 제약, 폐기 사유 4개, 쿠키·CSRF 값, 새 오류 코드 `CSRF_FAILED`, 비활성 거래처 토큰은 403 `ACCOUNT_INACTIVE` 우선, 보존 7일·하루 한 번 정리(선택)는 소수민 제안대로 적었습니다. 팀 검토 뒤 확정합니다. 프론트 배포 주소가 정해지면 쿠키·CSRF를 다시 확인합니다 | 팀 |
| 10 | 과거 주문 기록(34번)이 `daily_sales`를 바꾸나 | 정함(12-01): 바꾸지 않습니다. 34번은 주문 테이블에만 넣고, 가상 데이터 기간의 `daily_sales`는 `일별_판매폐기.csv`로 따로 적재합니다. ERD 11절도 이렇게 고쳤습니다 | 소수민, 이원효 |
| 11 | 계약 초안을 만드는 날 (REQ-14 vs 15번) | 정함(12-01): 다음 계약 시작 3일★ 전입니다. 11-02 시작이면 10-30(시연 첫날)에 초안을 만듭니다. 예전 REQ-14의 "계약이 끝나기 3일 전"(10-29)은 요구사항 정의서·`가격계약_근거.md`에서 고쳤습니다 | 팀 |
| 12 | 계약 줄 추가 기준이 20·21·43번마다 다름 (12-02 소수민 확인: 43은 '판매 중 아님', 20은 중단 품종 409, 21은 '있으면 건너뜀') | 정함(12-02): "오늘 판매 중인가" 하나로 통일. 중단 품종은 20·21로 재개(추천가 다시 계산), 초안은 18번 `add`로 추가, 20·21·18 추가·재개도 판매 가능 검사. API 20 구현(PR #30)의 재추가 409는 재개로 바꿔야 함 | 소수민 |
| 13 | 대시보드 판매를 거래처별 선그래프로 (40번) | 정함(12-02): `group=client`, `client_id` 추가. 거래처가 걸리면 출고 주문 줄을 `shipped_date`로 합침. 가상 데이터는 `일별_판매폐기.csv` 판매량이 주문 CSV 출고 합과 같아야 두 계산이 맞음. 지금 백엔드(`dashboard.py`)는 `category`·`item`만 받음 | 소수민, 이원효 |

다음 단계: 화면 설계서와 맞춰 보고, 백엔드는 FastAPI `/docs` 자동 문서가 이 표와 같은지 확인합니다 (산출물 가이드 작성 팁).

## 박솔원 명세와 맞춘 결과

`API_명세서_ERD_v2_1.md`(39개 API)를 요구사항 v3.0과 대조했습니다. 그 문서는 ERD v2.1만 보고 썼다고 적혀 있고(요구사항 원문 없음), 그래서 요구사항과 다른 곳이 7군데 있습니다. 추천가 식, 시세 이탈 기준, 발주량 보호 기간(입고 소요일 + 1일)은 우리 것과 같았습니다(우리는 2026-11-30에 입고 소요일을 없애 1일).

| 항목 | 박솔원 명세 | 이 명세 | 결정과 이유 |
| --- | --- | --- | --- |
| 선입선출 순서 | 입고일 → lot\_id 순 | 소비기한 이른 순 | 이 명세. REQ-23이 소비기한 순이고, 소비기한은 REQ-19로 고칠 수 있어 입고일 순과 달라질 수 있음 |
| 재고보다 많은 주문 | 409로 접수를 막음 | 접수만 함. 거래처에는 재고를 알리지 않고 admin이 재고 부족 알림(REQ-17)으로 봄 | 이 명세. REQ-04 |
| 기준 날짜 바꾸기 | API 없음 (내부 일자 전환) | 15번 | 이 명세. REQ-38은 admin이 화면에서 날짜를 정하거나 넘김 |
| 폐기 | admin이 입고 건별로 전량 폐기 | 날짜를 넘길 때 시스템이 폐기 | 이 명세. REQ-24는 \[시스템\] |
| 소비기한 임박 알림 | 3일 | 2일★ | 이 명세. REQ-29 |
| 계약 수익성 | 실제 원가를 null로 둠 (주문-입고 건 연결 없음) | 같은 기간 평균 입고가로 계산 | 이 명세. REQ-27이 그렇게 정의함 |
| 주문 요청 값 | `contract_id`와 `If-Match` 헤더 필수 | 품종·수량만 | 이 명세. 계약은 서버가 찾음 |
| 입고 등록 | 한 건씩 JSON, lot\_id를 밖에서 받음 | CSV 업로드, lot\_id는 서버가 만듦 | 이 명세. REQ-18이 CSV |
| 경로 | `/api/v1/orders`처럼 같은 주소에 역할별 응답 | `/api/user`·`/api/admin` 나눔 | 이 명세. admin 기능을 user가 아예 못 보게 하기로 함 |
| 동시 수정 | 모든 수정에 ETag·`If-Match` 필수 | 품종 잠금만 | 안 받음. admin 한 명이 쓰는 시연이라 화면·서버 일만 늘어남. `FOR UPDATE` 잠금만 받음 |
| 쪽 나누기 | page·page\_size (20개) | 없음 | 안 받음. 기간 기본값 30일만 받음 |
| 품종 등록·수정, 거래명세서 PDF, 일별 판매 목록 | 있음 | 없음 | 안 받음. 요구사항에 없음 (품종은 마스터 135개 고정) |
| 오류 형식 | `detail.code`·`message`·`fields` | 메시지만 | **받음** |
| 같은 상태 다시 요청 | 200, 바꾸지 않음 | 409 | **받음** |
| 반올림 | Decimal ROUND\_HALF\_UP | 없음 | **받음** |
| 오늘 뒤 데이터 | 기준 날짜까지만 읽음 | 없음 | **받음** |
| 사용 중지 로그인 | 틀린 비밀번호와 같은 401 | 403 | **받음**. 계정 상태를 알려 주지 않음 |
| 계약 기간 겹침 | 만들거나 확정할 때 검사 | 없음 | **받음** |
| 예측 없음 | 0이 아니라 "없음"으로 표시 | 직전 기준 날짜 값 | 둘 다: 직전 값, 그것도 없으면 null |
| `daily_sales` 마감 재고 | 더하지 않고 다시 계산 | 더하기 | **받음** ('정해야 할 것' 6) |
| 경락가 이력, 판매 가능 후보 | PRD-05, CT-05 | 없음 | **받음** (42·43번) |
| 우리에만 있는 것 | 없음 | 과거 주문 CSV(REQ-28), 소비기한 고치기(REQ-19), 알림 확인(REQ-31), 품종 일괄 추가(REQ-13), 초안 알림(REQ-14), 비밀번호 바꾸기(REQ-08), 주별·월별 대시보드(REQ-37) | 이 명세 유지. 빠지면 요구사항을 못 채움 |

박솔원 명세의 예시 `contract_start = 2026-10-31`은 설명용입니다. 가상 데이터는 2023-11-06(월)로 잡혀 있습니다. `openapi_ERD_v2_1.json`은 경로가 달라 이 명세로 다시 만들어야 합니다. FastAPI로 만들면 `/openapi.json`이 자동으로 나옵니다.
