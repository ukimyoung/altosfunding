-- Help Center '뉴스 거래' 표의 USD 줄에 암호화폐(BTCUSD·ETHUSD)를 넣었다 (2026-12-15 사용자 요청).
-- 종목 매핑도 맞춘다: 메모 '암호화폐: Help Center 표에 없음'을 지우고, 범위가 아직 비어 있으면 USD로 둔다.
-- 관리자가 이미 범위를 바꿔 둔 경우(비어 있지 않음)는 건드리지 않는다.
update core.news_scope_symbols
   set scope_codes = case when scope_codes = '{}' then '{USD}' else scope_codes end,
       note = case when note = '암호화폐: Help Center 표에 없음' then null else note end,
       updated_at = now()
 where symbol_base in ('BTCUSD', 'ETHUSD')
   and (scope_codes = '{}' or note = '암호화폐: Help Center 표에 없음');
