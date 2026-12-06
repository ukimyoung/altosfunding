-- 회원 보안 상태(KYC·이메일 인증·2단계 인증) 관리자 변경 이력.
-- 백오피스 회원 상세 '보안' > 정보수정에서 바꾼 내용과 사유를 남긴다.
create table core.user_security_history (
  id          bigint generated always as identity primary key,
  user_id     uuid not null references core.users (id) on delete cascade,
  -- KYC | EMAIL_VERIFIED | TWO_FACTOR
  item        text not null check (item in ('KYC', 'EMAIL_VERIFIED', 'TWO_FACTOR')),
  from_value  text not null,
  to_value    text not null,
  reason      text not null,
  changed_by  uuid references core.users (id) on delete set null,
  created_at  timestamptz not null default now()
);

create index user_security_history_user_idx on core.user_security_history (user_id, created_at desc);

alter table core.user_security_history enable row level security;
