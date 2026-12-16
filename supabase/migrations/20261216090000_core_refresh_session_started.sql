-- (2026-12-16) 처음 이름 20261216010000이 회원 탈퇴 조건 마이그레이션과 버전이 겹쳐 staging에 적용되지 않아 버전을 바꿈.
-- 웹 미사용 시 자동 로그아웃 1단계 (2026-12-16 사용자 결정).
-- 회원 로그인 유지 토큰은 마지막 갱신 후 90분(유휴 만료), 처음 로그인 후 24시간(최대 유지)이면 끝난다.
-- 토큰을 갱신할 때마다 새 행이 생기므로, 처음 로그인한 시각을 행마다 이어서 저장한다.
alter table core.refresh_tokens
  add column if not exists session_started_at timestamptz not null default now();

-- 이미 발급된 토큰은 발급 시각을 처음 로그인 시각으로 본다.
update core.refresh_tokens set session_started_at = created_at;

comment on column core.refresh_tokens.session_started_at is '이 로그인 세션을 처음 시작한 시각 (갱신해도 그대로). 회원 최대 유지 시간 계산용';
