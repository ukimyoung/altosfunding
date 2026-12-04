-- 원화(KRW) 입금 2단계: 신청·승인 (2026-12-05 사용자 결정)
--
-- 원화 입금도 core.deposit_requests 한 표에 둔다 (웹 거래 내역·백오피스 승인 목록·대시보드 합계가 그대로 동작).
--   method = 'KRW' 이면 tx_hash·network는 비우고 아래 원화 견적 열을 채운다.
--
-- 흐름
--   신청  : 회원이 USDT 금액과 송금인 명을 넣으면 그 순간 환율로 원화를 계산해 고정한다 (PENDING, quote_expires_at까지)
--   만료  : 기한까지 승인되지 않으면 Worker가 EXPIRED로 바꾼다. 늦게 들어온 입금도 관리자가 승인할 수 있다.
--   취소  : 회원이 PENDING을 취소하면 CANCELLED
--   승인  : 관리자가 실제 받은 원화(received_krw)와 입금 시각(received_at)을 넣는다.
--           기한 안 + 금액 같음 → 신청한 USDT 그대로. 금액이 다르면 실제 원화로 다시 계산(신청 때 환율).
--           기한 지난 입금 → 승인 시점 환율로 다시 계산. amount는 실제 적립한 USDT로 바뀌고, 신청 금액은 requested_usdt에 남는다.
--   원장  : 차) ASSET:BANK_KRW (적립 + 수수료 환산) / 대) LIABILITY:USER_WALLET (적립), REVENUE:KRW_DEPOSIT_FEE (수수료 환산)

alter table core.deposit_requests
  add column method text not null default 'USDT' check (method in ('USDT', 'KRW')),
  alter column tx_hash drop not null,
  -- 회원이 신청한 USDT (승인 뒤 amount는 실제 적립 금액)
  add column requested_usdt  numeric(18, 2),
  -- 신청 때 고정한 견적: 입금할 원화 = 환산 금액 + 수수료
  add column krw_amount      bigint check (krw_amount > 0),
  add column krw_converted   bigint,
  add column krw_fee         bigint,
  add column base_rate       numeric(18, 4),
  add column applied_rate    numeric(18, 2),
  add column rate_source     text,            -- UPBIT | MANUAL
  add column markup_pct      numeric(6, 2),
  add column fee_pct         numeric(6, 2),
  add column sender_name     text,            -- 회원이 입력한 송금인 명 (통장에 찍히는 이름)
  add column bank_snapshot   jsonb,           -- 신청 당시 입금 계좌 {bank_name, account_number, account_holder}
  add column quote_expires_at timestamptz,
  -- 승인 때 관리자가 확인한 값과 정산 결과
  add column received_krw    bigint check (received_krw > 0),
  add column received_at     timestamptz,
  add column settled_rate    numeric(18, 2),
  add column settled_rate_basis text check (settled_rate_basis in ('QUOTE', 'CURRENT')),
  add column fee_usdt        numeric(18, 2),
  add column cancelled_at    timestamptz;

alter table core.deposit_requests drop constraint deposit_requests_status_check;
alter table core.deposit_requests add constraint deposit_requests_status_check
  check (status in ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED', 'CANCELLED'));

alter table core.deposit_requests add constraint deposit_requests_usdt_tx_hash
  check (method <> 'USDT' or tx_hash is not null);
alter table core.deposit_requests add constraint deposit_requests_krw_quote
  check (method <> 'KRW' or (
    requested_usdt is not null and krw_amount is not null and applied_rate is not null
    and sender_name is not null and quote_expires_at is not null
  ));

-- Worker 만료 처리, 회원별 진행 중 신청 찾기
create index deposit_requests_krw_open_idx on core.deposit_requests (status, quote_expires_at) where method = 'KRW';

insert into core.ledger_accounts (code, name, account_type, description) values
  ('ASSET:BANK_KRW', '원화 계좌(USDT 환산)', 'ASSET', '원화 입금으로 회사 은행 계좌에 들어온 돈 (승인 때 환율로 USDT 환산)'),
  ('REVENUE:KRW_DEPOSIT_FEE', '원화 입금 수수료 수입', 'REVENUE', '원화 입금 때 받은 수수료 (USDT 환산)')
on conflict (code) do nothing;
