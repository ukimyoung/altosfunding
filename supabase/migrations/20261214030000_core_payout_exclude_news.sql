-- 펀디드 뉴스 거래 점검 4단계: 출금 승인 방식 (2026-12-14 사용자 결정)
-- 승인(전액) · 거절(계좌 정지) · '걸린 거래 수익 빼고 지급'
-- 빼고 지급: 걸린 거래 중 이익 난 거래의 순손익 합계(excluded_profit)를 수익에서 빼고 분배율을 적용한다.
-- MT4에서는 수익 전액(gross_profit)을 차감해 잔고를 자본금으로 되돌리고, 뺀 수익은 회사 몫으로 남는다.

alter table core.payout_requests
  add column payout_mode text not null default 'FULL' check (payout_mode in ('FULL', 'EXCLUDE_NEWS')),
  add column excluded_profit numeric(18, 2) not null default 0 check (excluded_profit >= 0),
  add column news_check_id bigint references core.payout_news_checks(id),
  add column approve_note text;

comment on column core.payout_requests.payout_mode is
  'FULL=수익 전액 기준 지급, EXCLUDE_NEWS=뉴스 거래 점검에 걸린 거래의 이익을 빼고 지급 (news_check_id = 그때 점검 결과)';
comment on column core.payout_requests.excluded_profit is
  '지급 기준에서 뺀 수익 (걸린 거래 중 이익 난 거래의 순손익 합계, gross_profit 이하). trader_share = (gross_profit − excluded_profit) × 분배율';
