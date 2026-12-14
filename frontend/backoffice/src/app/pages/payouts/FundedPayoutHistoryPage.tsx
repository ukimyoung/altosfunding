import { useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { useSearchParams } from 'react-router';
import type { AdminPayout } from '../../../api/payout';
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
import { useAppShell } from '../../layouts/AppShell';
import { PayoutNewsCheckSection, newsCheckBadge } from '../../components/transactions/PayoutNewsCheckSection';
import { PayoutHedgeCheckSection, hedgeCheckBadge } from '../../components/transactions/PayoutHedgeCheckSection';
import { useCan } from '../../queries/permissions';
import {
  useAdminPayoutQuery,
  useAdminPayoutSummaryQuery,
  useAdminPayoutsQuery,
} from '../../queries/payout';
import { formatKstDateTime, formatUsdMoney } from '../../utils/utils';

// 재무/정산 > 펀디드 출금이력: 회원이 신청한 펀디드 수익 출금 전체 (승인·거절은 입출금 승인 관리에서)

const PAGE_SIZE = 20;

const STATUS_FILTER = [
  { value: 'All', label: '상태: All' },
  { value: 'REQUESTED', label: '승인 대기' },
  { value: 'APPROVED', label: '지급 중' },
  { value: 'EXECUTED', label: '지급 완료' },
  { value: 'FAILED', label: '지급 실패' },
  { value: 'REJECTED', label: '거절' },
] as const;

const STATUS_BADGE: Record<string, { label: string; bg: string; color: string; border: string }> = {
  REQUESTED: { label: '승인 대기', bg: 'rgba(217,119,6,0.1)', color: '#D97706', border: 'rgba(217,119,6,0.2)' },
  APPROVED: { label: '지급 중', bg: 'rgba(37,99,235,0.1)', color: '#2563EB', border: 'rgba(37,99,235,0.2)' },
  EXECUTED: { label: '지급 완료', bg: 'rgba(22,163,74,0.1)', color: '#16A34A', border: 'rgba(22,163,74,0.2)' },
  FAILED: { label: '지급 실패', bg: 'rgba(220,38,38,0.1)', color: '#DC2626', border: 'rgba(220,38,38,0.2)' },
  REJECTED: { label: '거절', bg: 'rgba(107,114,128,0.12)', color: '#6B7280', border: 'rgba(107,114,128,0.25)' },
};

export const statusBadge = (status: string) =>
  STATUS_BADGE[status] ?? { label: status, bg: 'rgba(107,114,128,0.12)', color: '#6B7280', border: 'rgba(107,114,128,0.25)' };

const parsePageParam = (value: string | null) => {
  const page = Number(value ?? '1');
  return Number.isInteger(page) && page > 0 ? page : 1;
};

const dateOrDash = (value: string | null | undefined) => (value ? formatKstDateTime(value) : '—');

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

export function FundedPayoutHistoryPage() {
  const { dark } = useAppShell();
  const [searchParams, setSearchParams] = useSearchParams();
  const searchTerm = searchParams.get('keyword') ?? '';
  const statusParam = searchParams.get('status');
  const statusFilter = STATUS_FILTER.some((o) => o.value === statusParam) ? (statusParam as string) : 'All';
  const startDate = searchParams.get('start_date') ?? '';
  const endDate = searchParams.get('end_date') ?? '';
  const currentPage = parsePageParam(searchParams.get('page'));
  const [searchQuery, setSearchQuery] = useState(searchTerm);
  const [selectedId, setSelectedId] = useState<number | null>(null);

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

  const listParams = useMemo(
    () => ({
      keyword: searchTerm || undefined,
      status: statusFilter === 'All' ? undefined : statusFilter,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
      page: currentPage,
      size: PAGE_SIZE,
    }),
    [currentPage, endDate, searchTerm, startDate, statusFilter],
  );
  const listQuery = useAdminPayoutsQuery(listParams);
  // 상단 카드: 목록과 같은 검색어·기간. 상태 필터는 적용하지 않는다.
  const summaryQuery = useAdminPayoutSummaryQuery({
    keyword: listParams.keyword,
    start_date: listParams.start_date,
    end_date: listParams.end_date,
  });

  const updateParams = (updates: Record<string, string | number | null | undefined>) => {
    const next = new URLSearchParams(searchParams);
    Object.entries(updates).forEach(([key, value]) => {
      if (value === null || value === undefined || value === '' || value === 'All') {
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
      updateParams({ keyword: query || null, page: 1 });
    }, SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [searchQuery, searchTerm]);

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
  const summary = summaryQuery.data;
  const countText = (value: number | undefined) =>
    value !== undefined ? value.toLocaleString() : summaryQuery.isError ? '—' : '...';
  const moneyText = (value: number | undefined) =>
    value !== undefined ? formatUsdMoney(value) : summaryQuery.isError ? '—' : '...';

  const mono = "'DM Mono', monospace";

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: '100vh' }}>
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: t.text, margin: 0, marginBottom: 8 }}>
          펀디드 출금이력
        </h1>
        <p style={{ fontSize: 13, color: t.textSec, margin: 0 }}>
          회원이 신청한 펀디드 계좌 수익 출금 전체 이력입니다. 승인/거절은 입출금 승인 관리 메뉴(유형: Payout)에서 처리하세요.
        </p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 16, marginBottom: 24 }}>
        <StatCard label="전체 신청" accent="#7C6AF7" value={countText(summary?.total_count)} t={t} />
        <StatCard
          label="처리 대기 (승인 대기·지급 실패)"
          accent="#D97706"
          value={countText(summary?.pending_count)}
          sub={summary && summary.processing_count > 0 ? `지급 중 ${summary.processing_count}건` : undefined}
          t={t}
        />
        <StatCard
          label="지급 완료 금액 (트레이더)"
          accent="#16A34A"
          value={moneyText(summary?.executed_amount)}
          sub={summary ? `${summary.executed_count.toLocaleString()}건 · 회사 몫 ${formatUsdMoney(summary.company_amount)}` : undefined}
          t={t}
        />
        <StatCard label="거절" accent="#6B7280" value={countText(summary?.rejected_count)} t={t} />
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
            placeholder="유저 이름 / UID / 이메일 / MT4 계좌 / 신청 번호"
            minWidth={340}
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
            width={150}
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
            onStartChange={(value) => updateParams({ start_date: value, page: 1 })}
            endValue={endDate}
            onEndChange={(value) => updateParams({ end_date: value, page: 1 })}
            startMax={endDate || undefined}
            endMin={startDate || undefined}
            height={36}
            fontSize={13}
            background={t.surface2}
            borderColor={t.border}
            textColor={t.text}
          />
        </div>
      </TableFilterBar>

      <DataTable
        columns={[
          { key: 'id', label: '신청 번호', width: '8%' },
          { key: 'user', label: '유저', width: '17%' },
          { key: 'account', label: 'MT4 계좌', width: '13%' },
          { key: 'gross', label: '수익 (분배 전)', width: '11%' },
          { key: 'trader', label: '지급액 (트레이더)', width: '12%' },
          { key: 'company', label: '회사 몫', width: '10%' },
          { key: 'created', label: '신청일시', width: '11%' },
          { key: 'processed', label: '처리일시', width: '11%' },
          { key: 'status', label: '상태', width: '9%' },
        ]}
        rows={rows}
        isLoading={listQuery.isLoading}
        rowKey={(row) => String(row.id)}
        onRowClick={(row) => setSelectedId(row.id)}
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
          padding: '12px 16px',
          textAlign: 'left',
          fontSize: 11,
          fontWeight: 600,
          color: t.textSec,
          whiteSpace: 'nowrap',
        }}
        emptyState={
          <div style={{ padding: 24, textAlign: 'center', color: t.textHint, fontSize: 12 }}>
            {listQuery.isLoading
              ? '펀디드 출금이력을 불러오는 중입니다.'
              : listQuery.isError
                ? '펀디드 출금이력을 불러오지 못했습니다.'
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
        rowRenderer={(row: AdminPayout) => {
          const badge = statusBadge(row.status);
          const processedAt = row.executed_at ?? row.rejected_at;
          return (
            <>
              <td style={{ padding: '16px', fontSize: 12, color: t.textSec, fontFamily: mono }}>#{row.id}</td>
              <td style={{ padding: '16px' }}>
                <div style={{ fontSize: 13, fontWeight: 500, color: t.text, marginBottom: 2 }}>
                  {row.user_nickname || row.user_email}
                </div>
                <div style={{ fontSize: 12, color: t.textHint, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                  {row.user_email}
                </div>
              </td>
              <td style={{ padding: '16px' }}>
                <div style={{ fontSize: 13, color: t.text, fontFamily: mono }}>{row.mt4_login}</div>
                <div style={{ fontSize: 11, color: t.textHint }}>{row.product_name ?? '—'}</div>
              </td>
              <td style={{ padding: '16px', fontSize: 13, color: t.text, fontFamily: mono }}>
                {formatUsdMoney(row.gross_profit)}
              </td>
              <td style={{ padding: '16px' }}>
                <div style={{ fontSize: 13, fontWeight: 600, color: '#16A34A', fontFamily: mono }}>
                  {formatUsdMoney(row.amount)}
                </div>
                <div style={{ fontSize: 11, color: t.textHint }}>{row.profit_split_pct}%</div>
              </td>
              <td style={{ padding: '16px', fontSize: 13, color: t.textSec, fontFamily: mono }}>
                {formatUsdMoney(row.company_share)}
              </td>
              <td style={{ padding: '16px', fontSize: 12, color: t.textSec, fontFamily: mono }}>
                {formatKstDateTime(row.created_at)}
              </td>
              <td style={{ padding: '16px', fontSize: 12, color: t.textSec, fontFamily: mono }}>
                {dateOrDash(processedAt)}
              </td>
              <td style={{ padding: '16px' }}>
                <span
                  title={row.last_error ?? row.rejected_reason ?? undefined}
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
                {[newsCheckBadge(row.news_check), hedgeCheckBadge(row.hedge_check)].map((b) =>
                  b ? (
                    <div key={b.label} style={{ marginTop: 4, fontSize: 11, fontWeight: 600, color: b.color, whiteSpace: 'nowrap' }}>{b.label}</div>
                  ) : null,
                )}
                {row.payout_mode === 'EXCLUDE_NEWS' && (
                  <div style={{ marginTop: 2, fontSize: 11, color: t.textSec, whiteSpace: 'nowrap' }}>걸린 거래 수익 뺌</div>
                )}
              </td>
            </>
          );
        }}
      />

      {selectedId != null && <PayoutDetailModal payoutId={selectedId} onClose={() => setSelectedId(null)} t={t} dark={dark} />}
    </div>
  );
}

function StatCard({
  label,
  value,
  accent,
  sub,
  t,
}: {
  label: string;
  value: string;
  accent: string;
  sub?: string;
  t: Tokens;
}) {
  return (
    <div
      style={{
        padding: '16px 20px',
        background: t.surface,
        borderRadius: 12,
        border: `1px solid ${t.border}`,
        borderLeft: `4px solid ${accent}`,
      }}
    >
      <div style={{ fontSize: 11, color: t.textSec, marginBottom: 6 }}>{label}</div>
      <div style={{ fontSize: 28, fontWeight: 600, color: accent }}>{value}</div>
      {sub && <div style={{ fontSize: 11, color: t.textHint, marginTop: 4 }}>{sub}</div>}
    </div>
  );
}

const ACCOUNT_STATUS_LABEL: Record<string, string> = {
  ACTIVE: '거래 중 (ACTIVE)',
  PENDING_PAYOUT: '출금 대기 · 거래 잠금 (PENDING_PAYOUT)',
  INACTIVE: '비활성 · 거래 잠금 (INACTIVE)',
  BANNED: '영구정지 (BANNED)',
};

export function PayoutDetailModal({ payoutId, onClose, t, dark }: { payoutId: number; onClose: () => void; t: Tokens; dark: boolean }) {
  const { data, isLoading, isError } = useAdminPayoutQuery(payoutId);
  const { can } = useCan();
  const mono = "'DM Mono', monospace";

  const field = (label: string, value: ReactNode, color?: string) => (
    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, padding: '8px 0', borderBottom: `1px solid ${t.border}` }}>
      <span style={{ fontSize: 12, color: t.textSec }}>{label}</span>
      <span style={{ fontSize: 13, color: color ?? t.text, fontFamily: mono, textAlign: 'right' }}>{value}</span>
    </div>
  );
  const section = (title: string, children: ReactNode) => (
    <div style={{ background: t.surface2, borderRadius: 10, padding: '12px 16px', marginBottom: 14 }}>
      <div style={{ fontSize: 11, fontWeight: 600, color: t.textSec, marginBottom: 4 }}>{title}</div>
      {children}
    </div>
  );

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
          width: 760,
          maxHeight: '88vh',
          overflowY: 'auto',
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
            padding: '18px 22px',
            borderBottom: `1px solid ${t.border}`,
          }}
        >
          <div style={{ fontSize: 16, fontWeight: 600, color: t.text }}>펀디드 출금 상세 #{payoutId}</div>
          <button
            type="button"
            onClick={onClose}
            style={{ border: 'none', background: t.surface2, color: t.textSec, borderRadius: 8, width: 30, height: 30, cursor: 'pointer' }}
          >
            ✕
          </button>
        </div>
        <div style={{ padding: '18px 22px' }}>
          {isLoading && <div style={{ fontSize: 13, color: t.textHint }}>불러오는 중입니다.</div>}
          {isError && <div style={{ fontSize: 13, color: '#DC2626' }}>상세 정보를 불러오지 못했습니다.</div>}
          {data && (
            <>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 14 }}>
                {(() => {
                  const badge = statusBadge(data.status);
                  return (
                    <span
                      style={{
                        padding: '4px 10px',
                        borderRadius: 9999,
                        fontSize: 11,
                        fontWeight: 600,
                        background: badge.bg,
                        color: badge.color,
                        border: `1px solid ${badge.border}`,
                      }}
                    >
                      {badge.label}
                    </span>
                  );
                })()}
                <span style={{ fontSize: 12, color: t.textSec }}>
                  {data.user_nickname || data.user_email} · {data.user_email} · UID {data.user_uid ?? '—'}
                </span>
              </div>

              {(data.last_error || data.rejected_reason) && (
                <div
                  style={{
                    background: 'rgba(220,38,38,0.08)',
                    border: '1px solid rgba(220,38,38,0.2)',
                    color: '#DC2626',
                    borderRadius: 10,
                    padding: '10px 14px',
                    fontSize: 12,
                    marginBottom: 14,
                  }}
                >
                  {data.status === 'REJECTED' ? `거절 사유: ${data.rejected_reason}` : `지급 오류: ${data.last_error}`}
                </div>
              )}

              {section(
                '금액',
                <>
                  {field('수익 (분배 전)', formatUsdMoney(data.gross_profit))}
                  {data.payout_mode === 'EXCLUDE_NEWS' &&
                    field('뺀 수익 (뉴스·양방 거래, 회수)', `−${formatUsdMoney(data.excluded_profit ?? 0)}`, '#DC2626')}
                  {field(
                    `트레이더 몫 (${data.payout_mode === 'EXCLUDE_NEWS' ? '뺀 뒤 수익 × ' : ''}${data.profit_split_pct}%)`,
                    formatUsdMoney(data.trader_share),
                  )}
                  {field('수수료', formatUsdMoney(data.fee))}
                  {field('지급액 (통합 지갑)', formatUsdMoney(data.amount), '#16A34A')}
                  {field('회사 몫', formatUsdMoney(data.company_share))}
                </>,
              )}

              <PayoutNewsCheckSection
                payoutId={payoutId}
                t={t}
                dark={dark}
                canRecheck={can('payout.approve') && ['REQUESTED', 'FAILED'].includes(data.status)}
              />
              <PayoutHedgeCheckSection
                payoutId={payoutId}
                t={t}
                dark={dark}
                canAct={can('payout.approve') && ['REQUESTED', 'FAILED'].includes(data.status)}
              />

              {section(
                '계좌',
                <>
                  {field('MT4 계좌', `${data.mt4_login}${data.product_name ? ` · ${data.product_name}` : ''}`)}
                  {field('현재 계좌 상태', ACCOUNT_STATUS_LABEL[data.account_status ?? ''] ?? data.account_status ?? '—')}
                  {field('자본금', formatUsdMoney(data.capital))}
                  {field('신청 때 MT4 잔고', formatUsdMoney(data.balance_at_request))}
                  {field('MT4 차감', data.mt4_deducted_at ? `${dateOrDash(data.mt4_deducted_at)}${data.mt4_ticket ? ` · #${data.mt4_ticket}` : ''}` : '—')}
                </>,
              )}

              {section(
                '처리',
                <>
                  {field('신청일시', dateOrDash(data.created_at))}
                  {field('승인', data.approved_at ? `${dateOrDash(data.approved_at)} · ${data.approved_by_email ?? '—'}` : '—')}
                  {field('지급 완료', dateOrDash(data.executed_at))}
                  {field('거절', data.rejected_at ? `${dateOrDash(data.rejected_at)} · ${data.rejected_by_email ?? '—'}` : '—')}
                </>,
              )}

              {section(
                '상태 이력',
                <div>
                  {data.history.map((h, i) => (
                    <div
                      key={`${h.created_at}-${i}`}
                      style={{ display: 'flex', gap: 10, padding: '8px 0', borderBottom: i < data.history.length - 1 ? `1px solid ${t.border}` : 'none' }}
                    >
                      <span style={{ fontSize: 12, color: t.textSec, fontFamily: mono, minWidth: 128 }}>
                        {dateOrDash(h.created_at)}
                      </span>
                      <span style={{ fontSize: 12, color: t.text }}>
                        {h.from_status ? `${statusBadge(h.from_status).label} → ` : ''}
                        <b>{statusBadge(h.to_status).label}</b>
                        {h.actor_email ? ` · ${h.actor_email}` : ''}
                        {h.note ? <span style={{ color: t.textSec }}> · {h.note}</span> : null}
                      </span>
                    </div>
                  ))}
                </div>,
              )}

              {data.status === 'REJECTED' && data.account_status === 'INACTIVE' && (
                <div style={{ fontSize: 12, color: t.textSec, lineHeight: 1.6 }}>
                  거절된 계좌는 거래가 잠긴 비활성 상태입니다. 다시 거래하게 하려면 트레이더 관리 &gt; 계좌 관리에서 이 계좌의
                  &apos;활성 복귀&apos;를 누르세요.
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
