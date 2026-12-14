# Refresh Token Rotation 설계안

2026-11-30 팀 협의로 RTR 도입을 확정했다. 이 문서는 검토용이며, 아래 테이블과 API 계약은 구현 전 승인 대상이다.

## 1. 기존 인증과 변경 범위

- `security.py`의 bcrypt와 HS256 Access JWT 생성·검증을 재사용한다. 로그인은 통합 `account`에서 조회하고, 거래처는 `client.active`를 확인한다.
- 현재 Access JWT에는 `sub`, `role`, `iat`, `exp`, 거래처용 `client_id`가 있다. 보호 API는 계정과 거래처 상태를 재조회하지만 로그인 세션은 조회하지 않는다. RTR 전환 후 Access JWT에 `sid`와 `token_use=access`를 추가한다.
- 현재 로그인은 Access JWT만 발급한다. `refresh_token.py` 모델 및 테스트 파일은 비어 있다. 기존 API 명세의 리프레시 토큰 미도입 문구와 Access Token 8시간 제안은 팀 명세 개정 시 새 결정에 맞춰 갱신한다.
- Access JWT의 `exp - iat`는 기존 3600초를 유지한다. 서버는 별도로 세션의 절대 만료와 폐기 상태를 확인하므로 세션이 먼저 종료되면 남은 JWT 유효시간에도 요청을 거부한다. 모든 토큰·세션 시간은 실제 UTC 시간을 기준으로 한다.
- `JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60`, `JWT_REFRESH_TOKEN_EXPIRE_MINUTES=120`, `JWT_SESSION_MAX_MINUTES=240`을 확정했다. 사용자의 VS Code 터미널 확인에 이어 `config.py`를 불러오고 `.env`와 `.env.example`의 세 항목을 비교해 60·120·240을 재확인했다.

## 2. ERD 변경안

`account`는 유지한다. 로그인 1회당 `auth_session` 한 행을 만들고, 해당 세션을 한 토큰 계열로 본다. `account` 1:N `auth_session`, `auth_session` 1:N `refresh_token` 관계를 추가한다.

### auth_session

| 컬럼 | MySQL 타입 | NULL | 기본값 및 용도 |
|---|---|---|---|
| `session_id` | `BINARY(16)` | 불가 | 없음. 애플리케이션이 UUID를 생성. PK |
| `account_id` | `VARCHAR(10)` | 불가 | 없음. FK → `account.account_id`. 참조 컬럼과 문자 집합·정렬 규칙 일치 |
| `created_at` | `DATETIME(6)` | 불가 | 없음. 최초 로그인 UTC 시각 |
| `absolute_expires_at` | `DATETIME(6)` | 불가 | 없음. 로그인 시각 + 240분 |
| `last_refreshed_at` | `DATETIME(6)` | 허용 | NULL. 마지막 성공 갱신 시각 |
| `revoked_at` | `DATETIME(6)` | 허용 | NULL. 최초 세션 폐기 시각 |
| `revocation_reason` | `VARCHAR(24)` | 허용 | NULL. 폐기 사유 |

- FK는 `ON DELETE RESTRICT`를 제안한다. 별도 UNIQUE는 없다. 계정별 미폐기 세션 조회에 `INDEX(account_id, revoked_at)`, 보존 기간이 지난 행 정리에 `INDEX(absolute_expires_at)`를 사용한다.
- CHECK 후보는 `absolute_expires_at > created_at`, `last_refreshed_at IS NULL OR (last_refreshed_at >= created_at AND last_refreshed_at < absolute_expires_at)`, `revoked_at IS NULL OR revoked_at >= created_at`, 폐기 시각과 사유의 NULL 여부 일치이다. 사유는 `logout`, `token_reuse`, `client_disabled`, `password_reset`으로 제한하는 CHECK를 제안한다.

### refresh_token

| 컬럼 | MySQL 타입 | NULL | 기본값 및 용도 |
|---|---|---|---|
| `token_id` | `BIGINT UNSIGNED` | 불가 | AUTO_INCREMENT. PK |
| `session_id` | `BINARY(16)` | 불가 | 없음. FK → `auth_session.session_id` |
| `generation` | `INT UNSIGNED` | 불가 | 없음. 최초 1, 회전 시 직전 값 + 1 |
| `token_hash` | `BINARY(32)` | 불가 | 없음. SHA-256 바이너리 다이제스트 |
| `issued_at` | `DATETIME(6)` | 불가 | 없음. 발급 UTC 시각 |
| `expires_at` | `DATETIME(6)` | 불가 | 없음. 발급 + 120분과 세션 절대 만료 중 빠른 시각 |
| `used_at` | `DATETIME(6)` | 허용 | NULL. 정상 회전으로 한번 사용된 시각 |

- `UNIQUE(token_hash)`로 제출 토큰을 조회하고 `UNIQUE(session_id, generation)`으로 세대 중복을 방지한다. 후자의 선두 컬럼을 FK 조회에 활용하므로 `session_id` 단독 인덱스는 생략한다. FK는 `ON DELETE RESTRICT`를 제안한다. 정리 승인 후 자식 토큰부터 삭제한다.
- CHECK 후보는 `generation >= 1`, `expires_at > issued_at`, `used_at IS NULL OR (used_at >= issued_at AND used_at < expires_at)`이다. 세션 만료 상한처럼 부모 행을 참조하는 규칙은 서비스에서 잠금과 트랜잭션으로 검증한다. 실제 120·240분은 확정 환경설정으로 계산한다.
- 두 테이블은 InnoDB를 사용한다. `DATETIME(6)` 열에는 UTC로 정규화한 값을 명시적으로 기록한다. 하나의 발급·회전 트랜잭션에서 같은 현재 시각을 사용하며 `setting.base_date`는 참조하지 않는다.

- Refresh Token은 암호학적으로 안전한 난수 32바이트를 인코딩한 불투명 문자열로 발급한다. DB에는 SHA-256 다이제스트만 저장하고, 원문·쿠키·Authorization 헤더는 로그에서 제외한다. bcrypt는 계정 비밀번호에 계속 사용한다.
- `used_at`은 회전으로 소모된 토큰을 나타낸다. 세션 폐기 시각과 사유는 계열 전체에 적용되므로 로그아웃 또는 재사용 감지 때 여러 토큰 행을 갱신할 필요가 없다. 사용된 토큰은 개별 만료를 넘겼더라도 세션이 유효한 동안 재사용 감지를 위해 보관한다. 세션 종료 후 보존·정리 기간은 협의한다.
- 갱신 토큰 만료는 `min(발급 시각 + Refresh Token 유효시간, 세션 절대 만료)`로 계산한다. 회전으로 세션 절대 만료는 연장되지 않는다.

## 3. 회전, 재사용 감지, 로그아웃

1. **로그인** — 기존 비밀번호 및 역할 검증 뒤 세션과 첫 Refresh Token을 한 트랜잭션에서 생성한다. 커밋 후 Access JWT와 Refresh 쿠키를 전달한다.
2. **갱신** — 제출 토큰의 해시로 조회에 필요한 ID를 찾는다. 쓰기 트랜잭션에서 거래처 계정이면 `client`, 이어서 `account`, `auth_session`, `refresh_token` 순서로 필요한 행을 `SELECT ... FOR UPDATE`로 잠그고, 잠금 읽기 결과로 연결·활성 상태·세션과 토큰의 상태를 재검증한다. 로그인·회전·로그아웃·일괄 폐기에서 동일한 순서를 사용하고, 여러 세션은 PK 순서로 처리한다. [MySQL InnoDB 잠금 읽기](https://dev.mysql.com/doc/refman/8.0/en/innodb-locking-reads.html)
3. **정상 회전** — 현재 토큰의 `used_at`과 새 세대 토큰을 같은 트랜잭션으로 기록한다. 실패 시 둘 다 롤백하고, 성공 응답과 새 쿠키는 커밋 후에만 보낸다.
4. **재사용** — 유효한 세션에서 이미 소모된 토큰이 제출되면 그 세션 전체를 폐기한다. 폐기를 먼저 커밋하고 이후 일반 401을 반환한다. 예외로 트랜잭션을 롤백하면 폐기 기록도 사라진다. 같은 토큰으로 두 요청이 동시에 오면 최대 한 건만 교체를 커밋하고, 나머지 요청은 재사용으로 처리한다. 성공 응답을 잃은 뒤 같은 토큰을 재전송하는 경우도 이에 해당하며 다시 로그인해야 한다. [RFC 9700 §4.14](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14)
5. **즉시 로그아웃** — 허용된 요청의 Refresh 쿠키가 가리키는 세션을 잠그고 폐기 상태를 커밋한 뒤 쿠키를 지운다. 모든 보호 API가 Access JWT의 `sid`를 계정에 연결하고 세션 상태를 매 요청 확인한다. 이 방식은 별도의 Access JWT 차단 목록 없이 폐기 커밋 이후 인증을 시작한 요청을 차단한다. 이미 인증되어 처리 중인 요청은 별도 문제다. 다른 로그인 세션은 유지한다.
6. **전환** — 새 버전 배포 시 `sid` 없는 기존 Access JWT는 재로그인으로 전환하는 안을 제안한다. 배포 순서와 기존 토큰의 처리 정책은 구현 전에 확정한다.

## 4. API와 프론트엔드 변경안

| API | 요청 및 결과 후보 |
|---|---|
| `POST /api/auth/login` | 기존 요청·Access JWT JSON 응답 유지. 성공 시 Refresh 쿠키 설정. 비활성 거래처는 기존 401 `INVALID_CREDENTIALS`. |
| `POST /api/auth/refresh` | Refresh 쿠키 및 CSRF 검증. 200으로 새 `access_token`, `token_type`, `expires_in`과 교체 쿠키 반환. 누락·만료·폐기·재사용은 401 `UNAUTHORIZED`, 비활성 거래처는 403 `ACCOUNT_INACTIVE`, CSRF 실패는 403 후보. |
| `POST /api/auth/logout` | Refresh 쿠키 및 CSRF 검증. 현재 세션 폐기와 쿠키 제거 후 204. 쿠키가 없거나 이미 세션이 종료된 정상 요청도 204로 처리해 반복 호출을 허용한다. CSRF 실패는 403 후보. |
| `GET /api/auth/me` 및 보호 API | 기존 Bearer 헤더와 응답 유지. Access 용도와 세션 상태를 추가 검증한다. 폐기·만료된 세션의 JWT는 401로 처리한다. |

- Access Token은 프론트 메모리에, Refresh Token은 `HttpOnly`, `Secure`, `SameSite`를 설정한 호스트 전용 쿠키에 둔다. 쿠키 경로는 `/api/auth`를 후보로 하고 삭제 시 동일한 경로를 사용한다. 두 토큰은 웹 저장소에 저장하지 않는다. 토큰 응답은 `Cache-Control: no-store`를 적용한다.
- 쿠키를 설정하거나 사용하는 로그인·갱신·로그아웃은 허용된 `Origin`과 프론트의 CSRF용 커스텀 헤더를 검증한다. 자격 증명 허용 CORS에는 승인된 Origin만 명시한다. 프론트와 API가 서로 다른 사이트에 배포되어 `SameSite=None`이 필요한 경우 CSRF 방식과 쿠키 정책을 배포 구조에 맞춰 재검토한다. [OWASP CSRF 방어 지침](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
- 자동 갱신은 브라우저 탭 사이에서도 한 번에 한 요청만 진행하도록 조정한다. 갱신 성공 후 원래 요청은 최대 한 번만 재시도한다. 재사용이나 만료로 세션이 종료되면 메모리의 Access Token을 지우고 로그인 화면으로 돌린다.
- 세션 생성·조회·폐기와 다중 로그인 분리는 이번 설계에 포함한다. 사용자용 세션 목록·다른 기기 로그아웃 화면과 API는 별도 협의한다.

## 5. 협의 및 검증 순서

**확정 범위** — RTR 도입, 통합 `account`와 bcrypt 유지, HS256 Access Token 60분 유지. 발급·회전·재사용 감지·폐기·서버 측 로그아웃·세션 관리·동시 갱신 제어 및 비활성 거래처의 갱신 차단을 개발 범위에 포함한다. Refresh Token 원문은 DB에 저장하지 않는다.

**확정 시간 정책** — Access Token 60분, Refresh Token 최대 120분, 최초 로그인 기준 세션 절대 최대 240분이다. 회전으로 세션 시작 시각이나 절대 만료 시각을 변경하지 않는다.

**일괄 세션 폐기 설계안** — 거래처 비활성화와 해당 거래처 계정들의 세션 폐기를 같은 트랜잭션으로 처리한다. 비밀번호 초기화도 해시 변경과 대상 계정의 세션 전체 폐기를 같은 트랜잭션으로 처리한다. 폐기 이후 재활성화해도 기존 세션의 폐기값을 유지하므로 다시 로그인해야 한다. 로그인에서 비밀번호 검증을 잠금 전에 했다면 잠근 계정의 해시가 그 사이 바뀌지 않았는지 확인한 뒤 세션을 생성한다.

**추가 협의 사항** — 상세 ERD·API 계약, 일괄 폐기 처리 경로와 기존 토큰 전환 정책, 폐기 이력 보존 기간, 프론트 배포 Origin과 쿠키·CSRF 세부 정책을 구현 전에 승인한다. 직접 SQL로 활성 상태를 변경하는 운영 경로에도 같은 세션 폐기를 어떻게 적용할지 정한다.

1. 상세 테이블과 일괄 폐기 정책을 검토하고 승인 범위를 확인한다.
2. 승인 후 ERD·API 명세를 갱신하고 격리 MySQL용 마이그레이션을 준비한다. 이후 모델, 서비스, 라우터 순으로 연결한다.
3. 정상 발급·회전, 절대 만료, 이전 토큰 재사용, 폐기 커밋, 비활성 거래처, 즉시 로그아웃, 다른 세션 유지, CSRF 및 두 토큰의 용도 분리를 검증한다. 동시 갱신·로그아웃 충돌과 트랜잭션 롤백은 독립 연결을 사용하는 격리 MySQL에서 확인한다.
