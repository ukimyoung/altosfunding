import { useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import type { ViolationDetail, ViolationItem, ViolationTier } from '@/api/violation';
import { AccountDetailDrawer } from '../../components/accounts/AccountDetailDrawer';
import {
  DataTable,
  TablePagination,
  buildPaginationItems,
  buildPaginationSummary,
  getPaginationRange,
} from '../../components/shared/DataTable';
import { ModalCloseBtn } from '../../components/shared/ModalCloseButton';
import {
  DateRangeFilter,
  SEARCH_DEBOUNCE_MS,
  SearchField,
  SelectFilter,
  TableFilterBar,
} from '../../components/shared/TableFilters';
import { ROUTE_BY_PAGE_ID, getMemberDetailRoute } from '../../config/navigation';
import { useAppShell } from '../../layouts/AppShell';
import { useListCatalogProductsQuery } from '../../queries/catalogProducts';
import {
  useViolationDetailQuery,
  useViolationSummaryQuery,
  useViolationsQuery,
} from '../../queries/violations';
import { tok } from '../../theme/tokens';
import { formatKstDateTimeParts, formatUsdMoney } from '../../utils/utils';

// 트레이더 관리 > 규정 위반 이력 (2026-12-10 재설계)
// 상단 탭으로 챌린지 계좌 / 펀디드 계좌를 나눠, 계좌가 왜 탈락·정지됐는지 한 화면에서 본다.
// 한 줄 = 위반 1건 (자동 감지·최종 판정 미달·양방향 위반 확정·관리자 비활성/영구정지). 조회 전용.

const PAGE_SIZE = 20;
const DEFAULT_DAYS = 5; // 화면을 열 때 기본 기간: 오늘 포함 최근 5일 (KST)
const mono = "'DM Mono', monospace";

type BadgeStyle = { label: string; color: string };

const RULE_LABEL: Record<string, string> = {
  MAX_DRAWDOWN: 'Max Drawdown',
  DAILY_LOSS: 'Daily Loss',
  CONSISTENCY: 'Consistency',
  PROFIT_TARGET: '수익 목표 미달',
  MIN_TRADING_DAYS: '최소 거래일 미달',
  HEDGE: '양방향 거래',
  FREEZE: '비활성',
  BAN: '영구정지',
};

const KIND_BADGE: Record<string, BadgeStyle> = {
  VIOLATION: { label: '위반', color: '#DC2626' },
  HALT: { label: '하루 정지', color: '#EA580C' },
  WARNING: { label: '경고', color: '#CA8A04' },
  SHORTFALL: { label: '미달', color: '#2563EB' },
  ADMIN: { label: '관리자 조치', color: '#6B7280' },
};

const RESULT_BADGE: Record<string, BadgeStyle> = {
  PENDING: { label: '판정 전', color: '#6B7280' },
  HOLD: { label: '결과 확인 중', color: '#D97706' },
  PASSED: { label: '합격', color: '#16A34A' },
  FAILED: { label: '불합격', color: '#DC2626' },
};

const ACCOUNT_STATUS_LABEL: Record<string, string> = {
  PENDING: '대기',
  ACTIVE: '진행 중',
  CLOSED: '종료(판정 전)',
  PASSED: '합격',
  FAILED: '탈락',
  INACTIVE: '비활성',
  BANNED: '영구정지',
  CANCELLED: '취소',
  PENDING_PAYOUT: '출금 대기',
};

const HISTORY_ACTION_LABEL: Record<string, string> = {
  RULE_VIOLATION: '규정 위반',
  EVALUATION: '최종 판정',
  HEDGE: '양방향 검토',
  FREEZE: '비활성',
  UNFREEZE: '활성 복귀',
  BAN: '영구정지',
  PAYOUT_REQUEST: '출금 신청',
  PAYOUT_EXECUTED: '출금 지급',
  PAYOUT_REJECTED: '출금 반려',
};

const RULESET_LABEL: Record<string, string> = {
  id: '룰셋 ID',
  name: '룰셋 이름',
  dd_calc_method: 'DD 계산 방식',
  max_dd_normal_amt: 'Max DD (일반, $)',
  max_dd_normal_pct: 'Max DD (일반, %)',
  max_dd_vip_amt: 'Max DD (VIP, $)',
  max_dd_vip_pct: 'Max DD (VIP, %)',
  daily_loss_limit_amt: 'Daily Loss 한도 ($)',
  daily_loss_limit_pct: 'Daily Loss 한도 (%)',
  profit_target_amt: '수익 목표 ($)',
  profit_target_pct: '수익 목표 (%)',
  min_trading_days: '최소 거래일',
  consistency_pct: 'Consistency 기준 (%)',
};

const DAILY_STAT_LABEL: [string, string, 'money' | 'text'][] = [
  ['start_balance', '시작 잔고', 'money'],
  ['start_equity', '시작 평가금액', 'money'],
  ['close_balance', '마감 잔고', 'money'],
  ['close_equity', '마감 평가금액', 'money'],
  ['day_pnl', '하루 손익', 'money'],
  ['low_equity', '최저 평가금액', 'money'],
  ['high_equity', '최고 평가금액', 'money'],
  ['dd_floor_before', '기준선 (마감 전)', 'money'],
  ['dd_floor_after', '기준선 (마감 후)', 'money'],
  ['fills_count', '체결 수', 'text'],
];

const RULE_OPTIONS: Record<ViolationTier, string[]> = {
  CHALLENGE: ['MAX_DRAWDOWN', 'CONSISTENCY', 'PROFIT_TARGET', 'MIN_TRADING_DAYS', 'HEDGE', 'FREEZE', 'BAN'],
  FUNDED: ['MAX_DRAWDOWN', 'DAILY_LOSS', 'FREEZE', 'BAN'],
};
const KIND_OPTIONS: Record<ViolationTier, string[]> = {
  CHALLENGE: ['VIOLATION', 'WARNING', 'SHORTFALL', 'ADMIN'],
  FUNDED: ['VIOLATION', 'HALT', 'ADMIN'],
};
const STATUS_OPTIONS: Record<ViolationTier, string[]> = {
  CHALLENGE: ['ACTIVE', 'CLOSED', 'PASSED', 'FAILED', 'INACTIVE', 'BANNED'],
  FUNDED: ['ACTIVE', 'PENDING_PAYOUT', 'FAILED', 'INACTIVE', 'BANNED'],
};

// ── 날짜 ──────────────────────────────────────────────────

const kstToday = () => {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Seoul',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
  return parts; // YYYY-MM-DD
};

const shiftDate = (value: string, days: number) => {
  const d = new Date(`${value}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
};

const defaultRange = () => {
  const today = kstToday();
  return { from: shiftDate(today, -(DEFAULT_DAYS - 1)), to: today };
};

// ── 표시 ──────────────────────────────────────────────────

const money = (value: number | null | undefined) =>
  value == null || Number.isNaN(Number(value)) ? '—' : formatUsdMoney(Number(value));
const dateTime = (value: string | null | undefined) => {
  if (!value) return '—';
  const { date, time } = formatKstDateTimeParts(value);
  return `${date} ${time.slice(0, 5)}`;
};
const capitalShort = (value: number | null | undefined) =>
  value == null ? '—' : formatUsdMoney(Number(value), { maximumFractionDigits: 0 });
const shortDate = (value: string | null | undefined) => (value ? value.slice(5).replace('-', '/') : '');
const pct = (value: number | null | undefined) => (value == null ? '—' : `${Number(Number(value).toFixed(2))}%`);

const tradingDays = (item: ViolationItem) => {
  if (!item.trading_date_from) return '—';
  if (item.rule_key === 'CONSISTENCY' && item.days > 1) {
    return `${item.days}일 (${shortDate(item.trading_date_from)}~${shortDate(item.trading_date_to)})`;
  }
  return item.trading_date_from;
};

const measureText = (item: ViolationItem) => {
  const { observed_value: v, limit_value: l } = item;
  switch (item.rule_key) {
    case 'MAX_DRAWDOWN':
      if (v == null) return item.detail ?? '—';
      return `${item.tier === 'CHALLENGE' ? '마감 평가금액' : '평가금액'} ${money(v)} ≤ 기준선 ${money(l)}`;
    case 'DAILY_LOSS':
      return `손실 ${money(v)} ≥ 한도 ${money(l)}`;
    case 'CONSISTENCY':
      return v == null ? item.detail ?? '—' : `${pct(v)} > 기준 ${pct(l)}`;
    case 'PROFIT_TARGET':
      return `수익 ${money(v)} / 목표 ${money(l)}`;
    case 'MIN_TRADING_DAYS':
      return `거래일 ${v ?? '—'}일 / 최소 ${l ?? '—'}일`;
    case 'HEDGE':
      return `짝 거래 ${v ?? 0}건`;
    default:
      return item.detail || '—';
  }
};

const actorText = (item: { actor_name: string | null; actor_email: string | null }) =>
  item.actor_name || item.actor_email || null;

const actionText = (item: ViolationItem) => {
  const actor = actorText(item);
  switch (item.action) {
    case 'CLOSE_ALL+READ_ONLY+FAILED':
      return '청산 · 읽기 전용 · 탈락';
    case 'CLOSE_ALL+READ_ONLY_DAY': {
      const until = item.trading_halted_until;
      // 지금 정지 중이어도 해제 시각은 그 정지를 만든 (최근 하루 안의) 위반에만 붙인다
      const untilMs = until ? new Date(until).getTime() : 0;
      const detectedMs = item.detected_at ? new Date(item.detected_at).getTime() : 0;
      const active = untilMs > Date.now() && detectedMs > untilMs - 30 * 3600 * 1000;
      return active ? `청산 · 하루 정지 (해제 ${dateTime(until).slice(5, 16)})` : '청산 · 하루 정지';
    }
    case 'FINAL_EVALUATION':
      return actor ? `최종 판정 반영 (${actor})` : '최종 판정 반영 (자동)';
    case 'NONE':
      return '없음 (종료 때 판정)';
    case 'FAILED':
      return `탈락 처리${actor ? ` · ${actor}` : ''}`;
    case 'INACTIVE':
      return `비활성${actor ? ` · ${actor}` : ''}`;
    case 'BANNED':
      return `영구정지${actor ? ` · ${actor}` : ''}`;
    default:
      return item.action || '—';
  }
};

const ruleBadgeColor = (item: ViolationItem) => (KIND_BADGE[item.kind] ?? KIND_BADGE.ADMIN).color;

// ── 페이지 ────────────────────────────────────────────────

type Tokens = ReturnType<typeof tok>;

type CardSpec = {
  key: string;
  label: string;
  value: number | undefined;
  color: string;
  sub?: ReactNode;
  filter: Record<string, string | null>;
};

export function ViolationHistoryPage() {
  const { dark } = useAppShell();
  const t = tok(dark);
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const tier: ViolationTier = searchParams.get('tab') === 'funded' ? 'FUNDED' : 'CHALLENGE';
  const range = useMemo(defaultRange, []);
  const dateFrom = searchParams.get('date_from') ?? range.from;
  const dateTo = searchParams.get('date_to') ?? range.to;
  const keyword = searchParams.get('q') ?? '';
  const rule = searchParams.get('rule') ?? 'all';
  const kind = searchParams.get('kind') ?? 'all';
  const status = searchParams.get('status') ?? 'all';
  const result = searchParams.get('result') ?? 'all';
  const product = searchParams.get('product') ?? 'all';
  const halted = searchParams.get('halted') === '1';
  const minDailyLoss = searchParams.get('dl') ?? 'all';
  const currentPage = Math.max(1, Number(searchParams.get('page') ?? '1') || 1);
  const selectedId = searchParams.get('id');
  const [searchDraft, setSearchDraft] = useState(keyword);
  const [accountDrawer, setAccountDrawer] = useState<ViolationItem | null>(null);

  const updateParams = (updates: Record<string, string | number | null | undefined>) => {
    const next = new URLSearchParams(searchParams);
    Object.entries(updates).forEach(([key, value]) => {
      if (value === null || value === undefined || value === '' || value === 'all') next.delete(key);
      else next.set(key, String(value));
    });
    setSearchParams(next, { replace: true });
  };

  useEffect(() => setSearchDraft(keyword), [keyword]);
  useEffect(() => {
    const q = searchDraft.trim();
    if (q === keyword) return;
    const timer = window.setTimeout(() => updateParams({ q: q || null, page: 1 }), SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [searchDraft, keyword]);

  const listParams = useMemo(
    () => ({
      tier,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      keyword: keyword || undefined,
      rule_key: rule !== 'all' ? rule : undefined,
      kind: kind !== 'all' ? kind : undefined,
      account_status: status !== 'all' ? status : undefined,
      result: tier === 'CHALLENGE' && result !== 'all' ? result : undefined,
      product_id: product !== 'all' ? product : undefined,
      halted_only: tier === 'FUNDED' && halted ? true : undefined,
      min_daily_loss: tier === 'FUNDED' && minDailyLoss !== 'all' ? Number(minDailyLoss) : undefined,
      page: currentPage,
      size: PAGE_SIZE,
    }),
    [tier, dateFrom, dateTo, keyword, rule, kind, status, result, product, halted, minDailyLoss, currentPage],
  );
  const listQuery = useViolationsQuery(listParams);
  const summaryQuery = useViolationSummaryQuery({ date_from: dateFrom || undefined, date_to: dateTo || undefined });
  const productsQuery = useListCatalogProductsQuery({ tier_type: tier, size: 100 });

  const rows = listQuery.data?.items ?? [];
  const totalCount = listQuery.data?.total ?? 0;
  const totalPages = Math.max(1, listQuery.data?.pages ?? 1);
  const safePage = Math.min(Math.max(1, listQuery.data?.page ?? currentPage), totalPages);
  const paginationRange = getPaginationRange({
    totalItems: totalCount,
    currentPage: safePage,
    pageSize: listQuery.data?.size ?? PAGE_SIZE,
    currentPageItemCount: rows.length,
  });

  const summary = summaryQuery.data;
  const c = summary?.challenge;
  const f = summary?.funded;
  const cards: CardSpec[] =
    tier === 'CHALLENGE'
      ? [
          { key: 'mdd', label: 'Max Drawdown 위반', value: c?.max_drawdown_accounts, color: '#DC2626',
            filter: { rule: 'MAX_DRAWDOWN', kind: null, status: null } },
          { key: 'cw', label: 'Consistency 경고 (진행 중)', value: c?.consistency_warning_active, color: '#CA8A04',
            filter: { rule: 'CONSISTENCY', kind: 'WARNING', status: 'ACTIVE' } },
          { key: 'cf', label: 'Consistency 최종 위반', value: c?.consistency_failed, color: '#DC2626',
            filter: { rule: 'CONSISTENCY', kind: 'VIOLATION', status: null } },
          { key: 'pt', label: '수익 목표 미달', value: c?.profit_target_shortfall, color: '#2563EB',
            filter: { rule: 'PROFIT_TARGET', kind: null, status: null } },
          { key: 'md', label: '최소 거래일 미달', value: c?.min_trading_days_shortfall, color: '#2563EB',
            filter: { rule: 'MIN_TRADING_DAYS', kind: null, status: null } },
          {
            key: 'hd',
            label: '양방향 거래 위반 확정',
            value: c?.hedge_confirmed,
            color: '#DC2626',
            filter: { rule: 'HEDGE', kind: null, status: null },
            sub:
              (c?.hedge_reviews_open ?? 0) > 0 ? (
                <span
                  role="link"
                  onClick={(e) => {
                    e.stopPropagation();
                    navigate(ROUTE_BY_PAGE_ID['hedge-review']);
                  }}
                  style={{ color: '#D97706', textDecoration: 'underline', cursor: 'pointer' }}
                >
                  검토 대기 {c?.hedge_reviews_open}건 →
                </span>
              ) : (
                '검토 대기 없음'
              ),
          },
        ]
      : [
          { key: 'mdd', label: 'Max Drawdown 위반 (계좌 종료)', value: f?.max_drawdown_accounts, color: '#DC2626',
            sub: '계좌 수', filter: { rule: 'MAX_DRAWDOWN', kind: null, halted: null } },
          { key: 'dl', label: 'Daily Loss 발생', value: f?.daily_loss_events, color: '#EA580C',
            sub: f ? `${f.daily_loss_accounts}개 계좌` : undefined, filter: { rule: 'DAILY_LOSS', kind: null, halted: null } },
          { key: 'halt', label: '지금 하루 정지 중', value: f?.halted_now, color: '#EA580C',
            sub: '기간과 무관한 현재 수', filter: { rule: null, kind: null, halted: '1' } },
          { key: 'adm', label: '관리자 비활성·영구정지', value: f?.admin_action_accounts, color: '#6B7280',
            sub: '계좌 수', filter: { rule: null, kind: 'ADMIN', halted: null } },
        ];
  const cardActive = (card: CardSpec) =>
    Object.entries(card.filter).every(([k, v]) => {
      const current = k === 'halted' ? (halted ? '1' : null) : (searchParams.get(k) ?? null);
      return current === v;
    });

  const tabCount = (value: number | undefined) => (value == null ? '' : ` ${value.toLocaleString()}`);
  const switchTab = (next: ViolationTier) =>
    updateParams({
      tab: next === 'FUNDED' ? 'funded' : null,
      rule: null,
      kind: null,
      status: null,
      result: null,
      product: null,
      halted: null,
      dl: null,
      page: 1,
      id: null,
    });

  const resetFilters = () =>
    setSearchParams(new URLSearchParams(tier === 'FUNDED' ? { tab: 'funded' } : {}), { replace: true });

  const selectStyle = {
    height: 36,
    fontSize: 13,
    paddingLeft: 12,
    background: t.surface2,
    borderColor: t.border,
    textColor: t.text,
    iconColor: t.text,
  };

  const productOptions = [
    { value: 'all', label: '상품: 전체' },
    ...((productsQuery.data?.items ?? []).map((p) => ({
      value: p.product_id,
      label: p.name || p.product_id,
    })) ?? []),
  ];

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: '100vh' }}>
      <div style={{ marginBottom: 20 }}>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: t.text, margin: 0, marginBottom: 8 }}>규정 위반 이력</h1>
        <p style={{ fontSize: 13, color: t.textSec, margin: 0, lineHeight: 1.6 }}>
          계좌가 왜 탈락·정지됐는지 한 화면에서 확인합니다. 자동 감지된 위반, 대회 최종 판정의 미달, 양방향 거래 위반 확정,
          관리자 비활성·영구정지가 함께 나옵니다. 조회 전용이며, 처리는 각 화면(계좌 관리·양방향 거래 검토)에서 합니다.
        </p>
      </div>

      {/* 탭 */}
      <div style={{ display: 'flex', gap: 4, borderBottom: `1px solid ${t.border}`, marginBottom: 20 }}>
        {(['CHALLENGE', 'FUNDED'] as ViolationTier[]).map((value) => {
          const active = tier === value;
          const count = value === 'CHALLENGE' ? c?.total : f?.total;
          return (
            <button
              key={value}
              type="button"
              onClick={() => !active && switchTab(value)}
              style={{
                padding: '10px 18px',
                border: 'none',
                borderBottom: `2px solid ${active ? t.accent : 'transparent'}`,
                background: 'transparent',
                color: active ? t.text : t.textSec,
                fontSize: 14,
                fontWeight: active ? 600 : 500,
                cursor: 'pointer',
                fontFamily: 'inherit',
                marginBottom: -1,
              }}
            >
              {value === 'CHALLENGE' ? '챌린지 계좌' : '펀디드 계좌'}
              <span style={{ marginLeft: 6, fontSize: 12, color: active ? t.accent : t.textHint, fontFamily: mono }}>
                {tabCount(count)}
              </span>
            </button>
          );
        })}
      </div>

      {/* 요약 카드 */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: `repeat(${cards.length}, minmax(0, 1fr))`,
          gap: 12,
          marginBottom: 20,
        }}
      >
        {cards.map((card) => {
          const active = cardActive(card);
          return (
            <button
              key={card.key}
              type="button"
              onClick={() =>
                updateParams(
                  active
                    ? { ...Object.fromEntries(Object.keys(card.filter).map((k) => [k, null])), page: 1 }
                    : { ...card.filter, page: 1 },
                )
              }
              style={{
                textAlign: 'left',
                padding: '14px 16px',
                background: t.surface,
                borderRadius: 12,
                border: `1px solid ${active ? card.color : t.border}`,
                borderLeft: `4px solid ${card.color}`,
                cursor: 'pointer',
                fontFamily: 'inherit',
              }}
            >
              <div style={{ fontSize: 11, color: t.textSec, marginBottom: 6 }}>{card.label}</div>
              <div style={{ fontSize: 26, fontWeight: 600, color: card.color }}>
                {card.value == null ? (summaryQuery.isError ? '—' : '...') : card.value.toLocaleString()}
              </div>
              <div style={{ fontSize: 11, color: t.textHint, marginTop: 4, minHeight: 15 }}>
                {card.sub ?? (tier === 'CHALLENGE' ? '계좌 수' : '건수')}
              </div>
            </button>
          );
        })}
      </div>

      {/* 필터 */}
      <TableFilterBar
        background={t.surface}
        borderColor={t.border}
        containerStyle={{ display: 'block', padding: '16px 20px', marginBottom: 20 }}
      >
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
          <DateRangeFilter
            startValue={dateFrom}
            onStartChange={(value) => updateParams({ date_from: value || range.from, page: 1 })}
            endValue={dateTo}
            onEndChange={(value) => updateParams({ date_to: value || range.to, page: 1 })}
            startMax={dateTo || undefined}
            endMin={dateFrom || undefined}
            height={36}
            fontSize={13}
            background={t.surface2}
            borderColor={t.border}
            textColor={t.text}
          />
          <SelectFilter
            value={rule}
            onChange={(value) => updateParams({ rule: value, page: 1 })}
            width={170}
            {...selectStyle}
            options={[
              { value: 'all', label: '규정: 전체' },
              ...RULE_OPTIONS[tier].map((k) => ({ value: k, label: RULE_LABEL[k] })),
            ]}
          />
          <SelectFilter
            value={kind}
            onChange={(value) => updateParams({ kind: value, page: 1 })}
            width={140}
            {...selectStyle}
            options={[
              { value: 'all', label: '구분: 전체' },
              ...KIND_OPTIONS[tier].map((k) => ({ value: k, label: KIND_BADGE[k].label })),
            ]}
          />
          <SelectFilter
            value={product}
            onChange={(value) => updateParams({ product: value, page: 1 })}
            width={180}
            {...selectStyle}
            options={productOptions}
          />
          <SelectFilter
            value={status}
            onChange={(value) => updateParams({ status: value, page: 1 })}
            width={160}
            {...selectStyle}
            options={[
              { value: 'all', label: '계좌 상태: 전체' },
              ...STATUS_OPTIONS[tier].map((k) => ({ value: k, label: ACCOUNT_STATUS_LABEL[k] ?? k })),
            ]}
          />
          {tier === 'CHALLENGE' ? (
            <SelectFilter
              value={result}
              onChange={(value) => updateParams({ result: value, page: 1 })}
              width={160}
              {...selectStyle}
              options={[
                { value: 'all', label: '최종 판정: 전체' },
                ...Object.entries(RESULT_BADGE).map(([k, v]) => ({ value: k, label: v.label })),
              ]}
            />
          ) : (
            <>
              <SelectFilter
                value={minDailyLoss}
                onChange={(value) => updateParams({ dl: value, page: 1 })}
                width={170}
                {...selectStyle}
                options={[
                  { value: 'all', label: 'Daily Loss 누적: 전체' },
                  { value: '2', label: 'Daily Loss 2회 이상' },
                  { value: '3', label: 'Daily Loss 3회 이상' },
                  { value: '5', label: 'Daily Loss 5회 이상' },
                ]}
              />
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, color: t.text, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={halted}
                  onChange={(e) => updateParams({ halted: e.target.checked ? '1' : null, page: 1 })}
                />
                지금 하루 정지 중인 계좌만
              </label>
            </>
          )}
          <SearchField
            value={searchDraft}
            onChange={setSearchDraft}
            placeholder="MT4 번호 / 이름 / 이메일 / 대회"
            minWidth={240}
            height={36}
            fontSize={13}
            iconLeft={12}
            iconSize={16}
            paddingLeft={36}
            background={t.surface2}
            borderColor={t.border}
            textColor={t.text}
            iconColor={t.text}
          />
          <button
            type="button"
            onClick={resetFilters}
            style={{
              height: 36,
              padding: '0 14px',
              borderRadius: 8,
              border: `1px solid ${t.border}`,
              background: 'transparent',
              color: t.textSec,
              fontSize: 13,
              cursor: 'pointer',
              fontFamily: 'inherit',
            }}
          >
            초기화
          </button>
        </div>
        <div style={{ fontSize: 12, color: t.textHint, marginTop: 10 }}>
          기간 = 감지(판정·처리) 시각의 한국 날짜, 기본 최근 {DEFAULT_DAYS}일 · 최신순
          {tier === 'CHALLENGE' && ' · Consistency 경고는 계좌당 한 줄로 묶어 보여 줍니다'}
        </div>
      </TableFilterBar>

      {/* 표 */}
      <DataTable
        columns={
          tier === 'CHALLENGE'
            ? [
                { key: 'at', label: '감지 시각', width: '10%' },
                { key: 'rule', label: '규정', width: '11%' },
                { key: 'account', label: 'MT4 계좌', width: '10%' },
                { key: 'user', label: '회원', width: '13%' },
                { key: 'challenge', label: '대회', width: '10%' },
                { key: 'measure', label: '측정값 / 한도', width: '14%' },
                { key: 'date', label: '거래일', width: '9%' },
                { key: 'action', label: '조치', width: '10%' },
                { key: 'status', label: '계좌 상태', width: '6%' },
                { key: 'result', label: '최종 판정', width: '7%' },
              ]
            : [
                { key: 'at', label: '감지 시각', width: '10%' },
                { key: 'rule', label: '규정', width: '11%' },
                { key: 'account', label: 'MT4 계좌', width: '10%' },
                { key: 'user', label: '회원', width: '14%' },
                { key: 'source', label: '원 챌린지', width: '8%' },
                { key: 'measure', label: '측정값 / 한도', width: '17%' },
                { key: 'date', label: '거래일', width: '8%' },
                { key: 'action', label: '조치', width: '12%' },
                { key: 'status', label: '계좌 상태', width: '6%' },
                { key: 'dl', label: 'DL 누적', width: '4%' },
              ]
        }
        rows={rows}
        isLoading={listQuery.isLoading}
        rowKey={(row) => row.event_id}
        onRowClick={(row) => updateParams({ id: row.event_id })}
        rowStyle={(row, i, isHovered) => ({
          height: 60,
          background: row.event_id === selectedId ? `${t.accent}14` : isHovered ? t.surface2 : 'transparent',
          borderBottom: i < rows.length - 1 ? `1px solid ${t.border}` : 'none',
          cursor: 'pointer',
        })}
        shellStyle={{
          background: t.surface,
          border: `1px solid ${t.border}`,
          borderRadius: 12,
          overflow: 'hidden',
        }}
        tableStyle={{ width: '100%', borderCollapse: 'collapse', tableLayout: 'fixed' }}
        headerRowStyle={{ background: t.surface2, borderBottom: `1px solid ${t.border}` }}
        headerCellStyle={{
          padding: '12px 10px',
          textAlign: 'left',
          fontSize: 11,
          fontWeight: 600,
          color: t.textSec,
          whiteSpace: 'nowrap',
        }}
        emptyState={
          <div style={{ padding: 28, textAlign: 'center', color: t.textHint, fontSize: 13 }}>
            {listQuery.isLoading
              ? '불러오는 중입니다.'
              : listQuery.isError
                ? '목록을 불러오지 못했습니다.'
                : '선택한 기간에 위반 기록이 없습니다.'}
          </div>
        }
        footer={
          totalCount > 0 ? (
            <TablePagination
              summary={buildPaginationSummary({
                totalItems: totalCount,
                start: paginationRange.start,
                end: paginationRange.end,
              })}
              containerStyle={{ padding: '12px 16px' }}
              borderColor={t.border}
              textColor={t.textHint}
              activeBackground={t.accent}
              inactiveBackground={t.surface2}
              inactiveBorderColor={t.border}
              items={buildPaginationItems({
                currentPage: safePage,
                totalPages,
                onPageChange: (page) => updateParams({ page }),
              })}
            />
          ) : null
        }
        rowRenderer={(row: ViolationItem) => <ViolationRow row={row} t={t} />}
      />

      {selectedId && (
        <ViolationDrawer
          eventId={selectedId}
          t={t}
          onClose={() => updateParams({ id: null })}
          onSelect={(id) => updateParams({ id })}
          onOpenAccount={setAccountDrawer}
          onOpenMember={(userId) => navigate(getMemberDetailRoute(userId))}
          onOpenHedge={(reviewId) => navigate(`${ROUTE_BY_PAGE_ID['hedge-review']}?id=${reviewId}`)}
        />
      )}

      {accountDrawer && (
        <AccountDetailDrawer
          acct={{
            id: String(accountDrawer.mt4_login ?? accountDrawer.account_id),
            accountId: accountDrawer.account_id,
            mt4Login: accountDrawer.mt4_login,
            size: money(accountDrawer.capital),
            type: accountDrawer.product_name ?? '',
            period: '',
            balance: '',
            profit: '',
            profitColor: t.textSec,
            status: accountDrawer.account_status,
          }}
          dark={dark}
          useApi
          onClose={() => setAccountDrawer(null)}
        />
      )}
    </div>
  );
}

// ── 표 한 줄 ──────────────────────────────────────────────

const cell = { padding: '10px', overflow: 'hidden', textOverflow: 'ellipsis' } as const;
const ellipsis = { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' } as const;

function Pill({ label, color, small }: { label: string; color: string; small?: boolean }) {
  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        padding: small ? '1px 6px' : '3px 9px',
        borderRadius: 9999,
        fontSize: small ? 10 : 11,
        fontWeight: 600,
        color,
        background: `${color}14`,
        border: `1px solid ${color}40`,
        whiteSpace: 'nowrap',
      }}
    >
      {label}
    </span>
  );
}

function RuleCell({ row }: { row: ViolationItem }) {
  const kindBadge = KIND_BADGE[row.kind] ?? KIND_BADGE.ADMIN;
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 4, alignItems: 'flex-start' }}>
      <Pill label={RULE_LABEL[row.rule_key] ?? row.rule_key} color={ruleBadgeColor(row)} />
      {row.kind !== 'ADMIN' && row.kind !== 'SHORTFALL' && (
        <span style={{ fontSize: 10, color: kindBadge.color }}>{kindBadge.label}</span>
      )}
    </div>
  );
}

// 비활성·영구정지 계좌는 대회 판정과 상관없이 멈춘 계좌라 '판정 전'으로 보이지 않게 한다
const resultBadgeOf = (row: ViolationItem) =>
  !row.final_result || (row.final_result === 'PENDING' && ['INACTIVE', 'BANNED'].includes(row.account_status))
    ? null
    : RESULT_BADGE[row.final_result] ?? null;

function ViolationRow({ row, t }: { row: ViolationItem; t: Tokens }) {
  const resultBadge = resultBadgeOf(row);
  return (
    <>
      <td style={{ ...cell, fontSize: 12, color: t.textSec, fontFamily: mono }}>{dateTime(row.detected_at)}</td>
      <td style={cell}>
        <RuleCell row={row} />
      </td>
      <td style={cell}>
        <div style={{ fontSize: 13, color: t.text, fontFamily: mono }}>{row.mt4_login ?? '—'}</div>
        <div style={{ fontSize: 11, color: t.textHint, ...ellipsis }}>
          {row.product_name ?? '—'} · {capitalShort(row.capital)}
        </div>
      </td>
      <td style={cell}>
        <div style={{ fontSize: 13, fontWeight: 500, color: t.text, ...ellipsis }}>{row.user_name || '—'}</div>
        <div style={{ fontSize: 11, color: t.textHint, ...ellipsis }}>{row.email}</div>
      </td>
      {row.tier === 'CHALLENGE' ? (
        <td style={{ ...cell, fontSize: 12, color: t.textSec }}>
          <div style={ellipsis} title={row.challenge_name ?? ''}>
            {row.challenge_name ?? '—'}
          </div>
        </td>
      ) : (
        <td style={{ ...cell, fontSize: 12, color: t.textSec, fontFamily: mono }}>{row.source_mt4_login ?? '—'}</td>
      )}
      <td style={{ ...cell, fontSize: 12, color: t.text }}>
        <div style={{ lineHeight: 1.4, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
          {measureText(row)}
        </div>
      </td>
      <td style={{ ...cell, fontSize: 12, color: t.textSec, fontFamily: mono }}>{tradingDays(row)}</td>
      <td style={{ ...cell, fontSize: 12, color: t.textSec }}>
        <div style={{ lineHeight: 1.4, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
          {actionText(row)}
        </div>
      </td>
      <td style={{ ...cell, fontSize: 12, color: t.text }}>
        {ACCOUNT_STATUS_LABEL[row.account_status] ?? row.account_status}
      </td>
      {row.tier === 'CHALLENGE' ? (
        <td style={cell}>{resultBadge ? <Pill label={resultBadge.label} color={resultBadge.color} small /> : '—'}</td>
      ) : (
        <td style={{ ...cell, fontSize: 13, fontWeight: 600, fontFamily: mono, color: row.daily_loss_count > 1 ? '#EA580C' : t.textSec }}>
          {row.daily_loss_count}
        </td>
      )}
    </>
  );
}

// ── 상세 창 ───────────────────────────────────────────────

function Section({ title, children, t }: { title: string; children: ReactNode; t: Tokens }) {
  return (
    <div style={{ marginBottom: 20 }}>
      <div style={{ fontSize: 12, fontWeight: 600, color: t.textSec, marginBottom: 8 }}>{title}</div>
      {children}
    </div>
  );
}

function KeyValues({ rows, t }: { rows: [string, ReactNode][]; t: Tokens }) {
  return (
    <div style={{ border: `1px solid ${t.border}`, borderRadius: 10, overflow: 'hidden' }}>
      {rows.map(([label, value], i) => (
        <div
          key={label}
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            gap: 16,
            padding: '8px 12px',
            borderBottom: i < rows.length - 1 ? `1px solid ${t.border}` : 'none',
            fontSize: 12,
          }}
        >
          <span style={{ color: t.textHint, flexShrink: 0 }}>{label}</span>
          <span style={{ color: t.text, textAlign: 'right', wordBreak: 'break-word' }}>{value}</span>
        </div>
      ))}
    </div>
  );
}

function SmallButton({ children, onClick, t }: { children: ReactNode; onClick: () => void; t: Tokens }) {
  return (
    <button
      type="button"
      onClick={onClick}
      style={{
        height: 30,
        padding: '0 12px',
        borderRadius: 8,
        border: `1px solid ${t.border2}`,
        background: t.surface2,
        color: t.text,
        fontSize: 12,
        cursor: 'pointer',
        fontFamily: 'inherit',
        whiteSpace: 'nowrap',
      }}
    >
      {children}
    </button>
  );
}

function ViolationDrawer({
  eventId,
  t,
  onClose,
  onSelect,
  onOpenAccount,
  onOpenMember,
  onOpenHedge,
}: {
  eventId: string;
  t: Tokens;
  onClose: () => void;
  onSelect: (eventId: string) => void;
  onOpenAccount: (item: ViolationItem) => void;
  onOpenMember: (userId: string) => void;
  onOpenHedge: (reviewId: string) => void;
}) {
  const { data, isLoading, isError } = useViolationDetailQuery(eventId);

  return (
    <div
      onClick={(e) => e.target === e.currentTarget && onClose()}
      style={{ position: 'fixed', inset: 0, zIndex: 100, background: 'rgba(0,0,0,0.35)', display: 'flex', justifyContent: 'flex-end' }}
    >
      <div
        style={{
          width: 600,
          maxWidth: '100%',
          height: '100%',
          overflowY: 'auto',
          background: t.surface,
          boxShadow: '-8px 0 32px rgba(0,0,0,0.18)',
          padding: '22px 24px 40px',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <span style={{ fontSize: 16, fontWeight: 600, color: t.text }}>위반 상세</span>
          <ModalCloseBtn onClick={onClose} t={t} />
        </div>
        {isLoading && <div style={{ fontSize: 13, color: t.textHint }}>불러오는 중입니다.</div>}
        {isError && <div style={{ fontSize: 13, color: '#DC2626' }}>상세를 불러오지 못했습니다.</div>}
        {data && (
          <DrawerBody
            data={data}
            t={t}
            onSelect={onSelect}
            onOpenAccount={onOpenAccount}
            onOpenMember={onOpenMember}
            onOpenHedge={onOpenHedge}
          />
        )}
      </div>
    </div>
  );
}

function DrawerBody({
  data,
  t,
  onSelect,
  onOpenAccount,
  onOpenMember,
  onOpenHedge,
}: {
  data: ViolationDetail;
  t: Tokens;
  onSelect: (eventId: string) => void;
  onOpenAccount: (item: ViolationItem) => void;
  onOpenMember: (userId: string) => void;
  onOpenHedge: (reviewId: string) => void;
}) {
  const resultBadge = resultBadgeOf(data);
  const ruleset = Object.entries(data.ruleset_snapshot ?? {});
  const stat = data.daily_stat;

  return (
    <>
      {/* 머리 */}
      <div style={{ padding: 16, borderRadius: 12, background: t.surface2, marginBottom: 20 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10, flexWrap: 'wrap' }}>
          <RuleCell row={data} />
          {resultBadge && <Pill label={`최종 판정: ${resultBadge.label}`} color={resultBadge.color} />}
        </div>
        <div style={{ fontSize: 15, fontWeight: 600, color: t.text, marginBottom: 4 }}>{measureText(data)}</div>
        <div style={{ fontSize: 12, color: t.textSec, lineHeight: 1.5 }}>{data.detail}</div>
        <div style={{ display: 'flex', gap: 8, marginTop: 14, flexWrap: 'wrap' }}>
          <SmallButton onClick={() => onOpenAccount(data)} t={t}>
            계좌 상세
          </SmallButton>
          <SmallButton onClick={() => onOpenMember(data.user_id)} t={t}>
            회원 상세
          </SmallButton>
          {data.hedge_review && (
            <SmallButton onClick={() => onOpenHedge(data.hedge_review!.id)} t={t}>
              양방향 검토 열기
            </SmallButton>
          )}
        </div>
      </div>

      <Section title="위반 정보" t={t}>
        <KeyValues
          t={t}
          rows={[
            ['감지 시각', dateTime(data.detected_at)],
            ['거래일', tradingDays(data)],
            ['조치', actionText(data)],
            ['MT4 계좌', `${data.mt4_login ?? '—'} (${data.tier === 'CHALLENGE' ? '챌린지' : '펀디드'})`],
            ['상품', `${data.product_name ?? '—'} · ${money(data.capital)}`],
            ...(data.tier === 'CHALLENGE'
              ? ([['대회', data.challenge_name ?? '—']] as [string, ReactNode][])
              : ([
                  ['원 챌린지 계좌', data.source_mt4_login ?? '—'],
                  ['Daily Loss 누적', `${data.daily_loss_count}회`],
                ] as [string, ReactNode][])),
            ['회원', `${data.user_name ?? '—'} · ${data.email ?? ''}`],
            ['현재 계좌 상태', ACCOUNT_STATUS_LABEL[data.account_status] ?? data.account_status],
          ]}
        />
      </Section>

      {ruleset.length > 0 && (
        <Section title="감지 당시 룰셋 값" t={t}>
          <KeyValues t={t} rows={ruleset.map(([k, v]) => [RULESET_LABEL[k] ?? k, String(v)])} />
        </Section>
      )}

      {stat && (
        <Section title={`그날 일일 결산 (${stat.trading_date})`} t={t}>
          <KeyValues
            t={t}
            rows={DAILY_STAT_LABEL.map(([k, label, type]) => [
              label,
              type === 'money' ? money(stat[k] as number | null) : String(stat[k] ?? '—'),
            ])}
          />
        </Section>
      )}

      {data.daily_warnings.length > 0 && (
        <Section title="Consistency 날짜별 경고" t={t}>
          <MiniTable
            t={t}
            head={['거래일', '비율', '기준', '감지 시각']}
            rows={data.daily_warnings.map((w) => [w.trading_date, pct(w.observed_value), pct(w.limit_value), dateTime(w.detected_at)])}
          />
        </Section>
      )}

      {data.evaluation && (
        <Section title={`최종 판정 (${dateTime(data.evaluation.evaluated_at)})`} t={t}>
          <MiniTable
            t={t}
            head={['룰', '결과', '내용']}
            rows={data.evaluation.checks.map((ch) => [
              ch.label,
              <span key="r" style={{ color: ch.passed ? '#16A34A' : '#DC2626', fontWeight: 600 }}>
                {ch.passed ? '통과' : '위반'}
              </span>,
              ch.detail ?? '',
            ])}
          />
        </Section>
      )}

      {data.hedge_review && (
        <Section title="양방향 거래 검토" t={t}>
          <KeyValues
            t={t}
            rows={[
              ['짝 거래 / 상대 계좌', `${data.hedge_review.pairs_count}건 / ${data.hedge_review.counterpart_accounts}개`],
              [
                '연관 근거',
                [
                  data.hedge_review.same_user && '같은 회원',
                  data.hedge_review.same_ip && '같은 IP',
                  data.hedge_review.referral && '추천 관계',
                ]
                  .filter(Boolean)
                  .join(', ') || '없음',
              ],
              ['결정 시각', dateTime(data.hedge_review.decided_at)],
              ['결정 사유', data.hedge_review.decision_reason ?? '—'],
            ]}
          />
        </Section>
      )}

      <Section title={`이 계좌의 위반 기록 (${data.timeline.length})`} t={t}>
        <div style={{ border: `1px solid ${t.border}`, borderRadius: 10, overflow: 'hidden' }}>
          {data.timeline.map((item, i) => {
            const current = item.event_id === data.event_id;
            return (
              <div
                key={item.event_id}
                onClick={() => !current && onSelect(item.event_id)}
                style={{
                  display: 'grid',
                  gridTemplateColumns: '120px 130px 1fr',
                  gap: 10,
                  alignItems: 'center',
                  padding: '8px 12px',
                  fontSize: 12,
                  borderBottom: i < data.timeline.length - 1 ? `1px solid ${t.border}` : 'none',
                  background: current ? `${t.accent}14` : 'transparent',
                  cursor: current ? 'default' : 'pointer',
                }}
              >
                <span style={{ color: t.textSec, fontFamily: mono }}>{dateTime(item.detected_at).slice(0, 16)}</span>
                <span>
                  <Pill label={RULE_LABEL[item.rule_key] ?? item.rule_key} color={ruleBadgeColor(item)} small />
                </span>
                <span style={{ color: t.text, ...ellipsis }}>{measureText(item)}</span>
              </div>
            );
          })}
        </div>
      </Section>

      {data.status_history.length > 0 && (
        <Section title="계좌 상태 이력" t={t}>
          <MiniTable
            t={t}
            head={['시각', '내용', '상태', '처리자 / 사유']}
            rows={data.status_history.map((h) => [
              dateTime(h.created_at).slice(0, 16),
              HISTORY_ACTION_LABEL[h.action] ?? h.action,
              `${ACCOUNT_STATUS_LABEL[h.from_status] ?? h.from_status} → ${ACCOUNT_STATUS_LABEL[h.to_status] ?? h.to_status}`,
              `${h.actor_name || h.actor_email || '시스템'}${h.reason ? ` · ${h.reason}` : ''}`,
            ])}
          />
        </Section>
      )}
    </>
  );
}

function MiniTable({ head, rows, t }: { head: string[]; rows: ReactNode[][]; t: Tokens }) {
  return (
    <div style={{ border: `1px solid ${t.border}`, borderRadius: 10, overflow: 'hidden' }}>
      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
        <thead>
          <tr style={{ background: t.surface2 }}>
            {head.map((h) => (
              <th key={h} style={{ textAlign: 'left', padding: '8px 10px', color: t.textSec, fontWeight: 600, fontSize: 11, whiteSpace: 'nowrap' }}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} style={{ borderTop: `1px solid ${t.border}` }}>
              {r.map((v, j) => (
                <td key={j} style={{ padding: '8px 10px', color: t.text, verticalAlign: 'top', whiteSpace: j < r.length - 1 ? 'nowrap' : 'normal' }}>
                  {v}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
