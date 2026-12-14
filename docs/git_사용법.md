# 우리 팀 git 사용법

2026-11-30 · 김진욱

git 을 많이 안 써 봐도 이 순서대로만 하면 돼요. 명령어는 VS Code 터미널(또는 Git Bash)에 그대로 붙여 넣으면 됩니다.

---

## 1. 한눈에 보기

### 폴더 구조

```
semi/
├─ backend/    FastAPI 서버 (app/, sql/, requirements.txt)
├─ frontend/   React (Vite)
├─ ml/         예측 모델 (ipynb, pkl)
├─ data/       마스터.csv, 가상데이터 문서, 경락가 수집 스크립트
├─ docs/       ERD, API 명세, 기획서, 요구사항, 화면설계서
├─ .gitignore  공통 규칙 (.env, venv)
└─ README.md
```

자기 파트 폴더 안에서만 작업하면 다른 사람과 부딪칠 일이 거의 없어요.

### 브랜치

```
main      ← 최종본만. 발표·제출 때 develop 을 합침. 직접 push 금지
  │
develop   ← 다 같이 합치는 곳. PR 로만 들어옴. 직접 push 금지
  │
├─ soomin / daeyoon / jinuk / ...   ← 각자 작업하는 곳
```

**규칙 세 가지**

1. 작업은 **내 브랜치**에서만 한다
2. develop 에는 **PR 로만** 합친다
3. 작업 시작 전에 **develop 을 먼저 받는다**

---

## 2. 처음 한 번만 하는 것

### 저장소 받기

```
git clone https://github.com/wlsdnr4319-jpg/semi.git
cd semi
```

### 내 정보 등록

커밋에 누가 했는지 남기는 정보예요. GitHub 계정 이메일을 넣어요.

```
git config --global user.name "내 이름"
git config --global user.email "GitHub 이메일"
```

### 한글 파일 이름 깨짐 막기

이걸 안 하면 `git status` 에서 한글이 `"\354\210\230..."` 처럼 보여요.

```
git config --global core.quotepath false
```

### 내 브랜치 만들기

```
git switch develop
git pull
git switch -c 내이름          예: git switch -c jinuk
git push -u origin 내이름     처음 한 번만 -u 를 붙임
```

이미 내 브랜치가 원격에 있으면 `git switch 내이름` 만 하면 돼요.

---

## 3. 매일 작업 흐름

```
① develop 받기  →  ② 내 브랜치에 합치기  →  ③ 작업  →  ④ 커밋  →  ⑤ push  →  ⑥ PR  →  ⑦ 머지 후 다시 ①
```

### ① develop 최신으로 받기

```
git switch develop
git pull
```

### ② 내 브랜치에 develop 합치기

```
git switch 내이름
git merge develop
```

다른 사람이 올린 걸 내 브랜치로 가져오는 단계예요. **이걸 안 하고 작업하면 나중에 충돌이 커져요.**

### ③ 작업

자기 파트 폴더에서 코드·문서를 고쳐요.

### ④ 커밋

```
git status                    무엇이 바뀌었는지 먼저 확인
git add backend/app/models    올릴 파일·폴더만 골라서 add
git status                    초록색(올라갈 것) 다시 확인
git commit -m "feat(backend): 재고 모델 추가"
```

- `git add .` 로 전부 올리기 전에 **꼭 `git status` 로 확인**하세요. `.env`, 비밀번호 파일, `node_modules` 가 목록에 있으면 add 하면 안 돼요.
- 커밋은 "한 가지 일" 단위로 나눠요. 폴더 이동과 문서 수정은 따로 커밋하는 식이에요.

### ⑤ push

```
git push
```

### ⑥ PR 만들기 (GitHub 웹)

1. GitHub 저장소 → **Pull requests** → **New pull request**
2. **base: `develop`** ← **compare: `내 브랜치`** (base 가 main 이 아닌지 꼭 확인!)
3. 제목은 커밋 메시지처럼, 본문은 아래 틀대로
4. **Create pull request**

```markdown
## 요약
무엇을 왜 했는지 한두 줄

## 바뀐 것
- 파일·기능별로

## 알아 주세요
- 다른 사람이 해야 할 것, 주의할 것
```

### ⑦ 머지된 뒤

```
git switch develop
git pull
git switch 내이름
git merge develop
git push
```

머지된 뒤 `git status` 에 `ahead 1` 이 보여도 정상이에요. GitHub 이 develop 에 만든 머지 커밋을 받아 와서 그래요. `git push` 하면 0 이 돼요.

---

## 4. 커밋 메시지 규칙

`종류(파트): 무엇을 했는지` 모양으로 써요.

| 종류 | 언제 | 예 |
| --- | --- | --- |
| `feat` | 새 기능·새 파일 | `feat(backend): 로그인 API 추가` |
| `fix` | 버그 고침 | `fix(backend): 토큰 만료 시간 계산 오류 수정` |
| `docs` | 문서만 바꿈 | `docs: ERD v2.6 반영` |
| `chore` | 설정·폴더 정리 | `chore: gitignore를 공통·파트별로 나눔` |
| `refactor` | 동작은 같고 코드만 정리 | `refactor(frontend): 주문 목록 컴포넌트 분리` |
| `test` | 테스트 | `test(backend): 로그인 실패 테스트 추가` |

파트는 `backend`, `frontend`, `ml`, `data` 중 하나를 쓰고, 여러 군데면 생략해요.

---

## 5. 이런 일이 생기면

### 충돌(conflict)이 났어요

두 사람이 같은 파일의 같은 줄을 고치면 생겨요. 파일 안에 이런 표시가 생겨요.

```
<<<<<<< HEAD
node_modules/
=======
*.log
>>>>>>> develop
```

1. 위쪽(`HEAD`)이 내 것, 아래쪽이 받아 온 것이에요
2. 남길 내용만 남기고 `<<<<<<<`, `=======`, `>>>>>>>` 줄은 지워요. VS Code 에서는 **Accept Both Changes** 같은 버튼을 눌러도 돼요
3. 저장한 뒤

```
git add 고친파일
git commit
```

모르겠으면 **고치지 말고 팀에 물어보세요.** `git merge --abort` 하면 합치기 전으로 돌아가요.

### 실수로 add 했어요 (아직 커밋 전)

```
git restore --staged 파일이름
```

파일 내용은 그대로 두고 add 만 취소돼요.

### pull 하려는데 "Your local changes would be overwritten" 이 나와요

커밋 안 한 작업이 있어서 그래요. 먼저 커밋하고 다시 pull 하세요.

### "LF will be replaced by CRLF" 경고가 나와요

Windows 줄바꿈 자동 변환이에요. 무시해도 돼요.

### 비밀번호·.env 를 올려 버렸어요

**바로 팀에 알려 주세요.** 지워도 GitHub 기록에 남아서, 비밀번호나 키는 바꿔야 해요.

---

## 6. 하지 말 것

- ❌ main, develop 에 직접 push
- ❌ `git push --force` (다른 사람 작업이 사라질 수 있어요)
- ❌ `.env`, 비밀번호 파일, 공공데이터 인증키 올리기
- ❌ 다른 사람 파트 폴더 고치기 (필요하면 그 사람에게 말하기)
- ❌ develop 안 받고 며칠씩 작업하기

---

## 7. .gitignore (올리지 않는 파일)

git 이 무시하는 파일 목록이에요. 이미 정해 뒀으니 보통은 건드릴 필요 없어요.

| 파일 | 무시하는 것 |
| --- | --- |
| `.gitignore` (루트) | `.env*` (`.env.example` 은 올림), `venv`, `.venv` |
| `backend/.gitignore` | `__pycache__/`, `app/idpwd.txt` |
| `frontend/.gitignore` | `node_modules/`, `dist/` (Vite 가 만든 걸 써도 됨) |
| `ml/.gitignore` | `__pycache__/`, `.ipynb_checkpoints/` |
| `data/.gitignore` | 수집 스크립트 결과물 (`수집/원본/`, `수집_로그.txt`, `새가격.csv`) |

고쳐야 하면 develop 을 먼저 받고, **자기 파트 폴더의 `.gitignore` 맨 아래에 한 줄씩** 추가해요.

---

## 8. 지금까지 한 일 (참고)

| PR | 내용 |
| --- | --- |
| #1 `soomin` | 백엔드 1: JWT 로그인, `/api/auth/me`, 모델 7개 |
| #2 `chore/restructure` | 폴더를 backend·frontend·ml·docs 로 나눔, dummy 를 docs 로 합침, 문서 최신화 (ERD v2.6, API 11-30판) |
| #3 `jinuk` | .gitignore 공통·파트별 분리, data 폴더 추가 (마스터.csv, 수집 스크립트) |

#2 이전에 백엔드 코드를 받은 사람은 `app/.env` 를 `backend/app/.env` 로 직접 옮겨야 해요. git 이 무시하는 파일이라 자동으로 안 옮겨져요.
