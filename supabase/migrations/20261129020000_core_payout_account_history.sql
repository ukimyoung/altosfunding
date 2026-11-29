-- 펀디드 수익 출금 2단계: 계좌 상태 이력에 출금 관련 동작 추가
--   PAYOUT_REQUEST   회원 출금 신청 → 계좌 PENDING_PAYOUT (ReadOnly)
--   PAYOUT_EXECUTED  지급 완료 → 계좌 ACTIVE (3단계)
--   PAYOUT_REJECTED  관리자 거절 → 계좌 INACTIVE, ReadOnly 유지 (3단계)
alter table core.trading_account_status_history drop constraint trading_account_status_history_action_check;
alter table core.trading_account_status_history
  add constraint trading_account_status_history_action_check
  check (action in ('FREEZE', 'UNFREEZE', 'BAN', 'RULE_VIOLATION', 'EVALUATION',
                    'PAYOUT_REQUEST', 'PAYOUT_EXECUTED', 'PAYOUT_REJECTED'));
