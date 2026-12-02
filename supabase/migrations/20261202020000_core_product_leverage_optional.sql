-- 상품 레버리지를 비우거나 0으로 저장할 수 있게 한다 (2026-12-02 사용자 요청).
-- 비었거나 0인 상품으로 계좌를 발급할 때는 기본 레버리지 100을 쓴다 (Core app.models.catalog.DEFAULT_LEVERAGE).
alter table core.products
  drop constraint if exists products_leverage_check,
  alter column leverage drop not null,
  add constraint products_leverage_check check (leverage is null or leverage >= 0);

comment on column core.products.leverage is '계좌 레버리지. null·0이면 발급 시 기본값 100';
