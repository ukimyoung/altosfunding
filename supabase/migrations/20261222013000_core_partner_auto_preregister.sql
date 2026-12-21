-- 제휴 회원 자동 사전가입 (2026-12-22 사용자 결정)
--
-- 제휴사 회원 가져오기 회차가 성공으로 끝나면, 백오피스 '자동 사전가입' 스위치가 켜져 있을 때
-- Worker가 이어서 '계정 없음 + 이메일 있음 + 탈퇴 이력 없음 + 제휴사 상태 deleted 아님'인 제휴 회원 전체의
-- Altos 계정을 활성화 전 상태로 만든다 (app/services/partner_auto_preregister.py, 작업 partner_members.pre_register).
-- 스위치는 core.platform_config PARTNER.auto_preregister ({"enabled": bool}), 값이 없으면 꺼짐.
-- 자동으로 만든 계정은 users.pre_registered_by가 null이다 (수동 '회원사전가입'은 실행한 관리자 id).
--
-- 결과는 그 가져오기 회차 행에 남긴다.

alter table core.partner_member_sync_runs
  add column preregister_status text
    check (preregister_status in ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')),  -- null = 자동 사전가입 안 함(꺼짐·가져오기 실패)
  add column preregister_created  integer not null default 0,   -- 만든 계정 수
  add column preregister_skipped  integer not null default 0,   -- 건너뛴 회원 수 (동시에 다른 곳에서 계정이 생긴 경우 등)
  add column preregister_failed   integer not null default 0,   -- 오류로 만들지 못한 회원 수 (다음 회차에 다시 시도)
  add column preregister_remaining integer,                      -- 끝났을 때 남은 대상 수 (오류 회원 포함)
  add column preregister_failures jsonb not null default '[]'::jsonb,  -- [{member_id, reason}] 건너뜀·오류 (최대 500건)
  add column preregister_started_at  timestamptz,
  add column preregister_finished_at timestamptz;

comment on column core.partner_member_sync_runs.preregister_status is
  '자동 사전가입 상태 (가져오기 성공 + 스위치 켜짐일 때만). null이면 실행 안 함';
