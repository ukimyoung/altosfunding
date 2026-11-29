# altosfunding

Altos Funding 모노레포입니다.

## 폴더 구조

```
altosfunding/
├── frontend/
│   ├── web/                      # 사용자용 웹
│   ├── backoffice/               # 관리자용 백오피스
│   └── shared/                   # 두 앱의 공용 코드
├── backend/
│   ├── services/
│   │   ├── core/                 # Core Backend (FastAPI, 공개 API) + Background Worker (python -m app.worker)
│   │   ├── broker_gateway/       # Broker Gateway (FastAPI, MT4 연동, 내부 전용)
│   │   └── notification_hub/     # Notification Hub (FastAPI, 이메일·푸시)
├── supabase/
│   ├── config.toml               # Supabase CLI 설정
│   ├── migrations/               # DB 마이그레이션 (develop → staging, main → production 자동 반영)
│   └── seed.sql                  # 로컬 개발용 시드
└── .github/workflows/ci.yml      # PR·push 시 서비스별 테스트
```

## 환경과 브랜치

| 환경 | 브랜치 | Supabase 프로젝트 | Render Blueprint 파일 | Render 서비스 |
|---|---|---|---|---|
| Sandbox (테스트) | `develop` | altosfunding_staging | `render.yaml` | `altosfunding-*-sandbox` |
| Live (운영) | `main` | altosfunding_production | `render.live.yaml` | `altosfunding-*-live` |

두 환경은 같은 MT4 서버(챌린지 = demo, 펀디드 = live)를 쓴다. 상품별 MT4 번호 범위는 Sandbox와 운영이 겹치지 않게 각 백오피스에서 등록한다.

## 작업 흐름

1. `develop`에서 기능 브랜치를 만들어 작업합니다.
2. 기능 브랜치를 `develop`으로 PR·머지하면 Sandbox에 반영됩니다. `supabase/migrations`의 새 파일은 staging DB에 자동 적용됩니다.
3. Sandbox에서 테스트한 뒤 `develop` → `main`으로 PR을 만들고 **Create a merge commit**으로 머지하면 Live에 반영됩니다. (Squash·Rebase로 머지하면 두 브랜치 기록이 갈라져 다음 배포 때 충돌이 납니다.) production DB에도 새 마이그레이션이 자동 적용됩니다.
4. `main`은 보호 브랜치입니다. PR과 CI(`backend-tests`) 통과가 필요하고 직접 push할 수 없습니다.
5. 마이그레이션 SQL을 Supabase SQL Editor에서 손으로 실행하지 않습니다(마이그레이션 이력이 깨집니다). 데이터 수정 SQL은 staging에서 먼저 시험합니다.

## DB 마이그레이션

```bash
supabase migration new <이름>   # supabase/migrations/에 새 SQL 파일 생성
supabase start                   # 로컬 Supabase 실행 (Docker 필요)
supabase db reset                # 로컬 DB에 마이그레이션 + seed 적용
```

서비스별 스키마: `core` (Core Backend), `notification` (Notification Hub).

## 비밀 값

`.env`는 커밋하지 않습니다. 각 폴더의 `.env.example`을 복사해 사용하고, 배포 환경 값은 Render 대시보드의 각 서비스 Environment에 넣습니다. `sync: false`로 표시된 값이 대시보드에서 넣어야 하는 값이고, Worker는 대부분 Core 값을 복사합니다(`fromService`). 운영 Core에만 운영 DB·운영 Sumsub·운영 SES 값을 넣습니다.

## 운영(Live) 처음 만들기

1. Supabase production 프로젝트: 리전 Singapore, GitHub 연동(Working directory `.`, Production branch `main`, Deploy to production 켬), Automatic branching 끔, Session pooler 연결 문자열 확인.
2. `develop` → `main` 첫 머지(merge commit) → production DB에 마이그레이션 적용 확인 (`select count(*) from supabase_migrations.schema_migrations;`).
3. Render > New > Blueprint > 이 저장소, 브랜치 `main`, 파일 `render.live.yaml`. 입력 칸에 운영 값을 넣는다. 제휴사(`PARTNER_MEMBERS_API_*`)는 받기 전까지 비워 둔다.
4. Core `/health`·`/health/db`, Worker 로그의 '상태:' 줄 확인.
5. Google OAuth 리디렉션 URI, reCAPTCHA 허용 도메인(https:// 없이), Sumsub 웹훅(`https://altosfunding-core-live.onrender.com/api/v1/webhooks/sumsub`)에 운영 주소 등록.
6. 운영 웹에서 가입 후 production SQL Editor에서 `update core.users set role = 'ADMIN' where email = '<이메일>';` 로 첫 관리자 지정, 백오피스에서 상품·룰셋 등 설정. 대회 스케줄은 리허설이 끝난 뒤 등록한다(등록하면 Worker가 바로 대회를 만든다).
7. 도메인 전환: Render Custom Domains에 `altosfunding.com`·`www`(웹), 관리자 도메인(백오피스) 추가 후 DNS 변경, `render.live.yaml`의 `WEB_BASE_URL`·`VITE_API_BASE_URL`과 Google 리디렉션 URI를 새 도메인으로 바꾼다.
