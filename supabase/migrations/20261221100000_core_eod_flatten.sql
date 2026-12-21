-- 장 마감 전 챌린지 포지션 강제 청산 (2026-12-21 사용자 결정)
--
-- 거래일 마감(MT4 서버 자정, 겨울 07:00 KST) 뒤에는 금·지수가 약 1시간 닫혀 위반 계좌 청산이 08:00 넘어 성공한다.
-- 그래서 마감 5분 전(서버 23:55, 겨울 06:55 KST)부터 금·지수가 닫히기 전(23:58:30)까지,
-- 거래 중(ACTIVE)인 챌린지 계좌의 열린 포지션을 속도 제한을 지키며 닫는다 (app/services/eod_flatten.py, Worker).
-- 토·일 포함 매일. 계좌는 잠그지 않고, 실패해도 다시 시도하지 않는다 (위반 계좌는 기존 07:00 판정·08:05 재시도).
-- 강제 청산 체결은 거래일(최소 거래일·일일 결산 체결 수) 계산에서 뺀다: 계좌별 청산 호출 시각 구간 또는 comment로 찾는다.
--
--   eod_flatten_runs      거래일(MT4 서버 날짜)마다 1행. 하루 한 번만 돌게 하고 결과를 남긴다.
--   eod_flatten_accounts  계좌별 청산 호출 기록 (호출 시작·끝 시각 = 강제 청산 체결 구간)

create table core.eod_flatten_runs (
  trading_date date primary key,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  -- 실행 중인 Worker와 마지막 진행 시각 (Worker가 중간에 재시작되면 다른 Worker가 이어 받는다)
  claimed_by text,
  heartbeat_at timestamptz not null default now(),
  targets integer not null default 0,     -- 열린 포지션이 있어 청산할 계좌 수
  closed integer not null default 0,      -- 청산 성공
  failed integer not null default 0,      -- 청산 실패 (장 닫힘·읽기 전용·MT4 오류 등)
  skipped integer not null default 0,     -- 마감 시각까지 호출하지 못한 계좌
  result jsonb not null default '{}'::jsonb
);

comment on table core.eod_flatten_runs is '장 마감 전 챌린지 포지션 강제 청산 실행 기록 (거래일당 1행, Worker eod_flatten)';

create table core.eod_flatten_accounts (
  trading_date date not null references core.eod_flatten_runs(trading_date) on delete cascade,
  account_id uuid not null references core.trading_accounts(id),
  mt4_login bigint not null,
  started_at timestamptz not null,
  finished_at timestamptz,
  ok boolean,
  error text,
  primary key (trading_date, account_id)
);

create index eod_flatten_accounts_account_idx on core.eod_flatten_accounts (account_id, started_at);

comment on table core.eod_flatten_accounts is '장 마감 전 강제 청산 계좌별 호출 기록. 이 구간의 청산 체결은 거래일 계산에서 뺀다';

alter table core.eod_flatten_runs enable row level security;
alter table core.eod_flatten_accounts enable row level security;
