-- IB 레벨 'NONE' (2026-12-06): 백오피스 신규 IB 추가·수정에서 레벨 없음(NONE)을 고를 수 있게 0을 허용한다.
-- 레벨 0은 ib_level_rates에 비율이 없어 커미션 계산에서 0%로 처리된다 (커미션 없음, 차등 최고 비율도 올리지 않음).
-- ib_level_rates는 1~40 그대로 둔다.
alter table core.ib_profiles drop constraint if exists ib_profiles_level_check;
alter table core.ib_profiles add constraint ib_profiles_level_check check (level between 0 and 40);
