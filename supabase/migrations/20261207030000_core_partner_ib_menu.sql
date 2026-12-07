-- 백오피스 '제휴 프로그램(파트너)' > 파트너(10power)·파트너(xnsoft) > 'IB 파트너 관리' 메뉴 권한 (2026-12-07 사용자 결정).
-- 메뉴마다 조회·등록·수정 권한을 따로 두고, '파트너 관리자 (10power)/(xnsoft)' 역할에 각자 메뉴 권한을 준다.
insert into core.admin_permissions (key, resource, action, label, is_sensitive, sort) values
  ('partner_10power_ib.view', 'partner_10power_ib', 'view', '파트너(10power) · IB 파트너 관리 조회', false, 180),
  ('partner_10power_ib.create', 'partner_10power_ib', 'create', '파트너(10power) · IB 파트너 관리 등록', false, 181),
  ('partner_10power_ib.update', 'partner_10power_ib', 'update', '파트너(10power) · IB 파트너 관리 수정', false, 182),
  ('partner_xnsoft_ib.view', 'partner_xnsoft_ib', 'view', '파트너(xnsoft) · IB 파트너 관리 조회', false, 188),
  ('partner_xnsoft_ib.create', 'partner_xnsoft_ib', 'create', '파트너(xnsoft) · IB 파트너 관리 등록', false, 189),
  ('partner_xnsoft_ib.update', 'partner_xnsoft_ib', 'update', '파트너(xnsoft) · IB 파트너 관리 수정', false, 190)
on conflict (key) do nothing;

insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k
from core.admin_roles r,
     unnest(array['partner_10power_ib.view', 'partner_10power_ib.create', 'partner_10power_ib.update']) as k
where r.code = 'partner_10power'
on conflict do nothing;

insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k
from core.admin_roles r,
     unnest(array['partner_xnsoft_ib.view', 'partner_xnsoft_ib.create', 'partner_xnsoft_ib.update']) as k
where r.code = 'partner_xnsoft'
on conflict do nothing;
