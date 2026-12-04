-- 계좌 간 양방향(반대 방향) 거래 점검 (2026-12-04 사용자 결정, 1단계: 기록만)
--
-- 대회가 끝나 기존 룰로 합격(PASSED)한 챌린지 계좌의 거래를, 같은 시기 다른 챌린지 계좌의 거래와 비교한다.
-- 짝 = 같은 심볼('.' 뒤 접미사 무시: .ce·.ao·.cm 등)·반대 방향(Buy↔Sell)·진입 시각 차이 5초 이내·같은 수량.
-- 가산점 = 청산 시각도 5초 이내, 한쪽 수익과 다른 쪽 손실이 비슷한 크기.
-- 연관 근거 = 같은 회원, 같은 로그인 IP(core.login_history), 추천 관계(member_relations.sponsor_id).
-- 양방향 규칙만으로 시스템이 계좌 상태를 바꾸지 않는다. 결정은 관리자가 백오피스에서 한다 (3단계).

-- 점검한 계좌 (짝이 없어도 한 줄). 계좌당 한 번.
create table core.hedge_checks (
  account_id           uuid primary key references core.trading_accounts (id) on delete cascade,
  challenge_id         text references core.challenges (id),
  user_id              uuid references core.users (id) on delete set null,
  period_start         timestamptz,
  period_end           timestamptz,
  pairs_count          integer not null default 0,
  counterpart_accounts integer not null default 0,
  -- 점검 전에 MT4에서 거래 내역을 새로 받은 상대 후보 계좌 수 (성공·실패)
  refreshed_ok         integer not null default 0,
  refreshed_failed     integer not null default 0,
  review_id            uuid,
  checked_at           timestamptz not null default now()
);
alter table core.hedge_checks enable row level security;

-- 검토 건: 짝이 1건 이상인 계좌마다 하나.
-- status: OPEN(검토 대기) · INFO_REQUESTED(소명 요청) · CLEARED(혐의 없음) · CONFIRMED(위반 확정)
-- mode: SHADOW(1단계, 계좌 상태에 영향 없음) · HOLD(2단계부터, 합격 보류)
create table core.hedge_reviews (
  id                   uuid primary key default gen_random_uuid(),
  account_id           uuid not null unique references core.trading_accounts (id) on delete cascade,
  challenge_id         text references core.challenges (id),
  user_id              uuid references core.users (id) on delete set null,
  status               text not null default 'OPEN'
    check (status in ('OPEN', 'INFO_REQUESTED', 'CLEARED', 'CONFIRMED')),
  mode                 text not null default 'SHADOW' check (mode in ('SHADOW', 'HOLD')),
  pairs_count          integer not null default 0,
  counterpart_accounts integer not null default 0,
  same_user            boolean not null default false,
  same_ip              boolean not null default false,
  referral             boolean not null default false,
  decided_by           uuid references core.users (id),
  decided_at           timestamptz,
  decision_reason      text,
  member_note          text,
  created_at           timestamptz not null default now(),
  updated_at           timestamptz not null default now()
);
create index hedge_reviews_status_idx on core.hedge_reviews (status, created_at);
alter table core.hedge_reviews enable row level security;

alter table core.hedge_checks
  add constraint hedge_checks_review_fk foreign key (review_id) references core.hedge_reviews (id) on delete set null;

-- 짝 거래 (점검 시점의 값 그대로)
create table core.hedge_review_pairs (
  id                   bigint generated always as identity primary key,
  review_id            uuid not null references core.hedge_reviews (id) on delete cascade,
  account_id           uuid not null references core.trading_accounts (id) on delete cascade,
  mt4_order            bigint not null,
  counter_account_id   uuid not null references core.trading_accounts (id) on delete cascade,
  counter_mt4_order    bigint not null,
  counter_user_id      uuid references core.users (id) on delete set null,
  counter_challenge_id text,
  symbol               text,
  volume               numeric(18, 4),
  action               text not null,
  counter_action       text not null,
  open_time            timestamptz,
  counter_open_time    timestamptz,
  close_time           timestamptz,
  counter_close_time   timestamptz,
  profit               numeric(18, 2),
  counter_profit       numeric(18, 2),
  open_diff_seconds    numeric(10, 3) not null,
  close_diff_seconds   numeric(10, 3),
  close_match          boolean not null default false,
  pnl_match            boolean not null default false,
  -- 연관 근거: {"same_user": bool, "same_ips": [..], "referral": "SPONSOR"|"SPONSORED"|null}
  evidence             jsonb not null default '{}'::jsonb,
  created_at           timestamptz not null default now(),
  unique (review_id, mt4_order, counter_account_id, counter_mt4_order)
);
create index hedge_review_pairs_review_idx on core.hedge_review_pairs (review_id);
alter table core.hedge_review_pairs enable row level security;

-- 진입 시각으로 다른 계좌의 거래를 찾는다
create index trading_account_trades_open_time_idx
  on core.trading_account_trades (open_time) where action in ('BUY', 'SELL');
