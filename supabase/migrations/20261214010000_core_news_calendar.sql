-- 펀디드 뉴스 거래 점검 1단계: 뉴스 발표 일정 저장 (2026-12-14 사용자 결정)
--
-- 규칙 (Help Center '뉴스 거래'): 펀디드 계좌는 대상 지표 발표 5분 전~5분 후에 관련 종목 주문이 체결되면 안 된다.
-- 챌린지는 제한 없음. 위반 여부는 펀디드 출금 신청 때 점검해 관리자가 판단한다 (점검은 3단계).
--
-- 일정은 관리자가 매주 Forex Factory 주간 내보내기 파일(JSON 또는 XML)을 백오피스에 올려서 넣는다.
-- 유료 API·자동 수집은 쓰지 않는다. 올린 뒤 관리자가 그 주 일정을 '확인'한다.
--
--   news_scopes            제한 범위 8개 (USD·EUR·GBP·CAD·AUD·NZD·CHF·OIL)
--   news_event_types       제한 대상 지표 (Help Center 표와 같은 목록)
--   news_event_aliases     Forex Factory 이벤트 이름(country + title) → 대상 지표
--   news_scope_symbols     종목(심볼 '.' 앞부분) → 걸리는 제한 범위
--   news_calendar_imports  파일 올리기 기록
--   news_calendar_weeks    주(뉴욕 시간 일요일 시작)별 올리기·관리자 확인 상태
--   news_events            발표 1건 (UTC). 대상 지표에 연결된 것만 제한 대상, High 중요도는 참고용으로 남긴다
--   news_event_history     일정 변경 이력 (파일·관리자)
--
-- 제한 시간(전후 초)은 core.platform_config NEWS_TRADING.settings (기본 300·300초).

create table core.news_scopes (
  code text primary key,
  name_ko text not null,
  name_en text not null,
  description text,
  sort integer not null default 0
);

comment on table core.news_scopes is '뉴스 거래 제한 범위 (통화·자산). Help Center 뉴스 거래 표의 왼쪽 열.';

insert into core.news_scopes (code, name_ko, name_en, description, sort) values
  ('USD', '미국 달러', 'US dollar', '미국 달러가 들어간 통화쌍, 금(XAUUSD), 미국 주가지수, 달러 인덱스', 10),
  ('EUR', '유로', 'Euro', '유로가 들어간 통화쌍', 20),
  ('GBP', '영국 파운드', 'British pound', '영국 파운드가 들어간 통화쌍', 30),
  ('CAD', '캐나다 달러', 'Canadian dollar', '캐나다 달러가 들어간 통화쌍', 40),
  ('AUD', '호주 달러', 'Australian dollar', '호주 달러가 들어간 통화쌍', 50),
  ('NZD', '뉴질랜드 달러', 'New Zealand dollar', '뉴질랜드 달러가 들어간 통화쌍', 60),
  ('CHF', '스위스 프랑', 'Swiss franc', '스위스 프랑이 들어간 통화쌍', 70),
  ('OIL', '원유', 'Crude oil', '원유(WTI·브렌트)', 80);

create table core.news_event_types (
  id bigint generated always as identity primary key,
  code text not null unique,
  scope_code text not null references core.news_scopes(code),
  name_ko text not null,
  name_en text not null,
  category text not null default 'OTHER' check (category in ('RATE', 'EMPLOYMENT', 'INFLATION', 'GDP', 'INVENTORY', 'OTHER')),
  is_active boolean not null default true,
  sort integer not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  updated_by uuid references core.users(id)
);

comment on table core.news_event_types is '뉴스 거래 제한 대상 지표. is_active=false면 이 지표 발표는 제한 대상이 아니다 (참고용으로만 남음).';

create table core.news_event_aliases (
  id bigint generated always as identity primary key,
  event_type_id bigint not null references core.news_event_types(id) on delete cascade,
  provider text not null default 'FOREX_FACTORY',
  country text not null,
  title text not null,
  created_at timestamptz not null default now()
);

create unique index news_event_aliases_unique on core.news_event_aliases (provider, upper(country), lower(title));

comment on table core.news_event_aliases is '외부 캘린더 이벤트 이름 → 대상 지표. Forex Factory는 country(USD 등) + title(대소문자 무시)이 같아야 연결된다.';

create table core.news_scope_symbols (
  symbol_base text primary key,
  scope_codes text[] not null default '{}',
  note text,
  updated_by uuid references core.users(id),
  updated_at timestamptz not null default now()
);

comment on table core.news_scope_symbols is '종목 → 제한 범위. symbol_base = MT4 심볼의 첫 ''.'' 앞부분(대문자, 예: XAUUSD.ao → XAUUSD). scope_codes가 비면 어떤 발표에도 걸리지 않는다.';

create table core.news_calendar_imports (
  id bigint generated always as identity primary key,
  provider text not null default 'FOREX_FACTORY',
  file_name text,
  file_format text not null check (file_format in ('JSON', 'XML')),
  file_sha256 text not null,
  week_start date not null,
  total_rows integer not null default 0,
  restricted_rows integer not null default 0,
  reference_rows integer not null default 0,
  inserted integer not null default 0,
  updated integer not null default 0,
  cancelled integer not null default 0,
  restored integer not null default 0,
  kept_manual integer not null default 0,
  uploaded_by uuid references core.users(id),
  created_at timestamptz not null default now()
);

create index news_calendar_imports_week on core.news_calendar_imports (week_start, created_at desc);

create table core.news_calendar_weeks (
  week_start date primary key,
  last_import_id bigint references core.news_calendar_imports(id),
  last_imported_at timestamptz,
  confirmed_by uuid references core.users(id),
  confirmed_at timestamptz,
  note text,
  updated_at timestamptz not null default now()
);

comment on table core.news_calendar_weeks is '주별 일정 상태. week_start = 뉴욕 시간 일요일 (Forex Factory 주와 같음). 확인 뒤 파일을 다시 올려 제한 대상 일정이 바뀌면 확인이 풀린다.';

create table core.news_events (
  id bigint generated always as identity primary key,
  event_type_id bigint references core.news_event_types(id),
  source text not null check (source in ('FOREX_FACTORY', 'ADMIN')),
  country text not null,
  title text not null,
  impact text,
  scheduled_at timestamptz not null,
  time_unknown boolean not null default false,
  week_start date not null,
  status text not null default 'SCHEDULED' check (status in ('SCHEDULED', 'CANCELLED')),
  manual_override boolean not null default false,
  import_id bigint references core.news_calendar_imports(id),
  created_by uuid references core.users(id),
  updated_by uuid references core.users(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index news_events_time on core.news_events (scheduled_at) where status = 'SCHEDULED';
create index news_events_week on core.news_events (week_start, source);

comment on table core.news_events is '경제 지표 발표 1건 (scheduled_at = UTC). event_type_id가 있고 그 지표가 사용 중이면 제한 대상, 없으면 참고용. manual_override=true(관리자가 고친 건)는 파일을 다시 올려도 바꾸지 않는다. time_unknown = 파일에 시각이 없던 건(All Day·Tentative).';

create table core.news_event_history (
  id bigint generated always as identity primary key,
  event_id bigint not null references core.news_events(id) on delete cascade,
  action text not null check (action in ('CREATED', 'TIME_CHANGED', 'UPDATED', 'CANCELLED', 'RESTORED')),
  before jsonb,
  after jsonb,
  reason text,
  import_id bigint references core.news_calendar_imports(id),
  changed_by uuid references core.users(id),
  changed_at timestamptz not null default now()
);

create index news_event_history_event on core.news_event_history (event_id, changed_at desc);

-- 제한 시간 설정
insert into core.platform_config (scope, key, value, description) values
  ('NEWS_TRADING', 'settings', '{"before_seconds": 300, "after_seconds": 300}'::jsonb,
   '펀디드 뉴스 거래 제한 시간 (발표 전·후 초) — 백오피스 운영 관리 > 뉴스 발표 일정')
on conflict (scope, key) do nothing;

-- 대상 지표 (Help Center '뉴스 거래' 표) + Forex Factory 이벤트 이름
with t(code, scope_code, name_ko, name_en, category, sort) as (
  values
    ('US_FED_RATE', 'USD', '미국 연준 기준금리 결정', 'Federal Funds Rate', 'RATE', 110),
    ('US_FOMC_STATEMENT', 'USD', '미국 FOMC 성명', 'FOMC Statement', 'RATE', 111),
    ('US_FOMC_MINUTES', 'USD', '미국 FOMC 의사록', 'FOMC Meeting Minutes', 'RATE', 112),
    ('US_NFP', 'USD', '미국 비농업 고용', 'Non-Farm Employment Change', 'EMPLOYMENT', 120),
    ('US_UNEMPLOYMENT', 'USD', '미국 실업률', 'Unemployment Rate', 'EMPLOYMENT', 121),
    ('US_WAGES', 'USD', '미국 임금 (평균 시간당 임금)', 'Average Hourly Earnings', 'EMPLOYMENT', 122),
    ('US_GDP_ADVANCE', 'USD', '미국 GDP 속보치 (전분기 대비)', 'Advance GDP q/q', 'GDP', 130),
    ('US_CPI_YY', 'USD', '미국 소비자물가지수 (전년 대비)', 'CPI y/y', 'INFLATION', 140),
    ('EU_ECB_RATE', 'EUR', '유럽중앙은행(ECB) 기준금리 결정', 'Main Refinancing Rate', 'RATE', 210),
    ('UK_BOE_RATE', 'GBP', '영란은행 기준금리', 'Official Bank Rate', 'RATE', 310),
    ('UK_MPC_VOTES', 'GBP', '영란은행 통화정책위원회(MPC) 투표 결과', 'MPC Official Bank Rate Votes', 'RATE', 311),
    ('UK_CPI_YY', 'GBP', '영국 소비자물가지수 (전년 대비)', 'CPI y/y', 'INFLATION', 320),
    ('CA_BOC_RATE', 'CAD', '캐나다 중앙은행 기준금리', 'Overnight Rate', 'RATE', 410),
    ('CA_BOC_STATEMENT', 'CAD', '캐나다 중앙은행 성명', 'BOC Rate Statement', 'RATE', 411),
    ('CA_CPI_MM', 'CAD', '캐나다 소비자물가지수 (전월 대비)', 'CPI m/m', 'INFLATION', 420),
    ('CA_EMPLOYMENT', 'CAD', '캐나다 고용 변화', 'Employment Change', 'EMPLOYMENT', 430),
    ('CA_UNEMPLOYMENT', 'CAD', '캐나다 실업률', 'Unemployment Rate', 'EMPLOYMENT', 431),
    ('AU_RBA_RATE', 'AUD', '호주 중앙은행 기준금리', 'Cash Rate', 'RATE', 510),
    ('AU_RBA_STATEMENT', 'AUD', '호주 중앙은행 성명', 'RBA Rate Statement', 'RATE', 511),
    ('AU_EMPLOYMENT', 'AUD', '호주 고용 변화', 'Employment Change', 'EMPLOYMENT', 520),
    ('AU_UNEMPLOYMENT', 'AUD', '호주 실업률', 'Unemployment Rate', 'EMPLOYMENT', 521),
    ('AU_CPI_MM', 'AUD', '호주 소비자물가지수 (전월 대비)', 'CPI m/m', 'INFLATION', 530),
    ('AU_CPI_YY', 'AUD', '호주 소비자물가지수 (전년 대비)', 'CPI y/y', 'INFLATION', 531),
    ('AU_GDP', 'AUD', '호주 GDP (전분기 대비)', 'GDP q/q', 'GDP', 540),
    ('NZ_RBNZ_RATE', 'NZD', '뉴질랜드 중앙은행 기준금리', 'Official Cash Rate', 'RATE', 610),
    ('NZ_RBNZ_STATEMENT', 'NZD', '뉴질랜드 중앙은행 성명', 'RBNZ Rate Statement', 'RATE', 611),
    ('NZ_EMPLOYMENT', 'NZD', '뉴질랜드 고용 변화', 'Employment Change q/q', 'EMPLOYMENT', 620),
    ('NZ_UNEMPLOYMENT', 'NZD', '뉴질랜드 실업률', 'Unemployment Rate', 'EMPLOYMENT', 621),
    ('NZ_CPI_QQ', 'NZD', '뉴질랜드 소비자물가지수 (전분기 대비)', 'CPI q/q', 'INFLATION', 630),
    ('NZ_GDP', 'NZD', '뉴질랜드 GDP (전분기 대비)', 'GDP q/q', 'GDP', 640),
    ('CH_SNB_RATE', 'CHF', '스위스 중앙은행 정책금리 결정', 'SNB Policy Rate', 'RATE', 710),
    ('US_CRUDE_INVENTORIES', 'OIL', '미국 원유 재고', 'Crude Oil Inventories', 'INVENTORY', 810)
)
insert into core.news_event_types (code, scope_code, name_ko, name_en, category, sort)
select code, scope_code, name_ko, name_en, category, sort from t
on conflict (code) do nothing;

with a(code, country, title) as (
  values
    ('US_FED_RATE', 'USD', 'Federal Funds Rate'),
    ('US_FOMC_STATEMENT', 'USD', 'FOMC Statement'),
    ('US_FOMC_MINUTES', 'USD', 'FOMC Meeting Minutes'),
    ('US_NFP', 'USD', 'Non-Farm Employment Change'),
    ('US_UNEMPLOYMENT', 'USD', 'Unemployment Rate'),
    ('US_WAGES', 'USD', 'Average Hourly Earnings m/m'),
    ('US_GDP_ADVANCE', 'USD', 'Advance GDP q/q'),
    ('US_CPI_YY', 'USD', 'CPI y/y'),
    ('EU_ECB_RATE', 'EUR', 'Main Refinancing Rate'),
    ('UK_BOE_RATE', 'GBP', 'Official Bank Rate'),
    ('UK_MPC_VOTES', 'GBP', 'MPC Official Bank Rate Votes'),
    ('UK_CPI_YY', 'GBP', 'CPI y/y'),
    ('CA_BOC_RATE', 'CAD', 'Overnight Rate'),
    ('CA_BOC_STATEMENT', 'CAD', 'BOC Rate Statement'),
    ('CA_CPI_MM', 'CAD', 'CPI m/m'),
    ('CA_EMPLOYMENT', 'CAD', 'Employment Change'),
    ('CA_UNEMPLOYMENT', 'CAD', 'Unemployment Rate'),
    ('AU_RBA_RATE', 'AUD', 'Cash Rate'),
    ('AU_RBA_STATEMENT', 'AUD', 'RBA Rate Statement'),
    ('AU_EMPLOYMENT', 'AUD', 'Employment Change'),
    ('AU_UNEMPLOYMENT', 'AUD', 'Unemployment Rate'),
    ('AU_CPI_MM', 'AUD', 'CPI m/m'),
    ('AU_CPI_YY', 'AUD', 'CPI y/y'),
    ('AU_GDP', 'AUD', 'GDP q/q'),
    ('NZ_RBNZ_RATE', 'NZD', 'Official Cash Rate'),
    ('NZ_RBNZ_STATEMENT', 'NZD', 'RBNZ Rate Statement'),
    ('NZ_EMPLOYMENT', 'NZD', 'Employment Change q/q'),
    ('NZ_UNEMPLOYMENT', 'NZD', 'Unemployment Rate'),
    ('NZ_CPI_QQ', 'NZD', 'CPI q/q'),
    ('NZ_GDP', 'NZD', 'GDP q/q'),
    ('CH_SNB_RATE', 'CHF', 'SNB Policy Rate'),
    ('US_CRUDE_INVENTORIES', 'USD', 'Crude Oil Inventories')
)
insert into core.news_event_aliases (event_type_id, provider, country, title)
select t.id, 'FOREX_FACTORY', a.country, a.title
from a join core.news_event_types t on t.code = a.code
on conflict do nothing;

-- 종목 매핑 초기값 (2026-12-14 사용자가 보낸 MT4 심볼 목록). 백오피스에서 고칠 수 있다.
-- 통화쌍은 들어간 통화 중 제한 범위에 있는 것, 금은 USD, 미국 지수(UScash1)는 USD, WTI는 OIL.
-- 은·암호화폐·홍콩 지수는 Help Center 표에 없어 제한 없음(빈 목록)으로 둔다.
insert into core.news_scope_symbols (symbol_base, scope_codes, note) values
  ('EURUSD', '{EUR,USD}', null),
  ('GBPUSD', '{GBP,USD}', null),
  ('AUDUSD', '{AUD,USD}', null),
  ('NZDUSD', '{NZD,USD}', null),
  ('USDCAD', '{USD,CAD}', null),
  ('USDCHF', '{USD,CHF}', null),
  ('USDJPY', '{USD}', null),
  ('USDHKD', '{USD}', null),
  ('EURGBP', '{EUR,GBP}', null),
  ('AUDJPY', '{AUD}', null),
  ('GBPJPY', '{GBP}', null),
  ('XAUUSD', '{USD}', '금'),
  ('USCASH1', '{USD}', '미국 주가지수'),
  ('WTI_OIL', '{OIL}', 'WTI 원유'),
  ('XAGUSD', '{}', '은: Help Center 표에 없음'),
  ('BTCUSD', '{}', '암호화폐: Help Center 표에 없음'),
  ('ETHUSD', '{}', '암호화폐: Help Center 표에 없음'),
  ('HK50', '{}', '홍콩 지수: Help Center 표에 없음')
on conflict (symbol_base) do nothing;

-- 권한: 운영 관리 > 뉴스 발표 일정 (메뉴는 2단계에서 붙임)
insert into core.admin_permissions (key, resource, action, label, is_sensitive, sort) values
  ('news_calendar.view', 'news_calendar', 'view', '뉴스 발표 일정 조회', false, 301),
  ('news_calendar.update', 'news_calendar', 'update', '뉴스 발표 일정 수정 (파일 올리기·확인·지표·종목 매핑)', false, 302)
on conflict (key) do nothing;

insert into core.admin_role_permissions (role_id, permission_key)
select r.id, k
from core.admin_roles r, unnest(array['news_calendar.view', 'news_calendar.update']) as k
where r.code in ('operations', 'risk')
on conflict do nothing;

insert into core.admin_role_permissions (role_id, permission_key)
select r.id, 'news_calendar.view'
from core.admin_roles r
where r.code in ('finance', 'auditor')
on conflict do nothing;
