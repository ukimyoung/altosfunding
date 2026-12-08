-- 백오피스 '운영 관리 > 마케팅 팝업 관리' (2026-12-08 사용자 결정)
--
-- 기존 서버 marketing_popups를 그대로 옮기고, 사용자 요청으로 게시 기간과 언어를 더한다.
-- - 이미지는 core.uploaded_files(DB 저장, 공개 주소 /api/v1/files/{id})에 둔다. 수정 때 이미지는 바꾸지 않는다(기존과 같음).
-- - 노출 위치: BEFORE_LOGIN(홈) · AFTER_LOGIN(새 챌린지 시작) · ALL
-- - 언어: ALL(모든 언어) · en · ko. 웹은 지금 사이트 언어와 같거나 ALL인 팝업만 받는다.
-- - 게시 기간: start_at·end_at(비우면 제한 없음). 웹에는 PUBLISHED이면서 지금이 기간 안인 팝업만 나간다.
-- 메뉴 권한(popup.view·create·update·delete)은 20261206010000_core_admin_rbac.sql에 이미 있다.

create table core.marketing_popups (
  id bigint generated always as identity primary key,
  title text not null check (char_length(title) between 1 and 100),
  image_file_id uuid not null references core.uploaded_files(id),
  landing_url text check (landing_url is null or char_length(landing_url) <= 500),
  exposure_location text not null check (exposure_location in ('BEFORE_LOGIN', 'AFTER_LOGIN', 'ALL')),
  language text not null default 'ALL' check (language in ('ALL', 'en', 'ko')),
  status text not null default 'DRAFT' check (status in ('PUBLISHED', 'DRAFT')),
  display_order integer not null default 0,
  start_at timestamptz,
  end_at timestamptz,
  created_by uuid references core.users(id) on delete set null,
  updated_by uuid references core.users(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz,
  constraint marketing_popups_period_check check (start_at is null or end_at is null or start_at < end_at)
);

comment on table core.marketing_popups is '웹 마케팅 팝업 배너 (백오피스 운영 관리 > 마케팅 팝업 관리)';
comment on column core.marketing_popups.language is 'ALL=모든 언어, en·ko=그 언어로 사이트를 볼 때만';
comment on column core.marketing_popups.start_at is '게시 시작 시각. null이면 바로';
comment on column core.marketing_popups.end_at is '게시 종료 시각(이 시각부터 안 보임). null이면 끝 없음';

create index marketing_popups_active_idx on core.marketing_popups (status, display_order);

alter table core.marketing_popups enable row level security;
