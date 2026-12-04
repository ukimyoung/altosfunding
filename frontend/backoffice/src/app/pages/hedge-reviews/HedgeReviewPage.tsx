import { useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import { getApiErrorMessage } from '@altosfunding/shared/api/errors';
import type {
  HedgeReview,
  HedgeReviewAction,
  HedgeReviewDetail,
} from '../../../api/hedgeReview';
import {
  DataTable,
  TablePagination,
  buildPaginationItems,
  buildPaginationSummary,
  getPaginationRange,
} from '../../components/shared/DataTable';
import {
  DateRangeFilter,
  SEARCH_DEBOUNCE_MS,
  SearchField,
  SelectFilter,
  TableFilterBar,
} from '../../components/shared/TableFilters';
import { Toast } from '../../components/shared/Toast';
import { getMemberDetailRoute } from '../../config/navigation';
import { useAppShell } from '../../layouts/AppShell';
import {
  useHedgeReviewActionMutation,
  useHedgeReviewQuery,
  useHedgeReviewsQuery,
} from '../../queries/hedgeReviews';
import { formatKstDateTime, formatKstDateTimeParts, formatUsdMoney } from '../../utils/utils';

// 대회 > 양방향 거래 검토
// 대회 종료 판정에서 다른 챌린지 계좌와 거의 동시에 반대 방향으로 진입한 거래(짝)가 나온 합격 예정 계좌는
// 합격이 보류된다. 시스템은 결정하지 않고, 관리자가 근거를 보고 사유를 적어 처리한다.

const PAGE_SIZE = 20;
const PENDING = 'PENDING'; // 처리 대기 = 검토 대기 + 소명 요청
const OVERDUE = 'OVERDUE';

const STATUS_FILTER = [
  { value: PENDING, label: '처리 대기 (검토·소명)' },
  { value: 'All', label: '상태: 전체' },
  { value: 'OPEN', label: '검토 대기' },
  { value: 'INFO_REQUESTED', label: '소명 요청' },
  { value: 'CLEARED', label: '혐의 없음' },
  { value: 'CONFIRMED', label: '위반 확정' },
  { value: OVERDUE, label: '기한 초과' },
] as const;

type BadgeStyle = { label: string; bg: string; color: string; border: string };

const STATUS_BADGE: Record<string, BadgeStyle> = {
  OPEN: { label: '검토 대기', bg: 'rgba(217,119,6,0.1)', color: '#D97706', border: 'rgba(217,119,6,0.2)' },
  INFO_REQUESTED: { label: '소명 요청', bg: 'rgba(37,99,235,0.1)', color: '#2563EB', border: 'rgba(37,99,235,0.2)' },
  CLEARED: { label: '혐의 없음', bg: 'rgba(22,163,74,0.1)', color: '#16A34A', border: 'rgba(22,163,74,0.2)' },
  CONFIRMED: { label: '위반 확정', bg: 'rgba(220,38,38,0.1)', color: '#DC2626', border: 'rgba(220,38,38,0.2)' },
};

const GRAY: BadgeStyle = { label: '', bg: 'rgba(107,114,128,0.12)', color: '#6B7280', border: 'rgba(107,114,128,0.25)' };
const statusBadge = (status: string): BadgeStyle => STATUS_BADGE[status] ?? { ...GRAY, label: status };

const ACCOUNT_STATUS_LABEL: Record<string, string> = {
  CLOSED: '결과 확인 중 (합격 보류)',
  PASSED: '합격 (PASSED)',
  FAILED: '탈락 (FAILED)',
  ACTIVE: '진행 중 (ACTIVE)',
};

const HISTORY_LABEL: Record<string, string> = {
  HOLD: '합격 보류',
  RECORD: '기록',
  INFO_REQUEST: '소명 요청',
  CLEAR: '혐의 없음',
  CONFIRM: '위반 확정',
  REOPEN: '결정 되돌리기',
  NOTE: '회원 메모',
};

const REFERRAL_LABEL: Record<string, string> = {
  SPONSOR: '상대가 추천인',
  SPONSORED: '상대가 피추천인',
};

const parsePageParam = (value: string | null) => {
  const page = Number(value ?? '1');
  return Number.isInteger(page) && page > 0 ? page : 1;
};

const dateOrDash = (value: string | null | undefined) => (value ? formatKstDateTime(value) : '—');
const secondsTime = (value: string | null | undefined) => {
  if (!value) return '—';
  const { date, time } = formatKstDateTimeParts(value);
  return `${date.slice(5)} ${time}`;
};
const num = (value: number | string | null | undefined) => (value == null ? null : Number(value));
const money = (value: number | string | null | undefined) => {
  const n = num(value);
  return n == null || Number.isNaN(n) ? '—' : formatUsdMoney(n);
};
const pnlColor = (value: number | string | null | undefined) => {
  const n = num(value) ?? 0;
  return n > 0 ? '#16A34A' : n < 0 ? '#DC2626' : undefined;
};
const sec = (value: number | string | null | undefined) => {
  const n = num(value);
  if (n == null) return '—';
  if (n < 60) return `${Number.isInteger(n) ? n : n.toFixed(1)}초`;
  if (n < 3600) return `${Math.floor(n / 60)}분${n % 60 ? ` ${Math.round(n % 60)}초` : ''}`;
  return `${Math.floor(n / 3600)}시간 ${Math.round((n % 3600) / 60)}분`;
};

type Tokens = {
  surface: string;
  surface2: string;
  border: string;
  text: string;
  textSec: string;
  textHint: string;
  pageBg: string;
  accent: string;
};

const mono = "'DM Mono', monospace";

export function HedgeReviewPage() {
  const { dark } = useAppShell();
  const [searchParams, setSearchParams] = useSearchParams();
  const searchTerm = searchParams.get('q') ?? '';
  const statusParam = searchParams.get('status');
  const statusFilter = STATUS_FILTER.some((o) => o.value === statusParam) ? (statusParam as string) : PENDING;
  const startDate = searchParams.get('date_from') ?? '';
  const endDate = searchParams.get('date_to') ?? '';
  const currentPage = parsePageParam(searchParams.get('page'));
  const [searchQuery, setSearchQuery] = useState(searchTerm);
  const [selectedId, setSelectedId] = useState<string | null>(searchParams.get('id'));
  const [toast, setToast] = useState<string | null>(null);

  const t: Tokens = {
    surface: dark ? '#0F1829' : '#ffffff',
    surface2: dark ? '#1A2035' : '#F4F5F7',
    border: dark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.09)',
    text: dark ? '#E8EAF0' : '#1A1A1A',
    textSec: dark ? '#8B8FA8' : '#4A4A58',
    textHint: dark ? '#5A6080' : '#A0A0AA',
    pageBg: dark ? '#0A0F1E' : '#F4F5F7',
    accent: '#7C6AF7',
  };

  // 처리 대기·기한 초과는 오래된 건부터, 나머지는 최신순
  const pendingView = statusFilter === PENDING || statusFilter === OVERDUE;
  const listParams = useMemo(
    () => ({
      status:
        statusFilter === PENDING || statusFilter === OVERDUE
          ? 'OPEN,INFO_REQUESTED'
          : statusFilter === 'All'
            ? undefined
            : statusFilter,
      overdue: statusFilter === OVERDUE || undefined,
      q: searchTerm || undefined,
      date_from: startDate || undefined,
      date_to: endDate || undefined,
      sort: (pendingView ? 'oldest' : 'newest') as 'oldest' | 'newest',
      page: currentPage,
      size: PAGE_SIZE,
    }),
    [currentPage, endDate, pendingView, searchTerm, startDate, statusFilter],
  );
  const listQuery = useHedgeReviewsQuery(listParams);

  const updateParams = (updates: Record<string, string | number | null | undefined>) => {
    const next = new URLSearchParams(searchParams);
    Object.entries(updates).forEach(([key, value]) => {
      if (value === null || value === undefined || value === '' || (key === 'status' && value === PENDING)) {
        next.delete(key);
      } else {
        next.set(key, String(value));
      }
    });
    setSearchParams(next, { replace: true });
  };

  useEffect(() => {
    setSearchQuery(searchTerm);
  }, [searchTerm]);

  useEffect(() => {
    const query = searchQuery.trim();
    if (query === searchTerm) return;
    const timer = window.setTimeout(() => {
      updateParams({ q: query || null, page: 1 });
    }, SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [searchQuery, searchTerm]);

  const openDetail = (id: string | null) => {
    setSelectedId(id);
    updateParams({ id });
  };

  const rows = listQuery.data?.items ?? [];
  const totalCount = listQuery.data?.total ?? rows.length;
  const pageSize = listQuery.data?.size ?? PAGE_SIZE;
  const totalPages = Math.max(1, listQuery.data?.pages ?? Math.ceil(totalCount / pageSize));
  const safeCurrentPage = Math.min(Math.max(1, listQuery.data?.page ?? currentPage), totalPages);
  const paginationRange = getPaginationRange({
    totalItems: totalCount,
    currentPage: safeCurrentPage,
    pageSize,
    currentPageItemCount: rows.length,
  });
  const counts = listQuery.data?.counts;
  const countText = (value: number | undefined) =>
    value !== undefined ? value.toLocaleString() : listQuery.isError ? '—' : '...';

  const cards: { key: string; label: string; accent: string; value: number | undefined; sub?: string }[] = [
    { key: 'OPEN', label: '검토 대기', accent: '#D97706', value: counts?.OPEN },
    { key: 'INFO_REQUESTED', label: '소명 요청 (회원 답변 대기)', accent: '#2563EB', value: counts?.INFO_REQUESTED },
    { key: 'CLEARED', label: '혐의 없음', accent: '#16A34A', value: counts?.CLEARED },
    { key: 'CONFIRMED', label: '위반 확정', accent: '#DC2626', value: counts?.CONFIRMED },
    {
      key: OVERDUE,
      label: '처리 기한 초과 (3영업일)',
      accent: (listQuery.data?.overdue ?? 0) > 0 ? '#DC2626' : '#6B7280',
      value: listQuery.data?.overdue,
      sub: '기한이 지나도 자동 처리는 없습니다',
    },
  ];

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: '100vh' }}>
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: t.text, margin: 0, marginBottom: 8 }}>양방향 거래 검토</h1>
        <p style={{ fontSize: 13, color: t.textSec, margin: 0, lineHeight: 1.6 }}>
          대회 종료 판정에서 다른 챌린지 계좌와 반대 방향 짝 거래(같은 심볼·진입 5초 이내·같은 수량)가 나온 합격 예정
          계좌입니다. 합격이 보류되어 있으며, 근거를 확인한 뒤 사유를 적어 혐의 없음(합격 반영) 또는 위반 확정(탈락)으로
          처리하세요.
        </p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, minmax(0, 1fr))', gap: 16, marginBottom: 24 }}>
        {cards.map((card) => (
          <StatCard
            key={card.key}
            label={card.label}
            accent={card.accent}
            value={countText(card.value)}
            sub={card.sub}
            active={statusFilter === card.key}
            onClick={() => updateParams({ status: card.key, page: 1 })}
            t={t}
          />
        ))}
      </div>

      <TableFilterBar
        background={t.surface}
        borderColor={t.border}
        containerStyle={{ display: 'block', padding: '16px 20px', marginBottom: 20 }}
      >
        <div style={{ fontSize: 11, fontWeight: 600, color: t.textSec, marginBottom: 12 }}>검색 조건</div>
        <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
          <SearchField
            value={searchQuery}
            onChange={setSearchQuery}
            placeholder="회원 이메일 / MT4 계좌 / 대회"
            minWidth={300}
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
          <SelectFilter
            value={statusFilter}
            onChange={(value) => updateParams({ status: value, page: 1 })}
            width={190}
            height={36}
            fontSize={13}
            paddingLeft={12}
            background={t.surface2}
            borderColor={t.border}
            textColor={t.text}
            iconColor={t.text}
            options={STATUS_FILTER}
          />
          <DateRangeFilter
            startValue={startDate}
            onStartChange={(value) => updateParams({ date_from: value, page: 1 })}
            endValue={endDate}
            onEndChange={(value) => updateParams({ date_to: value, page: 1 })}
            startMax={endDate || undefined}
            endMin={startDate || undefined}
            height={36}
            fontSize={13}
            background={t.surface2}
            borderColor={t.border}
            textColor={t.text}
          />
          <span style={{ fontSize: 12, color: t.textHint }}>
            기간 = 보류(검토 생성)일 · {pendingView ? '오래된 건부터' : '최신순'}
          </span>
        </div>
      </TableFilterBar>

      <DataTable
        columns={[
          { key: 'status', label: '상태', width: '9%' },
          { key: 'created', label: '보류 시각', width: '11%' },
          { key: 'deadline', label: '처리 기한', width: '11%' },
          { key: 'challenge', label: '대회', width: '11%' },
          { key: 'account', label: 'MT4 계좌', width: '11%' },
          { key: 'user', label: '회원', width: '15%' },
          { key: 'pairs', label: '짝 거래', width: '6%' },
          { key: 'counter', label: '상대 계좌', width: '7%' },
          { key: 'evidence', label: '연관 근거', width: '9%' },
          { key: 'decided', label: '처리자', width: '10%' },
        ]}
        rows={rows}
        isLoading={listQuery.isLoading}
        rowKey={(row) => row.id}
        onRowClick={(row) => openDetail(row.id)}
        rowStyle={(_, i, isHovered) => ({
          height: 56,
          background: isHovered ? t.surface2 : 'transparent',
          borderBottom: i < rows.length - 1 ? `1px solid ${t.border}` : 'none',
          cursor: 'pointer',
          transition: 'background 0.2s',
        })}
        shellStyle={{
          background: t.surface,
          border: `1px solid ${t.border}`,
          borderRadius: 12,
          overflow: 'hidden',
          marginBottom: 20,
        }}
        tableStyle={{ width: '100%', borderCollapse: 'collapse', tableLayout: 'fixed' }}
        headerRowStyle={{ background: t.surface2, borderBottom: `1px solid ${t.border}` }}
        headerCellStyle={{
          padding: '12px 14px',
          textAlign: 'left',
          fontSize: 11,
          fontWeight: 600,
          color: t.textSec,
          whiteSpace: 'nowrap',
        }}
        emptyState={
          <div style={{ padding: 24, textAlign: 'center', color: t.textHint, fontSize: 12 }}>
            {listQuery.isLoading
              ? '검토 목록을 불러오는 중입니다.'
              : listQuery.isError
                ? '검토 목록을 불러오지 못했습니다.'
                : statusFilter === PENDING
                  ? '처리할 검토 건이 없습니다.'
                  : '조회 결과가 없습니다.'}
          </div>
        }
        footer={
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
              currentPage: safeCurrentPage,
              totalPages,
              onPageChange: (page) => updateParams({ page }),
            })}
          />
        }
        rowRenderer={(row: HedgeReview) => (
          <>
            <td style={{ padding: '14px' }}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4, alignItems: 'flex-start' }}>
                <Pill badge={statusBadge(row.status)} />
                {row.mode === 'SHADOW' && <span style={{ fontSize: 10, color: t.textHint }}>기록만 (이미 합격)</span>}
              </div>
            </td>
            <td style={{ padding: '14px', fontSize: 12, color: t.textSec, fontFamily: mono }}>
              {dateOrDash(row.created_at)}
            </td>
            <td style={{ padding: '14px', fontSize: 12, fontFamily: mono }}>
              {row.status === 'OPEN' || row.status === 'INFO_REQUESTED' ? (
                <span style={{ color: row.overdue ? '#DC2626' : t.textSec, fontWeight: row.overdue ? 600 : 400 }}>
                  {dateOrDash(row.deadline_at)}
                  {row.overdue && <div style={{ fontSize: 10, fontFamily: 'inherit' }}>기한 초과</div>}
                </span>
              ) : (
                <span style={{ color: t.textHint }}>—</span>
              )}
            </td>
            <td style={{ padding: '14px', fontSize: 12, color: t.textSec, fontFamily: mono, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {row.challenge_id ?? '—'}
            </td>
            <td style={{ padding: '14px' }}>
              <div style={{ fontSize: 13, color: t.text, fontFamily: mono }}>{row.mt4_login ?? '—'}</div>
              <div style={{ fontSize: 11, color: t.textHint, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {row.product_name ?? '—'}
              </div>
            </td>
            <td style={{ padding: '14px' }}>
              <div style={{ fontSize: 13, fontWeight: 500, color: t.text, marginBottom: 2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {row.user_name || row.user_email || '—'}
              </div>
              <div style={{ fontSize: 12, color: t.textHint, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {row.user_email}
              </div>
            </td>
            <td style={{ padding: '14px', fontSize: 13, fontWeight: 600, color: t.text, fontFamily: mono }}>
              {row.pairs_count}
            </td>
            <td style={{ padding: '14px', fontSize: 13, color: t.text, fontFamily: mono }}>{row.counterpart_accounts}</td>
            <td style={{ padding: '14px' }}>
              <EvidenceBadges sameUser={row.same_user} sameIp={row.same_ip} referral={row.referral} t={t} />
            </td>
            <td style={{ padding: '14px' }}>
              <div style={{ fontSize: 12, color: t.textSec, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {row.decided_by ?? '—'}
              </div>
              {row.decided_at && (
                <div style={{ fontSize: 11, color: t.textHint, fontFamily: mono }}>{dateOrDash(row.decided_at)}</div>
              )}
            </td>
          </>
        )}
      />

      {selectedId != null && (
        <HedgeReviewDetailModal
          reviewId={selectedId}
          onClose={() => openDetail(null)}
          onDone={setToast}
          dark={dark}
          t={t}
        />
      )}
      {toast && <Toast message={toast} dark={dark} onDone={() => setToast(null)} />}
    </div>
  );
}

function Pill({ badge, title }: { badge: BadgeStyle; title?: string }) {
  return (
    <span
      title={title}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        padding: '4px 10px',
        borderRadius: 9999,
        fontSize: 11,
        fontWeight: 600,
        background: badge.bg,
        color: badge.color,
        border: `1px solid ${badge.border}`,
        whiteSpace: 'nowrap',
      }}
    >
      {badge.label}
    </span>
  );
}

function EvidenceBadges({
  sameUser,
  sameIp,
  referral,
  t,
}: {
  sameUser: boolean;
  sameIp: boolean;
  referral: boolean;
  t: Tokens;
}) {
  const items = [
    sameUser && { label: '같은 회원', color: '#DC2626' },
    sameIp && { label: '같은 IP', color: '#D97706' },
    referral && { label: '추천 관계', color: '#7C6AF7' },
  ].filter(Boolean) as { label: string; color: string }[];
  if (items.length === 0) return <span style={{ fontSize: 11, color: t.textHint }}>없음</span>;
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
      {items.map((item) => (
        <span
          key={item.label}
          style={{
            fontSize: 10,
            fontWeight: 600,
            color: item.color,
            border: `1px solid ${item.color}40`,
            background: `${item.color}14`,
            borderRadius: 6,
            padding: '2px 6px',
            whiteSpace: 'nowrap',
          }}
        >
          {item.label}
        </span>
      ))}
    </div>
  );
}

function StatCard({
  label,
  value,
  accent,
  sub,
  active,
  onClick,
  t,
}: {
  label: string;
  value: string;
  accent: string;
  sub?: string;
  active: boolean;
  onClick: () => void;
  t: Tokens;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      style={{
        textAlign: 'left',
        padding: '16px 20px',
        background: t.surface,
        borderRadius: 12,
        border: `1px solid ${active ? accent : t.border}`,
        borderLeft: `4px solid ${accent}`,
        cursor: 'pointer',
        fontFamily: 'inherit',
      }}
    >
      <div style={{ fontSize: 11, color: t.textSec, marginBottom: 6 }}>{label}</div>
      <div style={{ fontSize: 28, fontWeight: 600, color: accent }}>{value}</div>
      {sub && <div style={{ fontSize: 11, color: t.textHint, marginTop: 4 }}>{sub}</div>}
    </button>
  );
}

// ── 상세 ──────────────────────────────────────────────────

type ActionSpec = {
  action: HedgeReviewAction;
  label: string;
  title: string;
  color: string;
  field: string;
  description: (d: HedgeReviewDetail) => string;
  required: boolean;
};

const ACTIONS: Record<HedgeReviewAction, ActionSpec> = {
  clear: {
    action: 'clear',
    label: '혐의 없음',
    title: '혐의 없음으로 처리',
    color: '#16A34A',
    field: '판단 사유 (필수)',
    required: true,
    description: (d) =>
      d.account_status === 'CLOSED'
        ? '보류 중인 계좌가 합격(PASSED)으로 바뀌고 합격 결과 메일이 나갑니다. 펀디드 계좌는 상품 설정(자동/수동)대로 발급됩니다.'
        : '이 계좌는 이미 합격 처리된 상태라 계좌 상태는 바뀌지 않고 검토 결과만 기록됩니다.',
  },
  confirm: {
    action: 'confirm',
    label: '위반 확정',
    title: '위반 확정 (탈락 처리)',
    color: '#DC2626',
    field: '위반 판단 사유 (필수)',
    required: true,
    description: () =>
      '챌린지 계좌가 탈락(FAILED)으로 바뀌고 회원에게 불합격 메일(규정 위반·환불 없음·이의는 1:1 문의)이 발송됩니다. 아래 사유는 내부 기록용이며 메일에 들어가지 않습니다. 상대 계좌 회원은 자동으로 조치되지 않으니 필요하면 회원 관리에서 직접 처리하고 회원 메모에 남겨 주세요.',
  },
  'request-info': {
    action: 'request-info',
    label: '소명 요청',
    title: '회원에게 소명 요청',
    color: '#2563EB',
    field: '회원에게 요청할 내용 (필수)',
    required: true,
    description: () =>
      '상태가 소명 요청으로 바뀌고, 아래 요청 내용이 회원에게 메일로 그대로 발송됩니다. 회원 답변은 1:1 문의로 받습니다.',
  },
  reopen: {
    action: 'reopen',
    label: '결정 되돌리기',
    title: '결정 되돌리기',
    color: '#6B7280',
    field: '되돌리는 사유 (필수)',
    required: true,
    description: (d) =>
      `검토 대기로 돌아가고${d.mode === 'HOLD' ? ' 계좌는 결과 확인 중(합격 보류) 상태로 돌아갑니다' : ' 위반 확정이었다면 계좌는 원래 합격 상태로 돌아갑니다'}. 이미 보낸 메일은 취소되지 않으며, 이 계좌로 펀디드 계좌가 발급(또는 발급 대기)됐다면 되돌릴 수 없습니다.`,
  },
  note: {
    action: 'note',
    label: '회원 메모',
    title: '회원 메모',
    color: '#7C6AF7',
    field: '메모 (비우면 지웁니다)',
    required: false,
    description: () => '상대 계좌 회원 조치 내용 등 내부 메모입니다. 회원에게는 보이지 않으며, 수정 기록이 이력에 남습니다.',
  },
};

function HedgeReviewDetailModal({
  reviewId,
  onClose,
  onDone,
  dark,
  t,
}: {
  reviewId: string;
  onClose: () => void;
  onDone: (message: string) => void;
  dark: boolean;
  t: Tokens;
}) {
  const navigate = useNavigate();
  const { data, isLoading, isError } = useHedgeReviewQuery(reviewId);
  const [action, setAction] = useState<HedgeReviewAction | null>(null);

  const field = (label: string, value: ReactNode, color?: string) => (
    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, padding: '7px 0', borderBottom: `1px solid ${t.border}` }}>
      <span style={{ fontSize: 12, color: t.textSec, whiteSpace: 'nowrap' }}>{label}</span>
      <span style={{ fontSize: 13, color: color ?? t.text, fontVariantNumeric: 'tabular-nums', textAlign: 'right' }}>{value}</span>
    </div>
  );
  const section = (title: string, children: ReactNode, right?: ReactNode) => (
    <div style={{ background: t.surface2, borderRadius: 10, padding: '12px 16px', marginBottom: 14 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
        <div style={{ fontSize: 11, fontWeight: 600, color: t.textSec }}>{title}</div>
        {right}
      </div>
      {children}
    </div>
  );
  const th: React.CSSProperties = {
    padding: '8px 10px',
    textAlign: 'left',
    fontSize: 11,
    fontWeight: 600,
    color: t.textSec,
    whiteSpace: 'nowrap',
    borderBottom: `1px solid ${t.border}`,
  };
  const td: React.CSSProperties = {
    padding: '8px 10px',
    fontSize: 12,
    color: t.text,
    fontFamily: mono,
    borderBottom: `1px solid ${t.border}`,
    whiteSpace: 'nowrap',
  };

  const isOpen = data?.status === 'OPEN' || data?.status === 'INFO_REQUESTED';
  // 한 주문이 여러 짝에 잡힐 수 있으니 주문별로 한 번만 더한다
  const heldPairProfit = Array.from(
    new Map((data?.pairs ?? []).map((p) => [p.mt4_order, num(p.profit) ?? 0])).values(),
  ).reduce((acc, v) => acc + v, 0);
  const buttons: HedgeReviewAction[] = data
    ? isOpen
      ? ['clear', 'confirm', 'request-info', 'note']
      : ['reopen', 'note']
    : [];

  return (
    <div
      onClick={onClose}
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0,0,0,0.5)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 1000,
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          width: 'min(1080px, calc(100vw - 48px))',
          maxHeight: '92vh',
          display: 'flex',
          flexDirection: 'column',
          background: t.surface,
          borderRadius: 14,
          border: `1px solid ${t.border}`,
          boxShadow: '0 20px 50px rgba(0,0,0,0.25)',
        }}
      >
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            padding: '16px 22px',
            borderBottom: `1px solid ${t.border}`,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
            <div style={{ fontSize: 16, fontWeight: 600, color: t.text, whiteSpace: 'nowrap' }}>
              양방향 거래 검토 · MT4 {data?.mt4_login ?? ''}
            </div>
            {data && <Pill badge={statusBadge(data.status)} />}
            {data?.overdue && <Pill badge={{ label: '처리 기한 초과', bg: 'rgba(220,38,38,0.1)', color: '#DC2626', border: 'rgba(220,38,38,0.2)' }} />}
          </div>
          <button
            type="button"
            onClick={onClose}
            style={{ border: 'none', background: t.surface2, color: t.textSec, borderRadius: 8, width: 30, height: 30, cursor: 'pointer' }}
          >
            ✕
          </button>
        </div>

        <div style={{ padding: '18px 22px', overflowY: 'auto', flex: 1 }}>
          {isLoading && <div style={{ fontSize: 13, color: t.textHint }}>불러오는 중입니다.</div>}
          {isError && <div style={{ fontSize: 13, color: '#DC2626' }}>상세 정보를 불러오지 못했습니다.</div>}
          {data && (
            <>
              {data.mode === 'SHADOW' && (
                <Notice color="#6B7280">
                  보류 기능을 켜기 전에 이미 합격 처리된 계좌라 기록만 된 건입니다. 위반 확정 시 합격이 취소되어 탈락으로
                  바뀝니다 (펀디드 계좌가 이미 발급됐다면 그 계좌는 건드리지 않습니다).
                </Notice>
              )}
              {data.decision_reason && (
                <Notice color={statusBadge(data.status).color}>
                  {statusBadge(data.status).label} · {data.decided_by ?? '—'} · {dateOrDash(data.decided_at)}
                  <div style={{ marginTop: 4, color: t.text }}>사유: {data.decision_reason}</div>
                </Notice>
              )}

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
                {section(
                  '보류 계좌',
                  <>
                    {field(
                      '회원',
                      data.user_id ? (
                        <button
                          type="button"
                          onClick={() => navigate(getMemberDetailRoute(data.user_id as string))}
                          style={{ border: 'none', background: 'none', padding: 0, color: t.accent, cursor: 'pointer', fontSize: 13 }}
                        >
                          {data.user_name ? `${data.user_name} · ` : ''}
                          {data.user_email}
                        </button>
                      ) : (
                        '—'
                      ),
                    )}
                    {field('MT4 계좌', `${data.mt4_login ?? '—'}${data.product_name ? ` · ${data.product_name}` : ''}`)}
                    {field('대회', data.challenge_id ?? '—')}
                    {field('자본금', money(data.capital))}
                    {field('현재 계좌 상태', ACCOUNT_STATUS_LABEL[data.account_status] ?? data.account_status)}
                    {field('보류 시각', dateOrDash(data.created_at))}
                    {field(
                      '처리 기한 (3영업일)',
                      isOpen ? dateOrDash(data.deadline_at) : '—',
                      data.overdue ? '#DC2626' : undefined,
                    )}
                  </>,
                )}
                {section(
                  '기존 룰 최종 판정',
                  data.evaluation ? (
                    <>
                      {field(
                        '결과',
                        data.evaluation.result === 'PASSED' ? '합격 기준 충족 (PASSED)' : data.evaluation.result,
                        data.evaluation.result === 'PASSED' ? '#16A34A' : '#DC2626',
                      )}
                      {field('평가금액 (Equity)', money(data.evaluation.equity))}
                      {field(
                        '수익 / 수익률',
                        `${money(data.evaluation.profit)} · ${Number(data.evaluation.profit_rate).toFixed(2)}%`,
                        pnlColor(data.evaluation.profit),
                      )}
                      {field(
                        '평가 기간',
                        `${dateOrDash(data.evaluation.period_start)} ~ ${dateOrDash(data.evaluation.period_end)}`,
                      )}
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, paddingTop: 8 }}>
                        {data.evaluation.checks.map((c) => (
                          <span
                            key={c.key}
                            title={c.detail ?? undefined}
                            style={{
                              fontSize: 11,
                              padding: '3px 8px',
                              borderRadius: 6,
                              color: c.passed ? '#16A34A' : '#DC2626',
                              background: c.passed ? 'rgba(22,163,74,0.1)' : 'rgba(220,38,38,0.1)',
                            }}
                          >
                            {c.passed ? '✓' : '✕'} {c.label}
                          </span>
                        ))}
                      </div>
                    </>
                  ) : (
                    <div style={{ fontSize: 12, color: t.textHint, padding: '6px 0' }}>판정 기록이 없습니다.</div>
                  ),
                )}
              </div>

              {section(
                '보류 계좌',
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                    <thead>
                      <tr>
                        <th style={th}>MT4 계좌</th>
                        <th style={th}>회원</th>
                        <th style={th}>대회</th>
                        <th style={th}>계좌 상태</th>
                        <th style={th}>연관 근거</th>
                        <th style={th}>짝 거래</th>
                        <th style={{ ...th, textAlign: 'right' }}>짝 거래 손익 합계</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td style={td}>{data.mt4_login ?? '—'}</td>
                        <td style={{ ...td, fontFamily: 'inherit' }}>
                          {data.user_id ? (
                            <button
                              type="button"
                              onClick={() => navigate(getMemberDetailRoute(data.user_id as string))}
                              style={{ border: 'none', background: 'none', padding: 0, color: t.accent, cursor: 'pointer', fontSize: 12 }}
                            >
                              {data.user_email ?? '—'}
                            </button>
                          ) : (
                            '—'
                          )}
                        </td>
                        <td style={td}>{data.challenge_id ?? '—'}</td>
                        <td style={{ ...td, fontFamily: 'inherit' }}>{ACCOUNT_STATUS_LABEL[data.account_status] ?? data.account_status}</td>
                        <td style={{ ...td, fontFamily: 'inherit', whiteSpace: 'normal' }}>
                          <EvidenceBadges sameUser={data.same_user} sameIp={data.same_ip} referral={data.referral} t={t} />
                        </td>
                        <td style={td}>{data.pairs.length}</td>
                        <td style={{ ...td, textAlign: 'right', color: pnlColor(heldPairProfit) ?? t.text }}>{money(heldPairProfit)}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>,
              )}

              {section(
                `보류 계좌 거래 내역 (${data.trades.length}${data.trades.length >= data.trades_limit ? '+' : ''}) · 평가 기간 · 짝 거래는 노란색`,
                data.trades.length === 0 ? (
                  <div style={{ fontSize: 12, color: t.textHint, padding: '6px 0' }}>평가 기간 거래가 없습니다.</div>
                ) : (
                  <div style={{ overflowX: 'auto', maxHeight: 420, overflowY: 'auto' }}>
                    <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                      <thead style={{ position: 'sticky', top: 0, background: t.surface2 }}>
                        <tr>
                          <th style={th}>심볼 · 수량</th>
                          <th style={th}>이 계좌 주문</th>
                          <th style={th}>진입 / 청산 (KST)</th>
                          <th style={th}>진입가 / 청산가</th>
                          <th style={{ ...th, textAlign: 'right' }}>손익</th>
                          <th style={th}>짝 상대 계좌 · 주문</th>
                          <th style={th}>진입 차이</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.trades.map((x) => {
                          const paired = x.pairs.length > 0;
                          const rowBg = paired ? 'rgba(217,119,6,0.10)' : undefined;
                          return (
                            <tr key={x.mt4_order} style={{ background: rowBg }}>
                              <td style={td}>
                                {x.symbol ?? '—'} · {num(x.volume) ?? '—'}
                              </td>
                              <td style={td}>
                                <Side action={x.action} /> #{x.mt4_order}
                              </td>
                              <td style={td}>
                                {secondsTime(x.open_time)}
                                <div style={{ color: t.textHint }}>{x.is_open ? '미결 (보유 중)' : secondsTime(x.close_time)}</div>
                              </td>
                              <td style={td}>
                                {num(x.open_price) ?? '—'}
                                <div style={{ color: t.textHint }}>{num(x.close_price) ?? '—'}</div>
                              </td>
                              <td style={{ ...td, textAlign: 'right', color: pnlColor(x.profit) ?? t.text }}>{money(x.profit)}</td>
                              <td style={td}>
                                {paired
                                  ? x.pairs.map((p) => (
                                      <div key={`${p.mt4_login}-${p.mt4_order}`}>
                                        {p.mt4_login ?? '—'} · #{p.mt4_order}
                                      </div>
                                    ))
                                  : <span style={{ color: t.textHint }}>—</span>}
                              </td>
                              <td style={td}>
                                {paired
                                  ? x.pairs.map((p) => <div key={`${p.mt4_login}-${p.mt4_order}`}>{sec(p.open_diff_seconds)}</div>)
                                  : <span style={{ color: t.textHint }}>—</span>}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                ),
              )}

              {section(
                `상대 계좌 (${data.counterparts.length})`,
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                    <thead>
                      <tr>
                        <th style={th}>MT4 계좌</th>
                        <th style={th}>회원</th>
                        <th style={th}>대회</th>
                        <th style={th}>계좌 상태</th>
                        <th style={th}>연관 근거</th>
                        <th style={th}>짝 거래</th>
                        <th style={{ ...th, textAlign: 'right' }}>짝 거래 손익 합계</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.counterparts.map((c) => (
                        <tr key={c.account_id}>
                          <td style={td}>{c.mt4_login ?? '—'}</td>
                          <td style={{ ...td, fontFamily: 'inherit' }}>
                            {c.user_id ? (
                              <button
                                type="button"
                                onClick={() => navigate(getMemberDetailRoute(c.user_id as string))}
                                style={{ border: 'none', background: 'none', padding: 0, color: t.accent, cursor: 'pointer', fontSize: 12 }}
                              >
                                {c.user_email ?? '—'}
                              </button>
                            ) : (
                              '—'
                            )}
                          </td>
                          <td style={td}>{c.challenge_id ?? '—'}</td>
                          <td style={{ ...td, fontFamily: 'inherit' }}>{ACCOUNT_STATUS_LABEL[c.account_status] ?? c.account_status}</td>
                          <td style={{ ...td, fontFamily: 'inherit', whiteSpace: 'normal' }}>
                            <EvidenceBadges sameUser={c.same_user} sameIp={c.same_ips.length > 0} referral={!!c.referral} t={t} />
                            {(c.same_ips.length > 0 || c.referral) && (
                              <div style={{ fontSize: 10, color: t.textHint, marginTop: 3, fontFamily: mono }}>
                                {c.same_ips.join(', ')}
                                {c.same_ips.length > 0 && c.referral ? ' · ' : ''}
                                {c.referral ? REFERRAL_LABEL[c.referral] ?? c.referral : ''}
                              </div>
                            )}
                          </td>
                          <td style={td}>{c.pairs_count}</td>
                          <td style={{ ...td, textAlign: 'right', color: pnlColor(c.profit) ?? t.text }}>{money(c.profit)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>,
              )}

              {section(
                `짝 거래 (${data.pairs.length}) · 같은 심볼(접미사 무시)·반대 방향·진입 5초 이내·같은 수량`,
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                    <thead>
                      <tr>
                        <th style={th}>심볼 · 수량</th>
                        <th style={th}>이 계좌 주문</th>
                        <th style={th}>진입 / 청산 (KST)</th>
                        <th style={{ ...th, textAlign: 'right' }}>손익</th>
                        <th style={th}>상대 계좌 · 주문</th>
                        <th style={th}>진입 / 청산 (KST)</th>
                        <th style={{ ...th, textAlign: 'right' }}>손익</th>
                        <th style={th}>진입 차이</th>
                        <th style={th}>청산 차이</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.pairs.map((p) => (
                        <tr key={`${p.mt4_order}-${p.counter_mt4_order}`}>
                          <td style={td}>
                            {p.symbol ?? '—'} · {num(p.volume) ?? '—'}
                          </td>
                          <td style={td}>
                            <Side action={p.action} /> #{p.mt4_order}
                          </td>
                          <td style={td}>
                            {secondsTime(p.open_time)}
                            <div style={{ color: t.textHint }}>{secondsTime(p.close_time)}</div>
                          </td>
                          <td style={{ ...td, textAlign: 'right', color: pnlColor(p.profit) ?? t.text }}>{money(p.profit)}</td>
                          <td style={td}>
                            {p.counter_mt4_login ?? '—'}
                            <div>
                              <Side action={p.counter_action} /> #{p.counter_mt4_order}
                            </div>
                          </td>
                          <td style={td}>
                            {secondsTime(p.counter_open_time)}
                            <div style={{ color: t.textHint }}>{secondsTime(p.counter_close_time)}</div>
                          </td>
                          <td style={{ ...td, textAlign: 'right', color: pnlColor(p.counter_profit) ?? t.text }}>
                            {money(p.counter_profit)}
                          </td>
                          <td style={td}>{sec(p.open_diff_seconds)}</td>
                          <td style={td}>
                            {sec(p.close_diff_seconds)}
                            <div style={{ display: 'flex', gap: 4, marginTop: 2 }}>
                              {p.close_match && <Tag color="#D97706">청산 5초</Tag>}
                              {p.pnl_match && <Tag color="#DC2626">손익 비슷</Tag>}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>,
              )}

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
                {section(
                  '소명 요청',
                  data.info_requested_at ? (
                    <div style={{ fontSize: 12, color: t.text, lineHeight: 1.6, padding: '4px 0' }}>
                      <div style={{ color: t.textHint, fontFamily: mono, marginBottom: 4 }}>{dateOrDash(data.info_requested_at)}</div>
                      <div style={{ whiteSpace: 'pre-wrap' }}>{data.info_request_message}</div>
                      <div style={{ color: t.textHint, marginTop: 6 }}>회원 답변은 문의하기(1:1 문의)에서 확인하세요.</div>
                    </div>
                  ) : (
                    <div style={{ fontSize: 12, color: t.textHint, padding: '4px 0' }}>요청한 적 없음</div>
                  ),
                )}
                {section(
                  '회원 메모 (내부용)',
                  <div style={{ fontSize: 12, color: data.member_note ? t.text : t.textHint, whiteSpace: 'pre-wrap', padding: '4px 0', lineHeight: 1.6 }}>
                    {data.member_note ?? '메모 없음'}
                  </div>,
                )}
              </div>

              {section(
                '처리 이력',
                <div>
                  {data.history.map((h, i) => (
                    <div
                      key={`${h.created_at}-${i}`}
                      style={{
                        display: 'flex',
                        gap: 10,
                        padding: '8px 0',
                        borderBottom: i < data.history.length - 1 ? `1px solid ${t.border}` : 'none',
                      }}
                    >
                      <span style={{ fontSize: 12, color: t.textSec, fontFamily: mono, minWidth: 128 }}>{dateOrDash(h.created_at)}</span>
                      <span style={{ fontSize: 12, color: t.text, lineHeight: 1.5 }}>
                        <b>{HISTORY_LABEL[h.action] ?? h.action}</b>
                        {h.from_status && h.to_status && h.from_status !== h.to_status
                          ? ` · ${statusBadge(h.from_status).label} → ${statusBadge(h.to_status).label}`
                          : ''}
                        {` · ${h.admin_email ?? '시스템'}`}
                        {h.reason ? <span style={{ color: t.textSec }}> · {h.reason}</span> : null}
                      </span>
                    </div>
                  ))}
                </div>,
              )}
            </>
          )}
        </div>

        {data && (
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: 12,
              padding: '14px 22px',
              borderTop: `1px solid ${t.border}`,
            }}
          >
            <span style={{ fontSize: 12, color: t.textHint }}>
              {isOpen
                ? '모든 처리는 사유와 함께 이력에 남습니다. 시스템은 자동으로 결정하지 않습니다.'
                : '결정된 건입니다. 잘못 처리했다면 결정 되돌리기를 사용하세요 (펀디드 발급 전만 가능).'}
            </span>
            <div style={{ display: 'flex', gap: 8 }}>
              {buttons.map((key) => {
                const spec = ACTIONS[key];
                const primary = key === 'clear' || key === 'confirm';
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setAction(key)}
                    style={{
                      height: 36,
                      padding: '0 16px',
                      borderRadius: 8,
                      fontSize: 13,
                      fontWeight: 600,
                      cursor: 'pointer',
                      border: primary ? 'none' : `1px solid ${spec.color}55`,
                      background: primary ? spec.color : 'transparent',
                      color: primary ? '#fff' : spec.color,
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {spec.label}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {data && action && (
        <ActionDialog
          spec={ACTIONS[action]}
          detail={data}
          dark={dark}
          t={t}
          onClose={() => setAction(null)}
          onDone={(message) => {
            setAction(null);
            onDone(message);
          }}
        />
      )}
    </div>
  );
}

function ActionDialog({
  spec,
  detail,
  t,
  onClose,
  onDone,
}: {
  spec: ActionSpec;
  detail: HedgeReviewDetail;
  dark: boolean;
  t: Tokens;
  onClose: () => void;
  onDone: (message: string) => void;
}) {
  const mutation = useHedgeReviewActionMutation(detail.id);
  const [text, setText] = useState(spec.action === 'note' ? detail.member_note ?? '' : '');
  const [error, setError] = useState<string | null>(null);
  const blank = !text.trim();
  const disabled = mutation.isPending || (spec.required && blank);

  const submit = () => {
    if (disabled) return;
    setError(null);
    mutation.mutate(
      { action: spec.action, text: text.trim() },
      {
        onSuccess: () => onDone(`${spec.label} 처리되었습니다.`),
        onError: (e) => setError(getApiErrorMessage(e, '처리하지 못했습니다. 잠시 후 다시 시도해 주세요.')),
      },
    );
  };

  return (
    <div
      onClick={(e) => {
        e.stopPropagation();
        onClose();
      }}
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0,0,0,0.45)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 1100,
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          width: 480,
          background: t.surface,
          borderRadius: 14,
          border: `1px solid ${t.border}`,
          boxShadow: '0 20px 50px rgba(0,0,0,0.3)',
          padding: '20px 22px',
        }}
      >
        <div style={{ fontSize: 16, fontWeight: 600, color: spec.color, marginBottom: 6 }}>{spec.title}</div>
        <div style={{ fontSize: 12, color: t.textSec, marginBottom: 4 }}>
          MT4 {detail.mt4_login} · {detail.user_email}
        </div>
        <div
          style={{
            fontSize: 12,
            color: t.text,
            lineHeight: 1.6,
            background: t.surface2,
            borderRadius: 8,
            padding: '10px 12px',
            margin: '10px 0 14px',
          }}
        >
          {spec.description(detail)}
        </div>
        <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: t.textSec, marginBottom: 6 }}>{spec.field}</label>
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={5}
          maxLength={2000}
          autoFocus
          placeholder={
            spec.action === 'request-info'
              ? '예) 두 계좌에서 같은 시각에 반대 방향으로 진입한 경위를 1:1 문의로 알려 주세요.'
              : '판단 근거를 구체적으로 적어 주세요.'
          }
          style={{
            width: '100%',
            boxSizing: 'border-box',
            resize: 'vertical',
            borderRadius: 8,
            border: `1px solid ${t.border}`,
            background: t.surface2,
            color: t.text,
            fontSize: 13,
            padding: '10px 12px',
            fontFamily: 'inherit',
            lineHeight: 1.5,
          }}
        />
        {error && <div style={{ fontSize: 12, color: '#DC2626', marginTop: 8 }}>{error}</div>}
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 16 }}>
          <button
            type="button"
            onClick={onClose}
            style={{
              height: 36,
              padding: '0 16px',
              borderRadius: 8,
              border: `1px solid ${t.border}`,
              background: 'transparent',
              color: t.textSec,
              fontSize: 13,
              cursor: 'pointer',
            }}
          >
            취소
          </button>
          <button
            type="button"
            onClick={submit}
            disabled={disabled}
            style={{
              height: 36,
              padding: '0 18px',
              borderRadius: 8,
              border: 'none',
              background: spec.color,
              color: '#fff',
              fontSize: 13,
              fontWeight: 600,
              cursor: disabled ? 'not-allowed' : 'pointer',
              opacity: disabled ? 0.5 : 1,
            }}
          >
            {mutation.isPending ? '처리 중…' : `${spec.label} 확인`}
          </button>
        </div>
      </div>
    </div>
  );
}

function Notice({ color, children }: { color: string; children: ReactNode }) {
  return (
    <div
      style={{
        background: `${color}14`,
        border: `1px solid ${color}33`,
        color,
        borderRadius: 10,
        padding: '10px 14px',
        fontSize: 12,
        lineHeight: 1.6,
        marginBottom: 14,
      }}
    >
      {children}
    </div>
  );
}

function Side({ action }: { action: string }) {
  const buy = action.toUpperCase() === 'BUY';
  return <span style={{ fontWeight: 700, color: buy ? '#2563EB' : '#DC2626' }}>{buy ? 'BUY' : 'SELL'}</span>;
}

function Tag({ color, children }: { color: string; children: ReactNode }) {
  return (
    <span
      style={{
        fontSize: 10,
        fontWeight: 600,
        color,
        background: `${color}14`,
        borderRadius: 4,
        padding: '1px 5px',
        fontFamily: 'inherit',
      }}
    >
      {children}
    </span>
  );
}
