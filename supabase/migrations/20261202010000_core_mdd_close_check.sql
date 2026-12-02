-- 챌린지 Max Drawdown을 장중이 아니라 거래일 마감 때 판정한다 (2026-12-02 사용자 결정, 펀디드는 장중 판정 유지).
-- 마감(MT4 서버 자정) 직후 첫 평가금액 조회(5초 감시) 값을 그 거래일의 마감 값으로 남기고 바로 판정한다.
-- 일일 결산(close_day, 마감 + 5분)은 이 값이 있으면 그대로 써서 판정·기준선이 같은 값을 쓰게 한다.
alter table core.account_risk_state
  add column close_checked_date date,
  add column close_balance      numeric(18, 2),
  add column close_equity       numeric(18, 2);

comment on column core.account_risk_state.close_checked_date is '마감 순간 값을 기록한 거래일 (마감 판정 완료)';
comment on column core.account_risk_state.close_balance is '마감 순간 잔고';
comment on column core.account_risk_state.close_equity is '마감 순간 평가금액 (Max Drawdown 판정 값)';
