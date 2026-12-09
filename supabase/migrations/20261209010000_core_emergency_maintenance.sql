-- 백오피스 '운영 관리 > 긴급 점검' (2026-12-09 사용자 결정)
--
-- 큰 장애 때 회원의 챌린지 구매(결제 진행하기)·입금·출금을 각각 멈춘다.
-- 저장 위치는 core.platform_config SERVICE_CONTROL.emergency (JSON). 행이 없으면 모두 켜짐(정상 운영)으로 본다.
-- 바꿀 때마다 사유와 이전·새 값이 core.platform_config_history에 남는다. 다시 켤 때만 재인증이 필요하다 (Core가 검사).
-- 테이블 변경은 없다. 메뉴 권한만 추가한다.

insert into core.admin_permissions (key, resource, action, label, is_sensitive, sort) values
  ('emergency.view', 'emergency', 'view', '긴급 점검 조회', false, 297),
  ('emergency.update', 'emergency', 'update', '긴급 점검 변경(결제·입금·출금 차단·재개)', true, 298)
on conflict (key) do nothing;

-- 운영 관리자: 조회·변경, 감사(읽기 전용): 조회. 슈퍼관리자는 원래 모든 권한.
insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k
from core.admin_roles r, unnest(array['emergency.view', 'emergency.update']) as k
where r.code = 'operations'
on conflict do nothing;

insert into core.admin_role_permissions (role_id, permission_key)
select r.id, 'emergency.view'
from core.admin_roles r
where r.code = 'auditor'
on conflict do nothing;
