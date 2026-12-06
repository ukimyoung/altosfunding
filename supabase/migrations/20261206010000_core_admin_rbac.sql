-- 백오피스 역할별 권한 관리 (RBAC) 1단계 (2026-12-06 사용자 결정)
-- 관리자(users.role = 'ADMIN') 1명 = 역할 1개. 역할의 권한 = admin_role_permissions.
-- 슈퍼관리자(is_system)는 행과 상관없이 모든 권한을 가지며 화면에서 바꿀 수 없다.
-- 권한 키 목록의 원본은 backend/services/core/app/permissions.py (tests/test_rbac.py가 이 표와 비교한다).

create table core.admin_permissions (
  key          text primary key,
  resource     text not null,
  action       text not null check (action in ('view', 'create', 'update', 'delete', 'approve', 'execute', 'export')),
  label        text not null,
  is_sensitive boolean not null default false,
  sort         int not null default 0
);

create table core.admin_roles (
  id          uuid primary key default gen_random_uuid(),
  -- 기본 역할 식별자 (super_admin 등). 관리자가 만든 역할은 null.
  code        text unique,
  name        text not null unique,
  description text,
  is_system   boolean not null default false,
  is_active   boolean not null default true,
  -- 동시에 두 사람이 권한을 저장하지 않도록 저장할 때마다 올린다.
  version     int not null default 1,
  -- 회원 삭제·테스트 정리와 무관하게 남도록 users FK를 두지 않는다.
  created_by  uuid,
  updated_by  uuid,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

-- 시스템 역할(슈퍼관리자)은 하나만
create unique index admin_roles_one_system on core.admin_roles (is_system) where is_system;

create table core.admin_role_permissions (
  role_id        uuid not null references core.admin_roles (id) on delete cascade,
  permission_key text not null references core.admin_permissions (key) on delete cascade,
  primary key (role_id, permission_key)
);

-- 관리자 1명 = 역할 1개 (2026-12-06 결정)
create table core.admin_user_roles (
  user_id    uuid primary key references core.users (id) on delete cascade,
  role_id    uuid not null references core.admin_roles (id),
  granted_by uuid,
  granted_at timestamptz not null default now()
);

create index admin_user_roles_role_idx on core.admin_user_roles (role_id);

-- 역할·권한·관리자 지정 변경 이력 (2단계부터 화면·API가 쓴다)
create table core.admin_role_history (
  id             bigint generated always as identity primary key,
  role_id        uuid,
  target_user_id uuid,
  event          text not null,
  actor_id       uuid,
  added          jsonb,
  removed        jsonb,
  before         jsonb,
  after          jsonb,
  reason         text,
  created_at     timestamptz not null default now()
);

create index admin_role_history_role_idx on core.admin_role_history (role_id, created_at desc);

-- 관리자 행동 기록. 변경 요청 전부 + 다운로드·회원 상세 조회 + 권한 거부(또는 shadow 모드의 '막았을 요청').
-- 3개월은 이 표에서 조회하고, 지난 행은 보관 표(admin_audit_logs_archive)로 옮긴다 (삭제 안 함, 2026-12-06 결정).
create table core.admin_audit_logs (
  id             bigint generated always as identity primary key,
  actor_id       uuid,
  role_id        uuid,
  permission_key text,
  method         text not null,
  path           text not null,
  target_type    text,
  target_id      text,
  result         text not null check (result in ('ALLOWED', 'DENIED', 'WOULD_DENY', 'ERROR')),
  status_code    int,
  mode           text not null,
  ip             text,
  user_agent     text,
  detail         jsonb,
  created_at     timestamptz not null default now()
);

create index admin_audit_logs_created_idx on core.admin_audit_logs (created_at desc);
create index admin_audit_logs_actor_idx on core.admin_audit_logs (actor_id, created_at desc);
create index admin_audit_logs_result_idx on core.admin_audit_logs (result, created_at desc) where result <> 'ALLOWED';

create table core.admin_audit_logs_archive (like core.admin_audit_logs including all);

-- 감사 로그는 추가만 한다. 보관 표로 옮기는 작업만 세션 설정 core.audit_archive = 'on'으로 지울 수 있다.
create function core.admin_audit_logs_append_only() returns trigger
language plpgsql as $$
begin
  if tg_op = 'DELETE' and coalesce(current_setting('core.audit_archive', true), '') = 'on' then
    return old;
  end if;
  raise exception 'admin audit logs are append-only';
end;
$$;

create trigger admin_audit_logs_append_only
  before update or delete on core.admin_audit_logs
  for each row execute function core.admin_audit_logs_append_only();

create trigger admin_audit_logs_archive_append_only
  before update or delete on core.admin_audit_logs_archive
  for each row execute function core.admin_audit_logs_append_only();

alter table core.admin_permissions enable row level security;
alter table core.admin_roles enable row level security;
alter table core.admin_role_permissions enable row level security;
alter table core.admin_user_roles enable row level security;
alter table core.admin_role_history enable row level security;
alter table core.admin_audit_logs enable row level security;
alter table core.admin_audit_logs_archive enable row level security;

-- 권한 키 목록
insert into core.admin_permissions (key, resource, action, label, is_sensitive, sort) values
  ('dashboard.view', 'dashboard', 'view', '대시보드 조회', false, 0),
  ('product.view', 'product', 'view', '상품 템플릿 조회', false, 10),
  ('product.create', 'product', 'create', '상품 템플릿 등록', false, 11),
  ('product.update', 'product', 'update', '상품 템플릿 수정', false, 12),
  ('ruleset.view', 'ruleset', 'view', '룰셋 관리 조회', false, 20),
  ('ruleset.create', 'ruleset', 'create', '룰셋 관리 등록', false, 21),
  ('ruleset.update', 'ruleset', 'update', '룰셋 관리 수정', false, 22),
  ('competition.view', 'competition', 'view', '대회 목록·Leaderboard 조회', false, 30),
  ('competition.create', 'competition', 'create', '대회 목록·Leaderboard 등록', false, 31),
  ('competition.execute', 'competition', 'execute', '대회 목록·Leaderboard 실행', false, 35),
  ('schedule.view', 'schedule', 'view', '스케줄 관리(휴장일 포함) 조회', false, 40),
  ('schedule.create', 'schedule', 'create', '스케줄 관리(휴장일 포함) 등록', false, 41),
  ('schedule.update', 'schedule', 'update', '스케줄 관리(휴장일 포함) 수정', false, 42),
  ('schedule.delete', 'schedule', 'delete', '스케줄 관리(휴장일 포함) 삭제', false, 43),
  ('schedule.execute', 'schedule', 'execute', '스케줄 관리(휴장일 포함) 실행', false, 45),
  ('hedge_review.view', 'hedge_review', 'view', '양방향 거래 검토 조회', false, 50),
  ('hedge_review.update', 'hedge_review', 'update', '양방향 거래 검토 수정', false, 52),
  ('hedge_review.approve', 'hedge_review', 'approve', '양방향 거래 검토 승인', true, 54),
  ('member.view', 'member', 'view', '회원 목록·상세 조회', false, 60),
  ('member.create', 'member', 'create', '회원 목록·상세 등록', false, 61),
  ('member.update', 'member', 'update', '회원 목록·상세 수정', false, 62),
  ('member.execute', 'member', 'execute', '회원 목록·상세 실행', true, 65),
  ('member.export', 'member', 'export', '회원 목록·상세 다운로드', false, 66),
  ('member_pii.view', 'member_pii', 'view', '회원 개인정보 보기(이메일·전화·지갑·계좌) 조회', true, 70),
  ('partner_member.view', 'partner_member', 'view', '제휴사 회원 조회', false, 80),
  ('partner_member.create', 'partner_member', 'create', '제휴사 회원 등록', false, 81),
  ('partner_member.execute', 'partner_member', 'execute', '제휴사 회원 실행', false, 85),
  ('trading_account.view', 'trading_account', 'view', '계좌 관리 조회', false, 90),
  ('trading_account.execute', 'trading_account', 'execute', '계좌 관리 실행', true, 95),
  ('violation.view', 'violation', 'view', '규정 위반 이력 조회', false, 100),
  ('revenue.view', 'revenue', 'view', '매출 현황 조회', false, 110),
  ('revenue.export', 'revenue', 'export', '매출 현황 다운로드', false, 116),
  ('order.view', 'order', 'view', '전체구매/결제이력 조회', false, 120),
  ('order.export', 'order', 'export', '전체구매/결제이력 다운로드', false, 126),
  ('wallet_tx.view', 'wallet_tx', 'view', '입출금 내역·승인 조회', false, 130),
  ('wallet_tx.approve', 'wallet_tx', 'approve', '입출금 내역·승인 승인', true, 134),
  ('wallet_tx.export', 'wallet_tx', 'export', '입출금 내역·승인 다운로드', false, 136),
  ('payout.view', 'payout', 'view', '펀디드 출금이력 조회', false, 140),
  ('payout.approve', 'payout', 'approve', '펀디드 출금이력 승인', true, 144),
  ('ib_partner.view', 'ib_partner', 'view', 'IB 파트너 관리 조회', false, 150),
  ('ib_partner.create', 'ib_partner', 'create', 'IB 파트너 관리 등록', false, 151),
  ('ib_partner.update', 'ib_partner', 'update', 'IB 파트너 관리 수정', false, 152),
  ('ib_network.view', 'ib_network', 'view', '네트워크 및 조직도 관리 조회', false, 160),
  ('ib_network.update', 'ib_network', 'update', '네트워크 및 조직도 관리 수정', true, 162),
  ('ib_commission.view', 'ib_commission', 'view', '커미션 상세·플로우 조회', false, 170),
  ('ib_commission.export', 'ib_commission', 'export', '커미션 상세·플로우 다운로드', false, 176),
  ('ib_rate.view', 'ib_rate', 'view', '커미션 비율·마케팅 비율 조회', false, 180),
  ('ib_rate.update', 'ib_rate', 'update', '커미션 비율·마케팅 비율 수정', true, 182),
  ('notice.view', 'notice', 'view', '공지사항 조회', false, 190),
  ('notice.create', 'notice', 'create', '공지사항 등록', false, 191),
  ('notice.update', 'notice', 'update', '공지사항 수정', false, 192),
  ('notice.delete', 'notice', 'delete', '공지사항 삭제', false, 193),
  ('popup.view', 'popup', 'view', '마케팅 팝업 관리 조회', false, 200),
  ('popup.create', 'popup', 'create', '마케팅 팝업 관리 등록', false, 201),
  ('popup.update', 'popup', 'update', '마케팅 팝업 관리 수정', false, 202),
  ('popup.delete', 'popup', 'delete', '마케팅 팝업 관리 삭제', false, 203),
  ('reward.view', 'reward', 'view', '리워드/래퍼럴 관리 조회', false, 210),
  ('reward.update', 'reward', 'update', '리워드/래퍼럴 관리 수정', false, 212),
  ('reward.approve', 'reward', 'approve', '리워드/래퍼럴 관리 승인', true, 214),
  ('coupon.view', 'coupon', 'view', '쿠폰 관리 조회', false, 220),
  ('coupon.create', 'coupon', 'create', '쿠폰 관리 등록', false, 221),
  ('coupon.update', 'coupon', 'update', '쿠폰 관리 수정', false, 222),
  ('coupon.delete', 'coupon', 'delete', '쿠폰 관리 삭제', false, 223),
  ('demo_option.view', 'demo_option', 'view', '데모 계정 관리 조회', false, 230),
  ('demo_option.update', 'demo_option', 'update', '데모 계정 관리 수정', false, 232),
  ('inquiry.view', 'inquiry', 'view', '문의하기 조회', false, 240),
  ('inquiry.create', 'inquiry', 'create', '문의하기 등록', false, 241),
  ('inquiry.update', 'inquiry', 'update', '문의하기 수정', false, 242),
  ('inquiry.delete', 'inquiry', 'delete', '문의하기 삭제', false, 243),
  ('faq.view', 'faq', 'view', 'FAQ 조회', false, 250),
  ('faq.create', 'faq', 'create', 'FAQ 등록', false, 251),
  ('faq.update', 'faq', 'update', 'FAQ 수정', false, 252),
  ('faq.delete', 'faq', 'delete', 'FAQ 삭제', false, 253),
  ('email.view', 'email', 'view', '이메일/알림 관리 조회', false, 260),
  ('email.create', 'email', 'create', '이메일/알림 관리 등록', false, 261),
  ('email.update', 'email', 'update', '이메일/알림 관리 수정', false, 262),
  ('email.delete', 'email', 'delete', '이메일/알림 관리 삭제', false, 263),
  ('email.execute', 'email', 'execute', '이메일/알림 관리 실행', true, 265),
  ('email.export', 'email', 'export', '이메일/알림 관리 다운로드', false, 266),
  ('mt4_login.view', 'mt4_login', 'view', '계좌 관리(MT4 번호) 조회', false, 270),
  ('mt4_login.create', 'mt4_login', 'create', '계좌 관리(MT4 번호) 등록', false, 271),
  ('mt4_login.delete', 'mt4_login', 'delete', '계좌 관리(MT4 번호) 삭제', false, 273),
  ('fee_setting.view', 'fee_setting', 'view', '수익 분배 / 출금 수수료 설정 조회', false, 280),
  ('fee_setting.update', 'fee_setting', 'update', '수익 분배 / 출금 수수료 설정 수정', true, 282),
  ('krw_setting.view', 'krw_setting', 'view', '원화 입출금 설정 조회', false, 290),
  ('krw_setting.update', 'krw_setting', 'update', '원화 입출금 설정 수정', true, 292),
  ('system.view', 'system', 'view', '시스템 설정(지원 언어·Worker 상태) 조회', false, 300),
  ('system.update', 'system', 'update', '시스템 설정(지원 언어·Worker 상태) 수정', false, 302),
  ('admin_role.view', 'admin_role', 'view', '권한 관리 조회', false, 310),
  ('admin_role.create', 'admin_role', 'create', '권한 관리 등록', true, 311),
  ('admin_role.update', 'admin_role', 'update', '권한 관리 수정', true, 312),
  ('admin_role.delete', 'admin_role', 'delete', '권한 관리 삭제', true, 313),
  ('admin_account.view', 'admin_account', 'view', '관리자 계정 조회', false, 320),
  ('admin_account.create', 'admin_account', 'create', '관리자 계정 등록', true, 321),
  ('admin_account.update', 'admin_account', 'update', '관리자 계정 수정', true, 322),
  ('admin_account.execute', 'admin_account', 'execute', '관리자 계정 실행', true, 325),
  ('audit_log.view', 'audit_log', 'view', '감사 로그 조회', false, 330),
  ('audit_log.export', 'audit_log', 'export', '감사 로그 다운로드', false, 336);

-- 기본 역할: 슈퍼관리자(시스템, 고정) + 예시 역할 7개 (이름·권한은 화면에서 바꿀 수 있음)
insert into core.admin_roles (code, name, description, is_system) values
  ('super_admin', '슈퍼관리자', '모든 권한과 역할·관리자 계정 관리. 수정·삭제할 수 없음', true);

insert into core.admin_roles (code, name, description) values ('operations', '운영 관리자', '상품·대회·스케줄·계좌 조작·공지·FAQ·문의·메일 운영. 돈 승인·수수료·권한 관리는 제외');
insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k from core.admin_roles r, unnest(array[
  'competition.create',
  'competition.execute',
  'competition.view',
  'coupon.create',
  'coupon.delete',
  'coupon.update',
  'coupon.view',
  'dashboard.view',
  'demo_option.update',
  'demo_option.view',
  'email.create',
  'email.delete',
  'email.execute',
  'email.export',
  'email.update',
  'email.view',
  'faq.create',
  'faq.delete',
  'faq.update',
  'faq.view',
  'inquiry.create',
  'inquiry.delete',
  'inquiry.update',
  'inquiry.view',
  'member.update',
  'member.view',
  'mt4_login.create',
  'mt4_login.delete',
  'mt4_login.view',
  'notice.create',
  'notice.delete',
  'notice.update',
  'notice.view',
  'order.view',
  'popup.create',
  'popup.delete',
  'popup.update',
  'popup.view',
  'product.create',
  'product.update',
  'product.view',
  'ruleset.create',
  'ruleset.update',
  'ruleset.view',
  'schedule.create',
  'schedule.delete',
  'schedule.execute',
  'schedule.update',
  'schedule.view',
  'system.view',
  'trading_account.execute',
  'trading_account.view',
  'violation.view'
]) as k where r.code = 'operations';

insert into core.admin_roles (code, name, description) values ('finance', '재무 담당', '매출·결제·입출금·펀디드 출금 조회와 승인, 수수료·원화 입출금 설정');
insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k from core.admin_roles r, unnest(array[
  'dashboard.view',
  'fee_setting.update',
  'fee_setting.view',
  'ib_commission.view',
  'krw_setting.update',
  'krw_setting.view',
  'member.view',
  'order.export',
  'order.view',
  'payout.approve',
  'payout.view',
  'revenue.export',
  'revenue.view',
  'reward.view',
  'trading_account.view',
  'wallet_tx.approve',
  'wallet_tx.export',
  'wallet_tx.view'
]) as k where r.code = 'finance';

insert into core.admin_roles (code, name, description) values ('risk', '리스크 담당', '계좌 조작(청산·읽기 전용·펀디드 발급), 규정 위반, 양방향 거래 검토, 대회 판정');
insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k from core.admin_roles r, unnest(array[
  'competition.execute',
  'competition.view',
  'dashboard.view',
  'hedge_review.approve',
  'hedge_review.update',
  'hedge_review.view',
  'member.view',
  'order.view',
  'trading_account.execute',
  'trading_account.view',
  'violation.view'
]) as k where r.code = 'risk';

insert into core.admin_roles (code, name, description) values ('cs', 'CS 담당', '회원 조회·수정, 문의 답변, 공지·FAQ. 정지·탈퇴·돈 승인·다운로드는 제외');
insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k from core.admin_roles r, unnest(array[
  'dashboard.view',
  'faq.create',
  'faq.delete',
  'faq.update',
  'faq.view',
  'inquiry.create',
  'inquiry.delete',
  'inquiry.update',
  'inquiry.view',
  'member.update',
  'member.view',
  'member_pii.view',
  'notice.create',
  'notice.delete',
  'notice.update',
  'notice.view',
  'order.view',
  'payout.view',
  'trading_account.view',
  'wallet_tx.view'
]) as k where r.code = 'cs';

insert into core.admin_roles (code, name, description) values ('marketing', '마케팅', '리워드·쿠폰·팝업·공지, IB 커미션 조회. 비율 수정·돈 승인은 제외');
insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k from core.admin_roles r, unnest(array[
  'coupon.create',
  'coupon.delete',
  'coupon.update',
  'coupon.view',
  'dashboard.view',
  'email.create',
  'email.update',
  'email.view',
  'ib_commission.view',
  'notice.create',
  'notice.delete',
  'notice.update',
  'notice.view',
  'popup.create',
  'popup.delete',
  'popup.update',
  'popup.view',
  'reward.approve',
  'reward.update',
  'reward.view'
]) as k where r.code = 'marketing';

insert into core.admin_roles (code, name, description) values ('affiliate', '제휴 관리자', 'IB 파트너·네트워크 재배치·커미션·커미션/마케팅 비율, 제휴사 회원. 입출금 승인·회원 정지·권한 관리는 제외');
insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k from core.admin_roles r, unnest(array[
  'dashboard.view',
  'ib_commission.export',
  'ib_commission.view',
  'ib_network.update',
  'ib_network.view',
  'ib_partner.create',
  'ib_partner.update',
  'ib_partner.view',
  'ib_rate.update',
  'ib_rate.view',
  'member.view',
  'partner_member.create',
  'partner_member.execute',
  'partner_member.view'
]) as k where r.code = 'affiliate';

insert into core.admin_roles (code, name, description) values ('auditor', '감사(읽기 전용)', '모든 메뉴 조회와 감사 로그. 변경은 할 수 없음');
insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k from core.admin_roles r, unnest(array[
  'admin_account.view',
  'admin_role.view',
  'audit_log.view',
  'competition.view',
  'coupon.view',
  'dashboard.view',
  'demo_option.view',
  'email.view',
  'faq.view',
  'fee_setting.view',
  'hedge_review.view',
  'ib_commission.view',
  'ib_network.view',
  'ib_partner.view',
  'ib_rate.view',
  'inquiry.view',
  'krw_setting.view',
  'member.view',
  'mt4_login.view',
  'notice.view',
  'order.view',
  'partner_member.view',
  'payout.view',
  'popup.view',
  'product.view',
  'revenue.view',
  'reward.view',
  'ruleset.view',
  'schedule.view',
  'system.view',
  'trading_account.view',
  'violation.view',
  'wallet_tx.view'
]) as k where r.code = 'auditor';

-- 지금 관리자(ADMIN)는 모두 슈퍼관리자로 옮긴다 → 배포 직후에는 아무것도 달라지지 않는다.
insert into core.admin_user_roles (user_id, role_id)
select u.id, r.id from core.users u cross join core.admin_roles r
where u.role = 'ADMIN' and r.code = 'super_admin';
