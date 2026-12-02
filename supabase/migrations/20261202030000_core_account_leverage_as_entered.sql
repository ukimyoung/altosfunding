-- 상품 레버리지를 입력값 그대로 계좌에 쓴다 (2026-12-02 사용자 결정: 빈값·0을 기본값으로 바꾸지 않음).
-- 상품 레버리지가 비어 있으면 계좌 레버리지도 null이고, MT4 계좌 생성 요청에 leverage를 보내지 않는다.
alter table core.trading_accounts alter column leverage drop not null;

comment on column core.products.leverage is '계좌 레버리지. 입력값 그대로 발급에 사용 (null이면 MT4에 보내지 않음, 0은 0으로 보냄)';
