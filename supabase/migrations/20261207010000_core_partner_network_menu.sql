-- 백오피스 '제휴 프로그램(파트너)' 대메뉴: 제휴사별 '네트워크 및 조직도 관리' 메뉴 권한 (2026-12-07 사용자 결정).
-- 파트너(10power)·파트너(xnsoft) 메뉴마다 조회·수정(재배치) 권한을 따로 둔다.
-- 슈퍼관리자는 시스템 역할이라 자동으로 모든 권한을 가진다. 다른 기본 역할에는 주지 않는다.
insert into core.admin_permissions (key, resource, action, label, is_sensitive, sort) values
  ('partner_10power_network.view', 'partner_10power_network', 'view', '파트너(10power) · 네트워크 및 조직도 관리 조회', false, 184),
  ('partner_10power_network.update', 'partner_10power_network', 'update', '파트너(10power) · 네트워크 및 조직도 관리 수정', true, 185),
  ('partner_xnsoft_network.view', 'partner_xnsoft_network', 'view', '파트너(xnsoft) · 네트워크 및 조직도 관리 조회', false, 186),
  ('partner_xnsoft_network.update', 'partner_xnsoft_network', 'update', '파트너(xnsoft) · 네트워크 및 조직도 관리 수정', true, 187);
