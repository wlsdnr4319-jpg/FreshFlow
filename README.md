# FreshFlow

채소·과일 유통업체 재고·발주 관리 시스템 (세미프로젝트). 백엔드 FastAPI + MySQL, 프론트 React(Vite).

## 내 PC 에서 실행하기

시연 데이터(`data_demo/`, 기준일 2026-11-16 → 2026-12-10)로 DB 를 만들고, 백엔드와 프론트를 띄워 관리자·거래처 화면을 모두 써 볼 수 있습니다.
명령은 Windows PowerShell 기준이고, 모두 **FreshFlow 폴더**에서 시작합니다.

- 처음이면 0번부터 6번까지 순서대로 합니다.
- 이미 한 번 설치했다면 [코드를 새로 받았을 때](#코드를-새로-받았을-때) 만 하면 됩니다.

### 0. 준비물

| 프로그램 | 버전 | 확인 명령 |
| --- | --- | --- |
| Python | 3.12 이상 | `python --version` |
| Node.js | 20 이상 | `node -v` |
| MySQL | 8.0 | MySQL 서버가 켜져 있고 root 비밀번호를 알아야 합니다 |

### 1. 백엔드 설치

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
```

### 2. `.env` 만들기

```powershell
Copy-Item backend\app\.env.example backend\app\.env
backend\.venv\Scripts\python -c "import secrets; print(secrets.token_hex(32))"
```

`backend\app\.env` 를 열어 아래 값을 바꿉니다. 나머지는 그대로 둡니다.

```ini
DB_PORT=3306                  # 내 MySQL 포트
DB_NAME=produce_demo_1210     # 시연 데이터 DB
DB_PASSWORD=내 MySQL root 비밀번호
JWT_SECRET_KEY=위 명령이 출력한 64글자
RTR_ENV=local
RTR_ALLOWED_ORIGINS=http://localhost:5173
```

`.env` 는 git 에 올라가지 않습니다. 비밀번호·키를 채팅이나 커밋에 붙여 넣지 마세요.

### 3. DB 만들기 (처음 한 번)

```powershell
backend\.venv\Scripts\python dev_db\build_demo_db.py
```

`.env` 의 `DB_NAME` 으로 DB 를 새로 만들고 시연 데이터를 넣습니다. 4~6분 걸립니다 (모델 가격·판매 예측 포함).
마지막 줄이 `끝. produce_demo_1210 준비 완료` 면 성공입니다.

- 들어가는 것: 품종 135, 경락가 약 15만 행, 거래처 4곳(A·B·C·D), 주문 2,898건, 입고 건, 일별 판매·폐기, 지금 기간 확정 계약, 모델 가격 예측(11-13~12-10), 모델 판매 예측(11-16~12-10)
- 이미 같은 이름의 DB 가 있으면 멈춥니다. 지우고 다시 만들려면 끝에 `--reset` 을 붙입니다 (화면에서 넣은 데이터는 사라짐).

### 4. 백엔드 실행 (터미널 1)

```powershell
cd backend
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

http://localhost:8000/docs 가 열리면 됩니다.

### 5. 프론트 실행 (터미널 2)

```powershell
cd frontend
npm install
npm run dev
```

http://localhost:5173 을 엽니다. 프론트는 `/api` 요청을 8000 번 백엔드로 넘기므로 백엔드가 켜져 있어야 합니다.

### 6. 로그인 계정

비밀번호는 모두 `pass1234` 입니다.

| 아이디 | 역할 | 비고 |
| --- | --- | --- |
| `admin` | 관리자 | 대시보드·재고·주문·계약·예측·거래처·설정 |
| `client_a` | 거래처A | 주문 기록 많음 |
| `client_b` | 거래처B | 주문 기록 가장 많음 |
| `client_c` | 거래처C | 12-07 새로 등록, 주문 기록 없음 (예측 불가 알림) |
| `client_d` | 거래처D | |

## 코드를 새로 받았을 때

develop 에 머지된 코드를 받은 뒤에는 패키지와 DB 를 같이 새로 맞춥니다. 시연 DB 구조나 예측 모델이 바뀌었을 수 있어서, 예전 DB 를 그대로 쓰면 다른 팀원과 화면이 다르게 나올 수 있습니다.

```powershell
git checkout develop
git pull origin develop
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
cd frontend; npm install; cd ..
backend\.venv\Scripts\python dev_db\build_demo_db.py --reset
```

그다음 4번(백엔드)·5번(프론트)을 실행합니다. 이미 켜 둔 서버가 있으면 끄고(Ctrl+C) 다시 켭니다.

## 시연하는 법

1. `admin` 으로 로그인합니다. 처음 기준일은 **2026-11-16** 입니다.
2. '설정' 화면에서 **하루 넘기기** 를 누르거나 날짜를 골라 옮깁니다. **2026-12-10** 까지 갈 수 있고 뒤로는 못 돌립니다. 한 번 넘길 때 1~3초 걸립니다.
3. 넘긴 날마다 하루씩 아래가 처리됩니다.
   1. 그날 경락가가 들어옵니다.
   2. 소비기한 지난 재고를 폐기하고, 그날 계약 갱신 초안을 만듭니다 (예측값은 DB 를 만들 때 미리 넣어 둔 모델 값).
   3. 그날 시작하는 계약이 아직 초안이면 자동 확정합니다.
   4. 그날 입고 로트와 주문이 들어옵니다. 주문 금액은 그 계약가로 다시 계산합니다.
   5. 그날 출고할 주문을 실제 출고 코드로 출고합니다 (소비기한 빠른 로트부터 차감).

보여 주기 좋은 날짜:

| 날짜 | 볼 것 |
| --- | --- |
| 11-16 | 시작. '가격 계약' 의 지금 확정 계약 (모델 예측가·완충분) |
| 11-27 ~ 11-29 | '가격 계약' 에 **다음 기간 초안** 이 생김. 여기서 멈추고 직접 확정해 보기 |
| 11-30 | 새 계약 시작 (확정 안 했으면 자동 확정) |
| 12-07 | 거래처C 등록, 첫 계약 자동 확정. 이때부터 `client_c` 로그인 가능 |
| 12-10 | 시연 끝 |

- 처음 상태로 돌리려면 `build_demo_db.py --reset` 을 다시 실행합니다.
- 입고 CSV 를 직접 올려 볼 때: 경매일은 기준일까지만 받습니다. 데이터에 이미 있는 그날 로트를 또 올리면 재고가 두 배가 되니, 데이터에 없는 낙찰분만 소량 넣습니다.

## 알아 둘 점

- **기준 날짜는 2026-11-16 에서 시작**합니다. 관리자 '설정' 화면에서 하루 넘기기·날짜 골라 옮기기로 **2026-12-10 까지** 앞으로 갈 수 있습니다.
  - 넘긴 날마다 그날의 경락가·입고 로트·주문이 들어오고, 출고는 실제 출고 코드(소비기한 빠른 로트부터 차감)로 처리됩니다. 소비기한 지난 재고 폐기, 예측값, 계약 갱신 초안도 그날 기준으로 돌아갑니다.
  - 새 계약 기간이 시작하는 날(11-30)까지 초안이 확정 안 됐으면 자동 확정합니다. 초안을 화면에서 보여 주려면 11-27~11-29 에서 멈추고 '가격 계약'에서 확정하면 됩니다.
  - 거래처C 는 12-07 에 등록됩니다 (첫 계약도 그날 자동 확정).
  - 뒤 데이터는 `demo_stage_*` 테이블에 있다가 날짜를 넘길 때 옮겨집니다 (`backend/app/services/demo_replay_service.py`). 뒤로는 못 돌립니다.
- **가격 예측은 모델 값**입니다. DB 를 만들 때 `ml/run_price_forecast.py` 모델로 11-13~12-10 날마다 그날까지 경락가로만 예측해 넣습니다 (`model_version = produce_price_w2_lgbm`). 계약가·갱신 초안도 이 예측값으로 계산합니다. 모델이 P7 이 낫다고 본 품종은 'P7 기준' 으로 나옵니다.
- **판매 예측도 모델 값**입니다. DB 를 만들 때 `ml/run_sales_forecast.py` 모델로 11-16~12-10 날마다 그날까지 주문 데이터로 예측해 넣습니다.
- **화면에서 한 일은 DB 에 그대로 남습니다** (출고, 취소, 거래처 등록, 계약 수정 등). 처음 상태로 돌리려면 아래처럼 다시 만듭니다.
- 기준 날짜 옮기기(`PUT /api/admin/settings/base-date`), 주문서 PDF(`GET /api/user/orders/{order_id}/pdf`), 대시보드 분류·거래처별 그래프는 백엔드·프론트 모두 연동되어 있습니다. (과거 주문 CSV 일괄 업로드 화면만 별도 관리용)

## 처음부터 다시

```powershell
backend\.venv\Scripts\python dev_db\build_demo_db.py --reset
```

DB 를 지우고 3번을 다시 합니다. MySQL 에서 직접 `DROP DATABASE produce_demo_1210;` 한 뒤 3번을 실행해도 같습니다.

## 자주 막히는 곳

| 증상 | 원인·해결 |
| --- | --- |
| `Access denied for user 'root'` | `.env` 의 `DB_PASSWORD`·`DB_PORT` 가 내 MySQL 과 다름 |
| `Unknown database` | 3번(DB 만들기)을 아직 안 함, 또는 `.env` 의 `DB_NAME` 오타 |
| `can't open file ...\dev_db\build_demo_db.py` 또는 다른 프로젝트의 `.venv` 파이썬이 실행됨 | `backend` 폴더 안이나 다른 가상환경이 켜진 상태에서 실행함. `deactivate` 후 FreshFlow 폴더에서 `backend\.venv\Scripts\python ...` 처럼 경로를 붙여 실행 |
| `'backend' 모듈을 로드할 수 없습니다` | FreshFlow 폴더가 아닌 곳에서 실행함. `cd` 로 FreshFlow 폴더에 들어간 뒤 다시 실행 |
| `produce_demo_1210 가 이미 있습니다` | 3번 명령 끝에 `--reset` 을 붙여 다시 실행 |
| DB 만들 때 `컴퓨터 환경변수 DB_NAME=... 가 우선합니다` | Windows 환경 변수에 `DB_NAME` 이 있어 `.env` 보다 먼저 읽힘. 환경 변수를 지우거나, 그 터미널에서 `$env:DB_NAME='produce_demo_1210'` 한 뒤 실행 (백엔드 실행 터미널도 같음) |
| `No module named 'lightgbm'` (또는 `joblib`·`sklearn`) | 코드를 받은 뒤 패키지를 안 깔았음. `backend\.venv\Scripts\python -m pip install -r backend\requirements.txt` |
| 다른 팀원과 화면 내용이 다름 (예측가가 전부 'P7 기준' 등) | 예전에 만든 DB 를 쓰는 중. [코드를 새로 받았을 때](#코드를-새로-받았을-때) 대로 DB 를 다시 만들기 |
| 화면이 예전 모습 그대로 | 브라우저 강력 새로고침 (Ctrl+Shift+R) |
| 로그인 버튼을 눌러도 403 | `.env` 에 `RTR_ENV=local`, `RTR_ALLOWED_ORIGINS=http://localhost:5173` 가 없음. 고친 뒤 백엔드 다시 실행 |
| 화면에 '서버 요청이 실패했습니다', 로그인 502 | 백엔드(4번)가 꺼져 있음 |
| `npm` 을 찾을 수 없음 | Node.js 설치 뒤 터미널을 새로 열기 |

## 폴더

| 폴더 | 내용 |
| --- | --- |
| `backend/` | FastAPI 서버 |
| `frontend/` | React 화면 |
| `data/` | 원본 데이터(기준일 10-30)와 적재 스크립트 |
| `data_demo/` | 시연 데이터(~12-10, 시연 DB 는 11-16 에서 시작) |
| `dev_db/` | 로컬 DB 를 한 번에 만드는 스크립트 (`build_demo_db.py`) |
| `ml/` | 가격·판매량 예측 모델 |
| `docs/` | 요구사항·ERD·API 명세·화면설계서 |
