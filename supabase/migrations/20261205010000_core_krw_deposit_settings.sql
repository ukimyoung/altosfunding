-- 원화(KRW) 입금 1단계: 설정·환율 (2026-12-05 사용자 결정)
--
-- 회원이 충전할 USDT를 입력하면 기준 환율 × (1 + 가산율)로 원화를 계산하고 수수료(정률)를 더해 안내한다.
-- 이 단계는 관리자 설정과 환율 수집만 만든다. 입금 신청·승인은 2단계에서 core.deposit_requests에 붙인다.
--
-- core.platform_config KRW_DEPOSIT.settings (JSON 한 덩어리, 백오피스 '운영 관리 > 원화 입금 설정')
--   enabled           원화 입금 사용 여부 (법률·은행 확인 전에는 꺼 둔다)
--   eligibility       ALL(전체 회원) | KYC_APPROVED(KYC 완료 회원만)
--   bank              {bank_name, account_number, account_holder} 회원 화면에 보여 줄 입금 계좌
--   rate_mode         AUTO(자동 환율) | MANUAL(관리자 입력 환율)
--   rate_source       AUTO일 때 출처. UPBIT = 업비트 KRW-USDT 현재가
--   manual_rate       MANUAL일 때 기준 환율 (1 USDT당 원)
--   markup_pct        기준 환율에 더하는 가산율 %
--   fee_pct           수수료율 % (원화 환산액에 더한다)
--   quote_minutes     신청 후 원화 금액을 고정하는 시간 (분)
--   min_usdt, max_usdt, daily_max_usdt  1회 최소·최대, 회원당 하루(KST) 최대. max·daily는 null이면 제한 없음
--   round_unit        원화 올림 단위 (1, 10, 100)
--   notice            송금 안내 화면 유의사항 (줄바꿈 구분)

-- ── 기준 환율 수집 이력 ─────────────────────────────────────
-- Worker가 1분마다(FX_RATE_SECONDS) 자동 출처에서 받아 넣는다. 견적은 가장 최근 값을 쓰고,
-- 신청 건에 어느 값으로 계산했는지 남긴다(2단계). 오래된 값은 Worker가 지운다.
create table core.fx_rates (
  id         bigint generated always as identity primary key,
  source     text not null,                       -- UPBIT
  pair       text not null default 'USDT/KRW',
  rate       numeric(18, 4) not null check (rate > 0),
  fetched_at timestamptz not null default now()
);

create index fx_rates_source_idx on core.fx_rates (source, pair, fetched_at desc);
alter table core.fx_rates enable row level security;

-- ── 설정 변경 사유 ──────────────────────────────────────────
-- 원화 입금 설정은 저장할 때마다 사유를 받는다. 다른 설정 이력은 null로 둔다.
alter table core.platform_config_history add column reason text;

-- ── 기본값 (꺼진 상태) ──────────────────────────────────────
insert into core.platform_config (scope, key, value, description) values
  ('KRW_DEPOSIT', 'settings', '{
     "enabled": false,
     "eligibility": "ALL",
     "bank": {"bank_name": "", "account_number": "", "account_holder": ""},
     "rate_mode": "AUTO",
     "rate_source": "UPBIT",
     "manual_rate": null,
     "markup_pct": 0.5,
     "fee_pct": 0,
     "quote_minutes": 60,
     "min_usdt": 10,
     "max_usdt": null,
     "daily_max_usdt": null,
     "round_unit": 1,
     "notice": ""
   }'::jsonb, '원화(KRW) 입금 설정 — 백오피스 운영 관리 > 원화 입금 설정')
on conflict (scope, key) do nothing;
