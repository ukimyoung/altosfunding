-- 백오피스 '운영 관리 > 암호화폐 입출금 설정' (2026-12-08 사용자 결정)
--
-- 네트워크별 USDT 입금 주소를 백오피스에서 관리한다. 지금까지는 웹 소스(MyAssetPage.tsx)에 하드코딩돼 있었다.
-- 저장 위치는 기존 네트워크 목록 core.platform_config PAYOUT.network_fees 각 항목의 deposit_address.
-- QR은 주소에서 화면이 바로 만든다 (이미지 저장 없음).
-- 주소를 바꾸면 사유·재인증이 필요하고, 바뀔 때마다 core.platform_config_history에 이전·새 목록과 사유가 남는다.

-- ── 1. 지금 웹 소스에 있는 입금 주소를 그대로 옮긴다 (이미 주소가 있는 항목은 건드리지 않음) ──
with addr(name, address) as (
  values
    ('TRC20', 'TP5BKnip48zb4ohUFkQC3HdbMMFAS2D8Ge'),
    ('ETH', '0x4e19627e76bd0d2cd8fccc629074980da83a3061'),
    ('BSC', '0x4e19627e76bd0d2cd8fccc629074980da83a3061'),
    ('POL', '0x4e19627e76bd0d2cd8fccc629074980da83a3061'),
    ('SOL', 'CHecvqhTLuctGubG9nKW3SfzSU3DAiF7UffCBFfhdDP7'),
    ('APT', '0x3f3a7672773d88817c926b0301861aa5e70fe4a60c181e8c065ff7758efdd3fd')
)
update core.platform_config c
set value = (
  select coalesce(jsonb_agg(
           case
             when coalesce(e.item ->> 'deposit_address', '') = '' and a.address is not null
               then e.item || jsonb_build_object('deposit_address', a.address)
             else e.item
           end
           order by e.ord), '[]'::jsonb)
  from jsonb_array_elements(c.value) with ordinality as e(item, ord)
  left join addr a on a.name = upper(regexp_replace(coalesce(e.item ->> 'name', ''), '[\s-]', '', 'g'))
)
where c.scope = 'PAYOUT' and c.key = 'network_fees' and jsonb_typeof(c.value) = 'array';

-- ── 2. 입금 신청 때 회원 화면에 보인 입금 주소 (관리자가 어느 주소로 들어왔는지 확인) ──
alter table core.deposit_requests add column deposit_address text;
comment on column core.deposit_requests.deposit_address is
  'USDT 입금 신청 때 회원에게 보인 입금 주소. 백오피스 입금 상세에서 지금 주소와 다르면 ''이전 주소''로 표시';

-- ── 3. 메뉴 권한 ──
insert into core.admin_permissions (key, resource, action, label, is_sensitive, sort) values
  ('crypto_setting.view', 'crypto_setting', 'view', '암호화폐 입출금 설정 조회', false, 294),
  ('crypto_setting.update', 'crypto_setting', 'update', '암호화폐 입출금 설정 수정', true, 296)
on conflict (key) do nothing;

-- 재무 담당: 조회·수정, 감사(읽기 전용): 조회. 슈퍼관리자는 원래 모든 권한.
insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k
from core.admin_roles r, unnest(array['crypto_setting.view', 'crypto_setting.update']) as k
where r.code = 'finance'
on conflict do nothing;

insert into core.admin_role_permissions (role_id, permission_key)
select r.id, 'crypto_setting.view'
from core.admin_roles r
where r.code = 'auditor'
on conflict do nothing;

-- 네트워크별 출금 수수료가 새 메뉴로 옮겨 가서 기존 메뉴 이름을 바꾼다.
update core.admin_permissions set label = '수익 분배 / 출금 조건 설정 조회' where key = 'fee_setting.view';
update core.admin_permissions set label = '수익 분배 / 출금 조건 설정 수정' where key = 'fee_setting.update';
update core.admin_roles
set description = replace(description, '수수료·원화 입출금 설정', '수익 분배·원화·암호화폐 입출금 설정')
where code = 'finance';
