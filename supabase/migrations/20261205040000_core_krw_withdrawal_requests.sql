-- 원화(KRW) 출금 2단계: 신청·취소·승인·반려 (2026-12-05 사용자 결정)
--
-- 원화 출금도 core.withdrawal_requests 한 표에 둔다 (웹 거래 내역·백오피스 승인 목록·대시보드 합계가 그대로 동작).
--   method = 'KRW' 이면 network·wallet_address는 비우고 받는 은행 계좌·원화 견적 열을 채운다.
--
-- 흐름
--   신청  : 회원이 USDT 금액과 받을 은행 계좌를 넣으면 그 순간 환율로 받을 원화(payout_krw)를 계산해 고정한다.
--           USDT 출금과 같이 지갑에서 바로 빼서 묶어 둔다 (REQUESTED).
--   취소  : 관리자 처리 전(REQUESTED)이면 회원이 취소 → CANCELLED, 지갑으로 되돌림
--   승인  : 관리자가 은행에서 payout_krw를 송금한 뒤 송금 시각(sent_at)을 넣는다 → APPROVED
--   반려  : 사유 필수 → REJECTED, 지갑으로 되돌림
--   원장  : 승인 때 차) WITHDRAWAL_PENDING (신청 USDT) / 대) ASSET:BANK_KRW (신청 − 수수료), REVENUE:KRW_WITHDRAWAL_FEE (수수료)
--           fee 열 = 수수료 USDT (신청 USDT × 수수료율)

alter table core.withdrawal_requests
  add column method text not null default 'USDT' check (method in ('USDT', 'KRW')),
  alter column network drop not null,
  alter column wallet_address drop not null,
  -- 받는 계좌 (회원 본인 명의)
  add column bank_name       text,
  add column account_number  text,            -- 숫자만
  add column account_holder  text,
  -- 신청 때 고정한 견적: 받을 원화 = ⌊(환산 원화 − 수수료) / 내림 단위⌋ × 내림 단위
  add column payout_krw      bigint check (payout_krw > 0),
  add column krw_converted   bigint,
  add column krw_fee         bigint,
  add column base_rate       numeric(18, 4),
  add column applied_rate    numeric(18, 2),
  add column rate_source     text,            -- UPBIT | MANUAL
  add column markdown_pct    numeric(6, 2),
  add column fee_pct         numeric(6, 2),
  add column round_unit      integer,
  -- 처리
  add column sent_at         timestamptz,     -- 관리자가 은행에서 송금한 시각
  add column admin_memo      text,
  add column cancelled_at    timestamptz;

alter table core.withdrawal_requests drop constraint withdrawal_requests_status_check;
alter table core.withdrawal_requests add constraint withdrawal_requests_status_check
  check (status in ('REQUESTED', 'APPROVED', 'REJECTED', 'CANCELLED'));

alter table core.withdrawal_requests add constraint withdrawal_requests_usdt_address
  check (method <> 'USDT' or (network is not null and wallet_address is not null));
alter table core.withdrawal_requests add constraint withdrawal_requests_krw_quote
  check (method <> 'KRW' or (
    bank_name is not null and account_number is not null and account_holder is not null
    and payout_krw is not null and applied_rate is not null
  ));

-- 회원이 마지막으로 쓴 원화 출금 계좌 (다음 신청 때 자동으로 채움, 회원당 1개)
create table core.user_bank_accounts (
  user_id        uuid primary key references core.users (id) on delete cascade,
  bank_name      text not null,
  account_number text not null,
  account_holder text not null,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);
alter table core.user_bank_accounts enable row level security;

create trigger user_bank_accounts_set_updated_at
  before update on core.user_bank_accounts
  for each row execute function core.set_updated_at();

insert into core.ledger_accounts (code, name, account_type, description) values
  ('REVENUE:KRW_WITHDRAWAL_FEE', '원화 출금 수수료 수입', 'REVENUE', '원화 출금 때 받은 수수료 (USDT)')
on conflict (code) do nothing;
