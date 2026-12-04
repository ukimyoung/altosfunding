-- 양방향 거래 검토 2단계: 합격 보류 + 관리자 처리 (2026-12-04 사용자 승인)
--
-- 기존 룰 최종 판정이 PASSED여도 양방향 점검이 끝나기 전에는 PASSED로 바꾸지 않는다.
-- 짝이 있으면 계좌를 CLOSED로 둔 채 검토 건(mode = HOLD)을 만들고, 관리자가 '혐의 없음'(PASSED·펀디드 발급)
-- 또는 '위반 확정'(FAILED)을 고른다. 사유 필수, 처리 이력은 hedge_review_history에 남는다.
-- 처리 목표 기한 = 보류 시점부터 3영업일(주말 제외, KST). 넘어도 자동 처리하지 않는다.

alter table core.hedge_reviews
  add column deadline_at          timestamptz,
  add column info_requested_at    timestamptz,
  add column info_request_message text;

create table core.hedge_review_history (
  id           bigint generated always as identity primary key,
  review_id    uuid not null references core.hedge_reviews (id) on delete cascade,
  -- HOLD(보류)·RECORD(기록만)·INFO_REQUEST(소명 요청)·CLEAR(혐의 없음)·CONFIRM(위반 확정)·REOPEN(결정 되돌림)·NOTE(회원 메모)
  action       text not null,
  from_status  text,
  to_status    text,
  reason       text,
  admin_id     uuid references core.users (id) on delete set null,
  created_at   timestamptz not null default now()
);
create index hedge_review_history_review_idx on core.hedge_review_history (review_id, id);
alter table core.hedge_review_history enable row level security;

-- 계좌 상태 이력: 양방향 검토 결정(위반 확정 FAILED·결정 되돌림)
alter table core.trading_account_status_history drop constraint trading_account_status_history_action_check;
alter table core.trading_account_status_history
  add constraint trading_account_status_history_action_check
  check (action in ('FREEZE', 'UNFREEZE', 'BAN', 'RULE_VIOLATION', 'EVALUATION',
                    'PAYOUT_REQUEST', 'PAYOUT_EXECUTED', 'PAYOUT_REJECTED', 'HEDGE'));
