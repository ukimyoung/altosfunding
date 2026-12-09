-- 백오피스 '운영 관리 > 입출금 반려 사유 관리' (2026-12-09 사용자 요청)
--
-- 입출금 상세 팝업의 '반려 사유 선택' 목록을 코드(백오피스 status.ts)에서 꺼내
-- core.platform_config WALLET_REJECT.reasons (JSON)로 옮겨 관리자가 한국어·영어를 함께 편집한다.
-- 행이 없으면 Core 코드의 기본 목록(기존 5개)을 쓴다. 바꿀 때마다 사유와 이전·새 값이 core.platform_config_history에 남는다.
--
-- 반려할 때 한국어 사유는 기존 열에, 영어 사유는 새 열에 함께 저장한다 (나중에 목록을 고쳐도 지난 반려는 그대로).
-- 회원 메일·웹 거래 내역은 회원 언어로 보여 준다 (영어가 비어 있으면 한국어).

alter table core.deposit_requests add column if not exists reject_reason_en text;
alter table core.withdrawal_requests add column if not exists rejected_reason_en text;
alter table core.payout_requests add column if not exists rejected_reason_en text;

comment on column core.deposit_requests.reject_reason_en is '반려 사유(영어). 한국어는 reject_reason. 비면 한국어를 보여 준다.';
comment on column core.withdrawal_requests.rejected_reason_en is '반려 사유(영어). 한국어는 rejected_reason. 비면 한국어를 보여 준다.';
comment on column core.payout_requests.rejected_reason_en is '거절 사유(영어). 한국어는 rejected_reason. 비면 한국어를 보여 준다.';

insert into core.admin_permissions (key, resource, action, label, is_sensitive, sort) values
  ('reject_reason.view', 'reject_reason', 'view', '입출금 반려 사유 관리 조회', false, 299),
  ('reject_reason.update', 'reject_reason', 'update', '입출금 반려 사유 관리 수정', false, 300)
on conflict (key) do nothing;

-- 운영·재무 관리자: 조회·수정, 감사(읽기 전용): 조회. 슈퍼관리자는 원래 모든 권한.
insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k
from core.admin_roles r, unnest(array['reject_reason.view', 'reject_reason.update']) as k
where r.code in ('operations', 'finance')
on conflict do nothing;

insert into core.admin_role_permissions (role_id, permission_key)
select r.id, 'reject_reason.view'
from core.admin_roles r
where r.code = 'auditor'
on conflict do nothing;
