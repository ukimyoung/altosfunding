-- 펀디드 계좌 누적 대비 (2026-12-17 사용자 결정).
-- 1분 펀디드 거래 수집은 잔고·평가금액·증거금이 지난번 거래 내역을 받은 뒤로 바뀐 계좌만 orders/all을 부른다.
-- 거래 내역을 받을 때의 잔고 값을 저장해 두고 다음 수집에서 비교한다.
alter table core.trading_account_sync
  add column if not exists last_balance_key text;

comment on column core.trading_account_sync.last_balance_key is
  '마지막으로 거래 내역을 받을 때의 잔고·평가금액·증거금·크레딧 (변화 감지용, 1분 펀디드 수집)';
