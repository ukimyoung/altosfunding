-- 홈(랜딩) 'Passed Challenge' 자동 스크롤 띠에 보여 줄 임시 데이터.
-- 아직 챌린지를 통과한 계좌가 없어서, 관리자가 SQL Editor로 이름·통과 시각을 넣어 보여 준다.
-- 실제 통과 계좌가 생기면 공개 API(/public/challenge-passes)가 실제 결과를 읽도록 바꾸고 이 테이블은 지운다.
create table core.challenge_pass_feed (
  id         bigint generated always as identity primary key,
  name       text not null check (length(btrim(name)) > 0),
  passed_at  timestamptz not null,
  created_at timestamptz not null default now()
);

create index challenge_pass_feed_passed_idx on core.challenge_pass_feed (passed_at desc);

alter table core.challenge_pass_feed enable row level security;
