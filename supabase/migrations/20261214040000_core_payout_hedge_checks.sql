-- 펀디드 출금 양방(헤지) 거래 점검 1단계 (2026-12-14 사용자 결정)
-- 출금 신청 순간 WAITING 행을 만들고, Worker가 그 계좌와 다른 펀디드 계좌의 거래 수집이 신청 시각을 넘긴 뒤 점검한다.
-- 비교 상대 = 다른 펀디드 계좌만 (챌린지 계좌 제외). 짝 기준·연관 근거는 챌린지 양방향 점검(hedge_check)과 같다.
-- 결과는 기록만 한다 (승인·거절을 막지 않음). 관리자가 승인(전액)·'걸린 거래 수익 빼고 지급'·거절(계좌 정지)로 처리한다.

create table core.payout_hedge_checks (
  id bigint generated always as identity primary key,
  payout_request_id bigint not null references core.payout_requests(id) on delete cascade,
  account_id uuid not null references core.trading_accounts(id),
  -- 점검 기간: 지난 지급 완료 시각(첫 출금이면 펀디드 발급 시각) ~ 신청 시각 (뉴스 거래 점검과 같음)
  period_from timestamptz not null,
  period_to timestamptz not null,
  -- 점검 때 쓴 기준 (설정을 나중에 바꿔도 지난 점검은 그대로)
  open_window_seconds numeric(10, 3) not null,
  close_window_seconds numeric(10, 3) not null,
  pnl_match_ratio numeric(6, 4) not null,
  status text not null default 'WAITING' check (status in ('WAITING', 'CLEAN', 'HITS')),
  -- 점검 불완전 여부와 이유 (신청 계좌·상대 펀디드 계좌 거래 수집 지연)
  complete boolean,
  incomplete_reasons jsonb not null default '[]'::jsonb,
  trades_count integer not null default 0,          -- 기간 안 신청 계좌 진입 거래 수
  pairs_count integer not null default 0,           -- 짝 수 (내 거래 × 상대 거래)
  paired_trades_count integer not null default 0,   -- 짝이 있는 내 거래 수 (중복 없이)
  counter_accounts_count integer not null default 0,
  -- 짝이 있는 내 거래(중복 없이)의 순손익 합계 (손익+수수료+스왑)
  paired_profit numeric(20, 2) not null default 0,
  trades_synced_at timestamptz,
  is_current boolean not null default true,
  requested_by uuid references core.users(id),   -- null = 신청 때 자동, 값 있으면 관리자 '다시 점검'
  request_reason text,
  last_error text,
  checked_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index payout_hedge_checks_current on core.payout_hedge_checks (payout_request_id) where is_current;
create index payout_hedge_checks_waiting on core.payout_hedge_checks (created_at) where status = 'WAITING';

create table core.payout_hedge_pairs (
  id bigint generated always as identity primary key,
  check_id bigint not null references core.payout_hedge_checks(id) on delete cascade,
  -- 신청 계좌의 거래
  mt4_order bigint not null,
  symbol text,
  volume numeric(18, 4),
  action text not null,
  open_time timestamptz,
  close_time timestamptz,
  is_open boolean not null default false,
  trade_profit numeric(20, 2) not null default 0,   -- 순손익 (손익+수수료+스왑)
  -- 상대 펀디드 계좌의 거래
  counter_account_id uuid not null references core.trading_accounts(id),
  counter_mt4_login bigint,
  counter_account_status text,
  counter_user_id uuid references core.users(id),
  counter_mt4_order bigint not null,
  counter_action text not null,
  counter_open_time timestamptz,
  counter_close_time timestamptz,
  counter_profit numeric(20, 2),
  open_diff_seconds numeric(12, 3),
  close_diff_seconds numeric(12, 3),
  close_match boolean not null default false,
  pnl_match boolean not null default false,
  -- 연관 근거 (상대 회원 기준)
  same_user boolean not null default false,
  same_ips text[] not null default '{}',
  referral text check (referral in ('SPONSOR', 'SPONSORED')),
  created_at timestamptz not null default now()
);

create index payout_hedge_pairs_check on core.payout_hedge_pairs (check_id);

alter table core.payout_hedge_checks enable row level security;
alter table core.payout_hedge_pairs enable row level security;

-- 승인 때 본 양방 점검 결과, 소명 요청 (회원 답은 1:1 문의)
alter table core.payout_requests
  add column hedge_check_id bigint references core.payout_hedge_checks(id),
  add column info_requested_at timestamptz,
  add column info_requested_by uuid references core.users(id),
  add column info_request_message text;

comment on column core.payout_requests.payout_mode is
  'FULL=수익 전액 기준 지급, EXCLUDE_NEWS=점검에 걸린 거래(뉴스 거래 + 양방 의심 거래)의 이익을 빼고 지급 (news_check_id·hedge_check_id = 그때 점검 결과)';
comment on column core.payout_requests.excluded_profit is
  '지급 기준에서 뺀 수익 (뉴스·양방 점검에 걸린 거래 중 이익 난 거래의 순손익 합계, 같은 거래는 한 번, gross_profit 이하). trader_share = (gross_profit − excluded_profit) × 분배율';

-- 회원 메일: 양방 거래 소명 요청 (펀디드 출금)
-- 템플릿 내용은 app/services/email_templates.py DEFAULT_TEMPLATES와 같아야 한다.
insert into core.email_templates (id, name, description, is_system, variables) values
  ('payout_hedge_info_request', $tpl$펀디드 출금 양방 거래 소명 요청$tpl$, $tpl$펀디드 수익 출금 신청의 양방 거래 점검에서 관리자가 소명을 요청하면 발송 (답변은 1:1 문의)$tpl$, true, array['user_name', 'mt4_login', 'payout_id', 'message']::text[])
on conflict (id) do nothing;

insert into core.email_template_contents (template_id, locale, subject, html_content) values
  ('payout_hedge_info_request', 'en', $tpl$[Altos Funding] Request for clarification on your payout request (MT4 {{ mt4_login }})$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">Request for Clarification</h2>
<p>Dear {{ user_name }},</p>
<p>While reviewing the payout request for the funded account below, we found trades that were opened in the opposite direction at almost the same time as trades in another funded account. The payout request is on hold until the review is complete.</p>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">MT4 Login Account</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ mt4_login }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Payout Request No.</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ payout_id }}</td></tr></table>
<p><strong>What we would like you to explain</strong></p>
<div style="background-color:#f5f4fb;border-radius:8px;padding:16px;margin:8px 0 20px 0;">{{ message|nl2br }}</div>
<p>Please reply through <strong>1:1 Inquiry</strong> on our website. We will let you know the result after reviewing your reply.</p>$tpl$),
  ('payout_hedge_info_request', 'ko', $tpl$[Altos Funding] 펀디드 출금 신청 확인을 위한 소명 요청 (MT4 {{ mt4_login }})$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">소명 요청 안내</h2>
<p>{{ user_name }}님, 안녕하세요.</p>
<p>아래 펀디드 계좌의 수익 출금 신청을 확인하는 중에, 다른 펀디드 계좌와 거의 같은 시각에 반대 방향으로 진입한 거래가 확인되었습니다. 확인이 끝날 때까지 출금 처리가 보류됩니다.</p>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">MT4 계좌</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ mt4_login }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">출금 신청 번호</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ payout_id }}</td></tr></table>
<p><strong>요청 내용</strong></p>
<div style="background-color:#f5f4fb;border-radius:8px;padding:16px;margin:8px 0 20px 0;">{{ message|nl2br }}</div>
<p>웹사이트의 <strong>1:1 문의</strong>로 답변해 주세요. 답변 내용을 확인한 뒤 결과를 안내해 드립니다.</p>$tpl$)
on conflict (template_id, locale) do nothing;
