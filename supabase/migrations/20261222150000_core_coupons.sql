-- 할인 쿠폰: 백오피스 '운영 관리 > 마케팅 관리 > 쿠폰 관리', 웹 챌린지 결제 창의 할인 코드 (2026-12-22 사용자 결정)
--
-- 규칙
-- - 발행 주체: COMPANY(회사 발행, 할인만) · PARTNER(담당 파트너 발행, 할인 + 파트너 커미션)
-- - 쿠폰 할인 = 상품 판매가(할인 중이면 할인가) × 수량 × 할인율. 이미 할인 중인 상품에도 쓸 수 있다.
-- - 파트너 커미션 = 쿠폰까지 뺀 실제 결제 금액 × 커미션율. 결제와 같은 트랜잭션에서 바로 적립한다.
--   같은 주문에 IB 차등 커미션도 따로 지급한다 (기준 금액은 똑같이 실제 결제 금액).
-- - 적용 대상: STARTER · PROFESSIONAL · ELITE · PRIME. 비우면 전체 상품.
-- - 유효 기간은 한국 날짜로 저장한다 (시작일 00:00 ~ 종료일 23:59:59, 한국 시간).
-- - 회원 1명당 1회. 계좌가 모두 발급 실패로 환불된 주문은 사용 횟수에서 빼고 다시 쓸 수 있다.
-- - 환불되면 환불 비율만큼 파트너 커미션을 회수한다. 지갑이 모자라면 마이너스가 되고 그동안 출금이 막힌다 (IB 커미션과 같음).
--
-- 분개
--   적립: 차) EXPENSE:COUPON_COMMISSION / 대) LIABILITY:USER_WALLET (담당 파트너)
--   회수: 차) LIABILITY:USER_WALLET (담당 파트너) / 대) EXPENSE:COUPON_COMMISSION
-- 쿠폰 할인액은 분개하지 않는다. 매출(REVENUE:CHALLENGE_SALES)은 지금처럼 실제 결제 금액으로 잡힌다.
--
-- 메뉴 권한(coupon.view·create·update·delete)은 20261206010000_core_admin_rbac.sql에 이미 있다.

insert into core.ledger_accounts (code, name, account_type, description) values
  ('EXPENSE:COUPON_COMMISSION', '쿠폰 파트너 커미션 비용', 'EXPENSE', '담당 파트너 쿠폰으로 챌린지를 결제했을 때 파트너에게 적립한 커미션 (회수분 차감)')
on conflict (code) do nothing;

create table core.coupons (
  id                bigint generated always as identity primary key,
  code              text not null unique check (code ~ '^[A-Z0-9_-]{3,30}$'),
  name              text not null check (char_length(name) between 1 and 100),
  issuer_type       text not null check (issuer_type in ('COMPANY', 'PARTNER')),
  partner_id        uuid references core.users (id),
  discount_rate     numeric(5, 4) not null check (discount_rate > 0 and discount_rate <= 1),
  commission_rate   numeric(5, 4) not null default 0 check (commission_rate >= 0 and commission_rate <= 1),
  applicable_tiers  text[] not null default '{}'
                      check (applicable_tiers <@ array['STARTER', 'PROFESSIONAL', 'ELITE', 'PRIME']),
  max_uses          integer not null check (max_uses > 0),
  used_count        integer not null default 0 check (used_count >= 0),
  valid_from        date not null,
  valid_until       date not null,
  is_active         boolean not null default true,
  note              text check (note is null or char_length(note) <= 500),
  created_by        uuid references core.users (id) on delete set null,
  updated_by        uuid references core.users (id) on delete set null,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  constraint coupons_period_check check (valid_from <= valid_until),
  constraint coupons_used_within_max_check check (used_count <= max_uses),
  constraint coupons_issuer_check check (
    (issuer_type = 'COMPANY' and partner_id is null and commission_rate = 0)
    or (issuer_type = 'PARTNER' and partner_id is not null and commission_rate > 0)
  )
);

comment on table core.coupons is '할인 쿠폰 (백오피스 쿠폰 관리)';
comment on column core.coupons.discount_rate is '할인율. 0.1 = 10%';
comment on column core.coupons.commission_rate is '담당 파트너 커미션율. 0.05 = 5%. 회사 발행은 0';
comment on column core.coupons.applicable_tiers is '적용 대상. 빈 배열이면 전체 상품';
comment on column core.coupons.used_count is '사용 횟수. 전액 환불된 주문은 뺀다';
comment on column core.coupons.valid_from is '사용 시작일 (한국 날짜, 그날 00:00부터)';
comment on column core.coupons.valid_until is '사용 종료일 (한국 날짜, 그날 23:59:59까지)';

create index coupons_partner_idx on core.coupons (partner_id, created_at desc) where partner_id is not null;
create index coupons_created_idx on core.coupons (created_at desc);
alter table core.coupons enable row level security;

create trigger coupons_set_updated_at
  before update on core.coupons
  for each row execute function core.set_updated_at();

-- 쿠폰을 쓴 주문 1건 = 1행. 비율·담당 파트너는 결제 시점 값을 남긴다(스냅샷).
create table core.coupon_usages (
  id                        bigint generated always as identity primary key,
  coupon_id                 bigint not null references core.coupons (id),
  user_id                   uuid not null references core.users (id),
  order_id                  text not null unique references core.challenge_orders (id),
  original_amount           numeric(18, 2) not null check (original_amount >= 0),  -- 쿠폰 적용 전 (상품 할인가 × 수량)
  discount_rate             numeric(5, 4) not null,
  discount_amount           numeric(18, 2) not null check (discount_amount >= 0),
  final_amount              numeric(18, 2) not null check (final_amount >= 0),     -- 실제 결제 금액
  partner_id                uuid references core.users (id),
  commission_rate           numeric(5, 4) not null default 0,
  commission_amount         numeric(18, 2) not null default 0 check (commission_amount >= 0),
  wallet_tx_id              bigint references core.wallet_transactions (id),
  journal_entry_id          bigint references core.journal_entries (id),
  -- USED(정상, 일부 환불 포함) → REFUNDED(주문의 계좌가 모두 환불됨)
  status                    text not null default 'USED' check (status in ('USED', 'REFUNDED')),
  refunded_amount           numeric(18, 2) not null default 0 check (refunded_amount >= 0),
  refunded_discount_amount  numeric(18, 2) not null default 0 check (refunded_discount_amount >= 0),
  clawed_back_amount        numeric(18, 2) not null default 0 check (clawed_back_amount >= 0),
  refunded_at               timestamptz,
  created_at                timestamptz not null default now(),
  updated_at                timestamptz not null default now(),
  constraint coupon_usages_sum_check check (original_amount = discount_amount + final_amount),
  constraint coupon_usages_refund_check check (
    refunded_amount <= final_amount
    and refunded_discount_amount <= discount_amount
    and clawed_back_amount <= commission_amount
  )
);

-- 회원 1명당 1회 (전액 환불된 사용은 세지 않는다)
create unique index coupon_usages_once_idx on core.coupon_usages (coupon_id, user_id) where status = 'USED';
create index coupon_usages_coupon_idx on core.coupon_usages (coupon_id, created_at desc);
create index coupon_usages_user_idx on core.coupon_usages (user_id);
alter table core.coupon_usages enable row level security;

create trigger coupon_usages_set_updated_at
  before update on core.coupon_usages
  for each row execute function core.set_updated_at();

-- 주문: discount_amount는 상품 자체 할인(원가 − 할인가)이고, 쿠폰 할인은 따로 둔다.
--   total_price = unit_price × quantity − coupon_discount_amount
alter table core.challenge_orders
  add column coupon_discount_amount numeric(18, 2) not null default 0 check (coupon_discount_amount >= 0);

comment on column core.challenge_orders.coupon_code is '결제에 쓴 쿠폰 코드 (core.coupons.code)';
comment on column core.challenge_orders.coupon_discount_amount is '쿠폰 할인액';
comment on column core.challenge_orders.unit_price is '쿠폰 적용 전 판매 단가 (할인가 반영). 계좌별 실제 결제 몫은 trading_accounts.unit_price';
