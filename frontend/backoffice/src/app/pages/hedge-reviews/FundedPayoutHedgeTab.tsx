// 대회 > 양방향 거래 검토 > '펀디드 출금' 탭 (2026-12-14 사용자 요청)
// 펀디드 출금 신청 때 양방(헤지) 점검에서 다른 펀디드 계좌와 짝 거래가 나온 출금 신청 목록.
// 상세(점검 결과·다시 점검·소명 요청)는 펀디드 출금이력 상세 창을 그대로 쓰고,
// 승인·거절·'걸린 거래 수익 빼고 지급'은 재무/정산 > 입출금 승인 관리에서 처리한다.
import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import type { AdminPayout, ListAdminPayoutsParams } from '../../../api/payout';
import {
  DataTable,
  TablePagination,
  buildPaginationItems,
  buildPaginationSummary,
  getPaginationRange,
} from '../../components/shared/DataTable';
import { DateRangeFilter, SEARCH_DEBOUNCE_MS, SearchField, TableFilterBar } from '../../components/shared/TableFilters';
import { newsCheckBadge } from '../../components/transactions/PayoutNewsCheckSection';
import { ROUTE_BY_PAGE_ID } from '../../config/navigation';
import { useAdminPayoutSummaryQuery, useAdminPayoutsQuery } from '../../queries/payout';
import { formatKstDateTime, formatUsdMoney } from '../../utils/utils';
import { PayoutDetailModal, statusBadge } from '../payouts/FundedPayoutHistoryPage';

const PAGE_SIZE = 20;
const MONO = "'DM Mono', monospace";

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

// 카드 = 상태 필터. PENDING = 처리 대기(승인 대기 + 지급 실패)
const FILTERS = ['PENDING', 'EXECUTED', 'REJECTED', 'All'] as const;
type Filter = (typeof FILTERS)[number];

const parsePageParam = (value: string | null) => {
  const page = Number(value ?? '1');
  return Number.isInteger(page) && page > 0 ? page : 1;
};

export function FundedPayoutHedgeTab({ t, dark }: { t: Tokens; dark: boolean }) {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const searchTerm = searchParams.get('q') ?? '';
  const statusParam = searchParams.get('status');
  const filter: Filter = (FILTERS as readonly string[]).includes(statusParam ?? '') ? (statusParam as Filter) : 'PENDING';
  const startDate = searchParams.get('date_from') ?? '';
  const endDate = searchParams.get('date_to') ?? '';
  const currentPage = parsePageParam(searchParams.get('page'));
  const [searchQuery, setSearchQuery] = useState(searchTerm);
  const idParam = Number(searchParams.get('id'));
  const [selectedId, setSelectedId] = useState<number | null>(Number.isInteger(idParam) && idParam > 0 ? idParam : null);

  const listParams = useMemo<ListAdminPayoutsParams>(
    () => ({
      hedge: 'HITS',
      status: filter === 'All' ? undefined : filter,
      keyword: searchTerm || undefined,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
      page: currentPage,
      size: PAGE_SIZE,
    }),
    [currentPage, endDate, filter, searchTerm, startDate],
  );
  const listQuery = useAdminPayoutsQuery(listParams);
  const summaryQuery = useAdminPayoutSummaryQuery({
    hedge: 'HITS',
    keyword: searchTerm || undefined,
    start_date: startDate || undefined,
    end_date: endDate || undefined,
  });

  const updateParams = (updates: Record<string, string | number | null | undefined>) => {
    const next = new URLSearchParams(searchParams);
    Object.entries(updates).forEach(([key, value]) => {
      if (value === null || value === undefined || value === '' || (key === 'status' && value === 'PENDING')) {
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
    const timer = window.setTimeout(() => updateParams({ q: query || null, page: 1 }), SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [searchQuery, searchTerm]);

  const openDetail = (id: number | null) => {
    setSelectedId(id);
    updateParams({ id });
  };

  const rows = listQuery.data?.items ?? [];
  const totalCount = listQuery.data?.total ?? rows.length;
  const pageSize = listQuery.data?.size ?? PAGE_SIZE;
  const totalPages = Math.max(1, listQuery.data?.pages ?? Math.ceil(totalCount / pageSize));
  const safeCurrentPage = Math.min(Math.max(1, listQuery.data?.page ?? currentPage), totalPages);
  const paginationRange = getPaginationRange({ totalItems: totalCount, currentPage: safeCurrentPage, pageSize, currentPageItemCount: rows.length });

  const summary = summaryQuery.data;
  const countText = (value: number | undefined) =>
    value !== undefined ? value.toLocaleString() : summaryQuery.isError ? '—' : '...';
  const cards: { key: Filter; label: string; accent: string; value: number | undefined; sub?: string }[] = [
    {
      key: 'PENDING',
      label: '처리 대기 (승인 대기·지급 실패)',
      accent: '#D97706',
      value: summary?.pending_count,
      sub: summary && (summary.info_requested_count ?? 0) > 0 ? `그중 소명 요청 보냄 ${summary.info_requested_count}건` : undefined,
    },
    { key: 'EXECUTED', label: '지급 완료', accent: '#16A34A', value: summary?.executed_count },
    { key: 'REJECTED', label: '거절 (계좌 정지)', accent: '#6B7280', value: summary?.rejected_count },
    { key: 'All', label: '전체', accent: '#7C6AF7', value: summary?.total_count },
  ];

  return (
    <>
      <p style={{ fontSize: 13, color: t.textSec, margin: '0 0 24px', lineHeight: 1.6 }}>
        펀디드 출금 신청 때 양방 거래 점검에서 다른 펀디드 계좌와 반대 방향 짝 거래(같은 심볼·진입 5초 이내·같은 수량)가 나온
        출금 신청입니다. 행을 누르면 점검 결과를 보고 다시 점검·소명 요청을 할 수 있습니다. 승인·거절·'걸린 거래 수익 빼고
        지급'은{' '}
        <button
          type="button"
          onClick={() => navigate(ROUTE_BY_PAGE_ID['transaction-approval'])}
          style={{ background: 'none', border: 'none', padding: 0, color: t.accent, fontSize: 13, fontWeight: 600, cursor: 'pointer' }}
        >
          재무/정산 &gt; 입출금 승인 관리
        </button>
        에서 처리합니다.
      </p>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 16, marginBottom: 24 }}>
        {cards.map((card) => {
          const active = filter === card.key;
          return (
            <button
              key={card.key}
              type="button"
              onClick={() => updateParams({ status: card.key, page: 1 })}
              style={{
                textAlign: 'left',
                padding: '16px 20px',
                background: active ? (dark ? 'rgba(124,106,247,0.12)' : 'rgba(124,106,247,0.06)') : t.surface,
                borderRadius: 12,
                border: `1px solid ${active ? t.accent : t.border}`,
                borderLeft: `4px solid ${card.accent}`,
                cursor: 'pointer',
              }}
            >
              <div style={{ fontSize: 11, color: t.textSec, marginBottom: 6 }}>{card.label}</div>
              <div style={{ fontSize: 28, fontWeight: 600, color: card.accent }}>{countText(card.value)}</div>
              {card.sub && <div style={{ fontSize: 11, color: t.textHint, marginTop: 4 }}>{card.sub}</div>}
            </button>
          );
        })}
      </div>

      <TableFilterBar background={t.surface} borderColor={t.border} containerStyle={{ display: 'block', padding: '16px 20px', marginBottom: 20 }}>
        <div style={{ fontSize: 11, fontWeight: 600, color: t.textSec, marginBottom: 12 }}>검색 조건 (신청일 기준)</div>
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
        </div>
      </TableFilterBar>

      <DataTable
        columns={[
          { key: 'id', label: '신청 번호', width: '8%' },
          { key: 'user', label: '유저', width: '18%' },
          { key: 'account', label: 'MT4 계좌', width: '12%' },
          { key: 'hedge', label: '양방 의심', width: '16%' },
          { key: 'gross', label: '수익 (분배 전)', width: '11%' },
          { key: 'trader', label: '지급액', width: '11%' },
          { key: 'created', label: '신청일시', width: '12%' },
          { key: 'status', label: '상태', width: '12%' },
        ]}
        rows={rows}
        isLoading={listQuery.isLoading}
        rowKey={(row) => String(row.id)}
        onRowClick={(row) => openDetail(row.id)}
        rowStyle={(_, i, isHovered) => ({
          height: 56,
          background: isHovered ? t.surface2 : 'transparent',
          borderBottom: i < rows.length - 1 ? `1px solid ${t.border}` : 'none',
          cursor: 'pointer',
          transition: 'background 0.2s',
        })}
        shellStyle={{ background: t.surface, border: `1px solid ${t.border}`, borderRadius: 12, overflow: 'hidden', marginBottom: 20 }}
        tableStyle={{ width: '100%', borderCollapse: 'collapse', tableLayout: 'fixed' }}
        headerRowStyle={{ background: t.surface2, borderBottom: `1px solid ${t.border}` }}
        headerCellStyle={{ padding: '12px 16px', textAlign: 'left', fontSize: 11, fontWeight: 600, color: t.textSec, whiteSpace: 'nowrap' }}
        emptyState={
          <div style={{ padding: 24, textAlign: 'center', color: t.textHint, fontSize: 12 }}>
            {listQuery.isLoading
              ? '목록을 불러오는 중입니다.'
              : listQuery.isError
                ? '목록을 불러오지 못했습니다.'
                : '양방 의심 거래가 나온 펀디드 출금 신청이 없습니다.'}
          </div>
        }
        footer={
          <TablePagination
            summary={buildPaginationSummary({ totalItems: totalCount, start: paginationRange.start, end: paginationRange.end })}
            containerStyle={{ padding: '12px 16px' }}
            borderColor={t.border}
            textColor={t.textHint}
            activeBackground={t.accent}
            inactiveBackground={t.surface2}
            inactiveBorderColor={t.border}
            items={buildPaginationItems({ currentPage: safeCurrentPage, totalPages, onPageChange: (page) => updateParams({ page }) })}
          />
        }
        rowRenderer={(row: AdminPayout) => {
          const badge = statusBadge(row.status);
          const hedge = row.hedge_check;
          const news = newsCheckBadge(row.news_check);
          return (
            <>
              <td style={{ padding: '16px', fontSize: 12, color: t.textSec, fontFamily: MONO }}>#{row.id}</td>
              <td style={{ padding: '16px' }}>
                <div style={{ fontSize: 13, fontWeight: 500, color: t.text, marginBottom: 2 }}>{row.user_nickname || row.user_email}</div>
                <div style={{ fontSize: 12, color: t.textHint, overflow: 'hidden', textOverflow: 'ellipsis' }}>{row.user_email}</div>
              </td>
              <td style={{ padding: '16px' }}>
                <div style={{ fontSize: 13, color: t.text, fontFamily: MONO }}>{row.mt4_login}</div>
                <div style={{ fontSize: 11, color: t.textHint }}>{row.product_name ?? '—'}</div>
              </td>
              <td style={{ padding: '16px' }}>
                <div style={{ fontSize: 13, fontWeight: 600, color: '#DC2626' }}>
                  {hedge ? `거래 ${hedge.paired_trades_count}건 · 상대 ${hedge.counter_accounts_count}계좌` : '—'}
                </div>
                {hedge && (
                  <div style={{ fontSize: 11, color: t.textHint }}>
                    순손익 {formatUsdMoney(hedge.paired_profit)}
                    {hedge.complete === false ? ' · 불완전' : ''}
                  </div>
                )}
                {news && <div style={{ fontSize: 11, fontWeight: 600, color: news.color }}>{news.label}</div>}
              </td>
              <td style={{ padding: '16px', fontSize: 13, color: t.text, fontFamily: MONO }}>{formatUsdMoney(row.gross_profit)}</td>
              <td style={{ padding: '16px' }}>
                <div style={{ fontSize: 13, fontWeight: 600, color: '#16A34A', fontFamily: MONO }}>{formatUsdMoney(row.amount)}</div>
                {row.payout_mode === 'EXCLUDE_NEWS' && <div style={{ fontSize: 11, color: t.textSec }}>걸린 거래 수익 뺌</div>}
              </td>
              <td style={{ padding: '16px', fontSize: 12, color: t.textSec, fontFamily: MONO }}>{formatKstDateTime(row.created_at)}</td>
              <td style={{ padding: '16px' }}>
                <span
                  title={row.last_error ?? row.rejected_reason ?? undefined}
                  style={{
                    display: 'inline-flex', alignItems: 'center', padding: '4px 10px', borderRadius: 9999, fontSize: 11, fontWeight: 600,
                    background: badge.bg, color: badge.color, border: `1px solid ${badge.border}`, whiteSpace: 'nowrap',
                  }}
                >
                  {badge.label}
                </span>
                {row.info_requested_at && (
                  <div style={{ marginTop: 4, fontSize: 11, fontWeight: 600, color: '#2563EB', whiteSpace: 'nowrap' }}>소명 요청 보냄</div>
                )}
              </td>
            </>
          );
        }}
      />

      {selectedId != null && <PayoutDetailModal payoutId={selectedId} onClose={() => openDetail(null)} t={t} dark={dark} />}
    </>
  );
}
