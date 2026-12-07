-- 기본 역할 '파트너 관리자 (10power)'·'파트너 관리자 (xnsoft)' (2026-12-07 사용자 요청).
-- 각 역할은 제휴 프로그램(파트너) > 그 제휴사 > 네트워크 및 조직도 관리의 조회·수정(재배치)만 가진다.
-- 같은 이름의 역할을 이미 직접 만들었다면 새로 만들지 않고 기본 역할 코드만 붙인다(권한은 빠진 것만 추가).
insert into core.admin_roles (code, name, description) values
  ('partner_10power', '파트너 관리자 (10power)', '파트너(10power) 네트워크 및 조직도 관리(조회·재배치)만. 10power 제휴 회원만 보임'),
  ('partner_xnsoft', '파트너 관리자 (xnsoft)', '파트너(xnsoft) 네트워크 및 조직도 관리(조회·재배치)만. xnsoft 제휴 회원만 보임')
on conflict (name) do update set code = coalesce(core.admin_roles.code, excluded.code);

insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k from core.admin_roles r, unnest(array['partner_10power_network.view', 'partner_10power_network.update']) as k
where r.code = 'partner_10power'
on conflict do nothing;

insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k from core.admin_roles r, unnest(array['partner_xnsoft_network.view', 'partner_xnsoft_network.update']) as k
where r.code = 'partner_xnsoft'
on conflict do nothing;
