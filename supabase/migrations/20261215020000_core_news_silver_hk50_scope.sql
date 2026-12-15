-- Help Center '뉴스 거래' 표의 USD 줄에 은(XAGUSD)·홍콩 주가지수(HK50)를 넣었다 (2026-12-15 사용자 요청: 실제 거래 종목).
-- 종목 매핑도 맞춘다: 메모 '…: Help Center 표에 없음'을 '은'·'홍콩 주가지수'로 바꾸고, 범위가 아직 비어 있으면 USD로 둔다.
-- 관리자가 이미 범위를 바꿔 둔 경우(비어 있지 않음)는 건드리지 않는다.
update core.news_scope_symbols
   set scope_codes = case when scope_codes = '{}' then '{USD}' else scope_codes end,
       note = case
                when note = '은: Help Center 표에 없음' then '은'
                when note = '홍콩 지수: Help Center 표에 없음' then '홍콩 주가지수'
                else note
              end,
       updated_at = now()
 where symbol_base in ('XAGUSD', 'HK50')
   and (scope_codes = '{}' or note in ('은: Help Center 표에 없음', '홍콩 지수: Help Center 표에 없음'));
