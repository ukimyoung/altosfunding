-- 펀디드 수익 출금(Payout) 1단계: 테이블·원장 계정·설정값
--
-- 흐름 (기존 서버와 같음, 2026-11-29 사용자 결정)
--   1) 신청: 회원이 웹 Funded 화면에서 'Request Payout' → 열린 포지션 없음 확인 → MT4 ReadOnly
--      → 계좌 PENDING_PAYOUT → 잠긴 뒤 MT4 잔고로 수익(잔고 − 자본금) 전액을 서버가 계산해 REQUESTED로 저장.
--   2) 승인: 관리자 승인 → APPROVED + Worker 지급 작업.
--   3) 지급: Worker가 MT4 잔고에서 수익 전액 차감(mt4_ticket 기록) → 한 트랜잭션으로 통합 지갑 적립·원장·EXECUTED
--      → ReadOnly 해제·계좌 ACTIVE. MT4 차감이 끝내 실패하면 FAILED(관리자가 다시 승인하거나 거절).
--   4) 거절: REQUESTED·FAILED만. ReadOnly 유지 + 계좌 INACTIVE (관리자가 '거래 재개'로 풀어 줌).
--
-- 금액
--   gross_profit  = 신청 때 MT4 잔고 − 자본금 (> 0)
--   trader_share  = gross_profit × profit_split_pct / 100 (소수 둘째 자리 반올림)
--   fee           = 0 (수익 출금에는 수수료 없음. 지갑에서 외부로 출금할 때만 수수료)
--   amount        = trader_share − fee = 통합 지갑에 들어가는 금액
--   회사 몫(gross_profit − trader_share)은 원장에 넣지 않는다. 펀디드 매출은 이 표의 EXECUTED 건으로 집계한다.
--
-- 분개 (지급 실행 때)
--   차) EXPENSE:FUNDED_PAYOUT (trader_share) / 대) LIABILITY:USER_WALLET (amount)
--
-- 번호는 입금·출금 요청과 같은 시퀀스를 쓴다 (백오피스 입출금 승인 목록에 함께 나오므로 겹치지 않게).

insert into core.ledger_accounts (code, name, account_type, description) values
  ('EXPENSE:FUNDED_PAYOUT', '펀디드 수익 지급 비용', 'EXPENSE', '펀디드 계좌 수익 출금으로 회원 지갑에 적립한 트레이더 몫')
on conflict (code) do nothing;

create table core.payout_requests (
  id                  bigint primary key default nextval('core.wallet_request_id_seq'),
  account_id          uuid not null references core.trading_accounts (id),
  user_id             uuid not null references core.users (id),
  mt4_login           bigint not null,
  -- 금액 근거: 신청 때(ReadOnly 건 뒤) 읽은 MT4 잔고와 계좌 자본금
  capital             numeric(18, 2) not null,
  balance_at_request  numeric(18, 2) not null,
  gross_profit        numeric(18, 2) not null check (gross_profit > 0),
  profit_split_pct    numeric(9, 4) not null check (profit_split_pct >= 0 and profit_split_pct <= 100),
  trader_share        numeric(18, 2) not null check (trader_share >= 0),
  fee                 numeric(18, 2) not null default 0 check (fee >= 0),
  amount              numeric(18, 2) not null check (amount >= 0),
  currency            text not null default 'USDT',
  -- 웹 호환용 (지금은 빈 값. 지급처는 통합 지갑)
  network             text,
  wallet_address      text,
  status              text not null default 'REQUESTED'
                        check (status in ('REQUESTED', 'APPROVED', 'EXECUTED', 'REJECTED', 'FAILED')),
  approved_by         uuid references core.users (id) on delete set null,
  approved_at         timestamptz,
  rejected_by         uuid references core.users (id) on delete set null,
  rejected_at         timestamptz,
  rejected_reason     text,
  -- MT4 잔고 차감 기록 (재시도 때 두 번 빼지 않도록 먼저 남긴다)
  mt4_ticket          bigint,
  mt4_deducted_at     timestamptz,
  executed_at         timestamptz,
  wallet_tx_id        bigint references core.wallet_transactions (id),
  journal_entry_id    bigint references core.journal_entries (id),
  last_error          text,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  constraint payout_requests_split check (trader_share <= gross_profit),
  constraint payout_requests_amount check (amount = trader_share - fee)
);

-- 계좌당 진행 중(신청·승인·지급 실패) 신청은 1건만
create unique index payout_requests_open_per_account
  on core.payout_requests (account_id) where status in ('REQUESTED', 'APPROVED', 'FAILED');
create index payout_requests_user_idx on core.payout_requests (user_id, created_at desc);
create index payout_requests_account_idx on core.payout_requests (account_id, created_at desc);
create index payout_requests_status_idx on core.payout_requests (status, created_at);
-- 펀디드 매출·누적 정산액·출금 주기(마지막 지급 시각) 조회
create index payout_requests_executed_idx on core.payout_requests (executed_at) where status = 'EXECUTED';
alter table core.payout_requests enable row level security;

create trigger payout_requests_set_updated_at
  before update on core.payout_requests
  for each row execute function core.set_updated_at();

-- 상태 변경 이력 (백오피스 '펀디드 출금이력' 상세)
create table core.payout_request_history (
  id                 bigint generated always as identity primary key,
  payout_request_id  bigint not null references core.payout_requests (id),
  from_status        text,
  to_status          text not null,
  -- 처리한 관리자 (회원 신청·Worker면 null)
  actor_id           uuid references core.users (id) on delete set null,
  note               text,
  created_at         timestamptz not null default now()
);

create index payout_request_history_request_idx on core.payout_request_history (payout_request_id, created_at);
alter table core.payout_request_history enable row level security;

-- 트레이딩 보너스는 지급 완료(EXECUTED) 때 만든다 (보너스 비율 0이면 만들지 않음).
alter table core.trading_bonus_records
  add constraint trading_bonus_records_payout_request_fkey
  foreign key (payout_request_id) references core.payout_requests (id);

-- 최소 출금 금액(수익 기준, USDT). 0이면 검사하지 않는다. 백오피스 '수익 분배 설정'에서 바꾼다.
insert into core.platform_config (scope, key, value, description) values
  ('PAYOUT', 'min_payout_amount', '0', '펀디드 수익 출금 최소 금액 (USDT, 분배 전 수익 기준). 0이면 제한 없음')
on conflict (scope, key) do nothing;

comment on column core.products.payout_period_days is
  '펀디드 출금 주기(일). 펀디드 계좌 시작 또는 마지막 지급 완료 후 이 일수가 지나야 다시 출금 신청 가능. 0이면 제한 없음';
