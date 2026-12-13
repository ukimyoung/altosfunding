-- 펀디드 뉴스 거래 점검 3단계: 출금 신청 때 뉴스 발표 전후 거래 점검 (2026-12-14 사용자 결정)
-- 신청 순간 WAITING 행을 만들고, Worker가 그 계좌의 거래 수집이 신청 시각을 넘긴 뒤 점검한다.
-- 결과는 기록만 한다 (승인·거절을 막지 않음, 처리는 관리자 판단).

create table core.payout_news_checks (
  id bigint generated always as identity primary key,
  payout_request_id bigint not null references core.payout_requests(id) on delete cascade,
  account_id uuid not null references core.trading_accounts(id),
  -- 점검 기간: 지난 지급 완료 시각(첫 출금이면 펀디드 발급 시각) ~ 신청 시각
  period_from timestamptz not null,
  period_to timestamptz not null,
  -- 점검 때 쓴 제한 시간 (설정을 나중에 바꿔도 지난 점검은 그대로)
  before_seconds integer not null,
  after_seconds integer not null,
  status text not null default 'WAITING' check (status in ('WAITING', 'CLEAN', 'HITS')),
  -- 점검 불완전 여부와 이유 (일정 빈 주·매핑 없는 종목·시각 미정 일정·거래 수집 지연)
  complete boolean,
  incomplete_reasons jsonb not null default '[]'::jsonb,
  events_count integer not null default 0,
  trades_count integer not null default 0,
  hit_trades_count integer not null default 0,
  hits_count integer not null default 0,
  -- 걸린 거래(중복 없이)의 순손익 합계 (손익+수수료+스왑)
  hit_profit numeric(20, 2) not null default 0,
  unmapped_symbols text[] not null default '{}',
  empty_weeks date[] not null default '{}',
  unconfirmed_weeks date[] not null default '{}',
  trades_synced_at timestamptz,
  is_current boolean not null default true,
  requested_by uuid references core.users(id),   -- null = 신청 때 자동, 값 있으면 관리자 '다시 점검'
  request_reason text,
  last_error text,
  checked_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index payout_news_checks_current on core.payout_news_checks (payout_request_id) where is_current;
create index payout_news_checks_waiting on core.payout_news_checks (created_at) where status = 'WAITING';

create table core.payout_news_hits (
  id bigint generated always as identity primary key,
  check_id bigint not null references core.payout_news_checks(id) on delete cascade,
  mt4_order bigint not null,
  symbol text,
  symbol_base text not null,
  trade_type text,
  volume numeric(18, 4),
  leg text not null check (leg in ('OPEN', 'CLOSE')),
  exec_time timestamptz not null,
  close_reason text,
  trade_profit numeric(20, 2) not null default 0,
  event_id bigint not null references core.news_events(id),
  event_type_code text,
  event_name text,
  scope_code text,
  scheduled_at timestamptz not null,
  offset_seconds integer not null,   -- 체결 시각 − 발표 시각 (음수 = 발표 전)
  created_at timestamptz not null default now()
);

create index payout_news_hits_check on core.payout_news_hits (check_id);

alter table core.payout_news_checks enable row level security;
alter table core.payout_news_hits enable row level security;
