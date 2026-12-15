-- 홈 'Passed Challenge' 띠: 챌린지 계좌가 PASSED가 되면 자동으로 한 줄 넣는다 (2026-12-15 사용자 결정).
-- account_id = 계좌 내부 ID(중복 방지·합격 취소 시 삭제용), mt4_login = 사람이 확인하는 계좌 번호.
-- 관리자가 직접 넣은 임시 데이터는 두 열이 비어 있다 (실제 통과자가 쌓이면 사용자가 수동으로 지움).
alter table core.challenge_pass_feed
  add column account_id uuid references core.trading_accounts (id) on delete cascade,
  add column mt4_login  bigint;

create unique index challenge_pass_feed_account_uidx
  on core.challenge_pass_feed (account_id) where account_id is not null;

comment on column core.challenge_pass_feed.account_id is '자동 등록된 챌린지 계좌 (core.trading_accounts.id). 직접 넣은 임시 데이터는 null';
comment on column core.challenge_pass_feed.mt4_login is '계좌 번호 (MT4 로그인). 확인용';
