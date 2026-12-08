import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router';
import { BellRing, RefreshCw } from 'lucide-react';
import type { WalletTransaction } from '../../../api/wallet';
import { TransactionDetailModal } from '../../components/transactions/TransactionDetailModal';
import { Toast } from '../../components/shared/Toast';
import { useAppShell } from '../../layouts/AppShell';
import {
  useApproveDepositRequestMutation,
  useApprovePayoutRequestMutation,
  useApproveWithdrawalRequestMutation,
  PENDING_WALLET_SUMMARY_PARAMS,
  useListPendingWalletRequestsQuery,
  useRejectDepositRequestMutation,
  useRejectPayoutRequestMutation,
  useRejectWithdrawalRequestMutation,
  useWalletRequestsSummaryQuery,
} from '../../queries/wallet';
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
import { formatKstDateTime, formatUsdMoney } from '../../utils/utils';
import {
  formatKrw,
  getWalletStatusBadge,
  getWalletTypeLabel,
  isKrw,
  isKrwDeposit,
  isKrwOverdue,
  isKrwWithdrawal,
} from '../../utils/walletDisplay';

const toDateParam = (value: string) => value || undefined;
const PAGE_SIZE = 20;
const TRANSACTION_APPROVAL_TYPE_FILTER = [
  { value: 'All', label: '유형: All' },
  { value: 'External Wallet', label: 'External Wallet' },
  { value: 'Payout', label: 'Payout' },
] as const;

const parsePageParam = (value: string | null) => {
  const page = Number(value ?? '1');

  return Number.isInteger(page) && page > 0 ? page : 1;
};

const getValidFilterValue = (
  value: string | null,
  options: readonly { value: string }[],
  fallback = 'All',
) => (value && options.some((option) => option.value === value) ? value : fallback);

const getPayoutId = (transfer: WalletTransaction, requestId: string | number) =>
  transfer.ref_id ?? requestId;

export function TransactionApprovalPage() {
  const { dark } = useAppShell();
  const [searchParams, setSearchParams] = useSearchParams();
  const typeParam = searchParams.get('display_tx_type');
  const searchTerm = searchParams.get('keyword') ?? '';
  const typeFilter = getValidFilterValue(typeParam, TRANSACTION_APPROVAL_TYPE_FILTER);
  const startDate = searchParams.get('start_date') ?? '';
  const endDate = searchParams.get('end_date') ?? '';
  const currentPage = parsePageParam(searchParams.get('page'));
  const [searchQuery, setSearchQuery] = useState(searchTerm);
  const [selectedTransfer, setSelectedTransfer] = useState<WalletTransaction | null>(null);
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'warning' } | null>(null);
  const requestParams = useMemo(
    () => ({
      keyword: searchTerm || undefined,
      display_tx_type:
        typeFilter === 'External Wallet' || typeFilter === 'Payout' ? typeFilter : undefined,
      start_date: toDateParam(startDate),
      end_date: toDateParam(endDate),
      page: currentPage,
      size: PAGE_SIZE,
    }),
    [currentPage, endDate, searchTerm, startDate, typeFilter],
  );
  const requestsQuery = useListPendingWalletRequestsQuery(requestParams);
  // 대기 건수는 앱 전체가 30초마다 확인한다(App.tsx). 이 화면은 같은 값을 받아 쓴다.
  const summaryQuery = useWalletRequestsSummaryQuery(PENDING_WALLET_SUMMARY_PARAMS);
  const summaryData = summaryQuery.data;
  const latestPendingAt = summaryData?.latest_pending_at ?? null;
  // 목록을 마지막으로 불러왔을 때 본 '가장 최근 대기 신청 시각'. 이보다 새 신청이 생기면 알림 띠를 띄운다.
  const [seenLatestAt, setSeenLatestAt] = useState<string | null | undefined>(undefined);
  const [refreshing, setRefreshing] = useState(false);
  useEffect(() => {
    if (seenLatestAt === undefined && summaryData) setSeenLatestAt(latestPendingAt);
  }, [latestPendingAt, seenLatestAt, summaryData]);
  const hasNewRequests =
    !!latestPendingAt &&
    seenLatestAt !== undefined &&
    (seenLatestAt === null || new Date(latestPendingAt).getTime() > new Date(seenLatestAt).getTime());
  // 필터·페이지·열린 상세 창은 그대로 두고 목록과 건수만 다시 받는다.
  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      const [, summary] = await Promise.all([requestsQuery.refetch(), summaryQuery.refetch()]);
      setSeenLatestAt(summary.data?.latest_pending_at ?? null);
    } finally {
      setRefreshing(false);
    }
  };
  const lastLoadedAt = requestsQuery.dataUpdatedAt
    ? new Date(requestsQuery.dataUpdatedAt).toLocaleTimeString('ko-KR', { hour12: false })
    : null;
  const approveDepositMutation = useApproveDepositRequestMutation();
  const rejectDepositMutation = useRejectDepositRequestMutation();
  const approveWithdrawalMutation = useApproveWithdrawalRequestMutation();
  const rejectWithdrawalMutation = useRejectWithdrawalRequestMutation();
  const approvePayoutMutation = useApprovePayoutRequestMutation();
  const rejectPayoutMutation = useRejectPayoutRequestMutation();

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

  const t = {
    surface: dark ? '#0F1829' : '#ffffff',
    surface2: dark ? '#1A2035' : '#F4F5F7',
    border: dark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.09)',
    text: dark ? '#E8EAF0' : '#1A1A1A',
    textSec: dark ? '#8B8FA8' : '#4A4A58',
    textHint: dark ? '#5A6080' : '#A0A0AA',
    pageBg: dark ? '#0A0F1E' : '#F4F5F7',
    accent: '#7C6AF7',
  };

  const pendingData = requestsQuery.data?.items ?? [];
  const totalPending = requestsQuery.data?.total ?? pendingData.length;
  const pendingSummaryCount = summaryData?.pending_count ?? 0;
  const depositPendingSummaryCount = summaryData?.deposit_pending_count ?? 0;
  const withdrawPendingSummaryCount = summaryData?.withdraw_pending_count ?? 0;

  const pageSize = requestsQuery.data?.size ?? PAGE_SIZE;
  const totalPages = Math.max(
    1,
    requestsQuery.data?.pages ?? Math.ceil(totalPending / pageSize),
  );
  const responsePage =
    !requestsQuery.isPlaceholderData && requestsQuery.data
      ? requestsQuery.data.page
      : currentPage;
  const safeCurrentPage = Math.min(Math.max(1, responsePage), totalPages);
  const paginatedData = pendingData;
  const paginationRange = getPaginationRange({
    totalItems: totalPending,
    currentPage: safeCurrentPage,
    pageSize,
    currentPageItemCount: paginatedData.length,
  });
  const paginationItems = buildPaginationItems({
    currentPage: safeCurrentPage,
    totalPages,
    onPageChange: (page) => updateParams({ page }),
  });

  useEffect(() => {
    if (requestsQuery.data && !requestsQuery.isPlaceholderData && currentPage !== safeCurrentPage) {
      updateParams({ page: safeCurrentPage });
    }
  }, [currentPage, requestsQuery.data, requestsQuery.isPlaceholderData, safeCurrentPage]);

  useEffect(() => {
    if (
      typeParam &&
      !TRANSACTION_APPROVAL_TYPE_FILTER.some((option) => option.value === typeParam)
    ) {
      updateParams({ display_tx_type: null });
    }
  }, [typeParam]);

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

  const handleTypeFilterChange = (value: string) => {
    updateParams({ display_tx_type: value, page: 1 });
  };

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: '100vh' }}>
      {/* Page Header */}
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: t.text, margin: 0, marginBottom: 8 }}>
          입출금 승인 관리
        </h1>
        <p style={{ fontSize: 13, color: t.textSec, margin: 0 }}>
          승인 대기 중인 입출금 요청을 검토하고 처리합니다.
        </p>
      </div>

      {/* Summary Cards */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(3, 1fr)',
          gap: 16,
          marginBottom: 24,
        }}
      >
        <div
          style={{
            padding: '16px 20px',
            background: t.surface,
            borderRadius: 12,
            border: `1px solid ${t.border}`,
            borderLeft: `4px solid #DC2626`,
          }}
        >
          <div style={{ fontSize: 11, color: t.textSec, marginBottom: 6 }}>전체 대기</div>
          <div style={{ fontSize: 28, fontWeight: 600, color: t.text }}>
            {pendingSummaryCount.toLocaleString()}
          </div>
        </div>

        <div
          style={{
            padding: '16px 20px',
            background: t.surface,
            borderRadius: 12,
            border: `1px solid ${t.border}`,
            borderLeft: `4px solid #16A34A`,
          }}
        >
          <div style={{ fontSize: 11, color: t.textSec, marginBottom: 6 }}>입금 건수</div>
          <div style={{ fontSize: 28, fontWeight: 600, color: '#16A34A' }}>
            {depositPendingSummaryCount.toLocaleString()}
          </div>
        </div>

        <div
          style={{
            padding: '16px 20px',
            background: t.surface,
            borderRadius: 12,
            border: `1px solid ${t.border}`,
            borderLeft: `4px solid #2563EB`,
          }}
        >
          <div style={{ fontSize: 11, color: t.textSec, marginBottom: 6 }}>출금 건수</div>
          <div style={{ fontSize: 28, fontWeight: 600, color: '#2563EB' }}>
            {withdrawPendingSummaryCount.toLocaleString()}
          </div>
        </div>
      </div>

      {hasNewRequests && (
        <div
          role="status"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            padding: '12px 16px',
            marginBottom: 16,
            borderRadius: 12,
            background: dark ? 'rgba(124,106,247,0.16)' : '#EFEBFF',
            border: `1px solid ${dark ? 'rgba(124,106,247,0.4)' : '#D6CCFF'}`,
            color: t.text,
            fontSize: 13,
          }}
        >
          <BellRing size={16} color={t.accent} />
          <span style={{ flex: 1 }}>
            새 입출금 요청이 들어왔습니다. (현재 대기 {pendingSummaryCount.toLocaleString()}건)
          </span>
          <button
            type="button"
            onClick={handleRefresh}
            disabled={refreshing}
            style={{
              height: 30,
              padding: '0 14px',
              borderRadius: 8,
              border: 'none',
              background: t.accent,
              color: '#fff',
              fontSize: 12,
              fontWeight: 600,
              cursor: refreshing ? 'default' : 'pointer',
            }}
          >
            지금 새로고침
          </button>
        </div>
      )}

      {/* Filter Bar */}
      <TableFilterBar
        background={t.surface}
        borderColor={t.border}
        containerStyle={{ padding: '16px 20px', marginBottom: 20 }}
        actions={
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            {lastLoadedAt && (
              <span style={{ fontSize: 12, color: t.textHint }}>마지막 갱신 {lastLoadedAt}</span>
            )}
            <button
              type="button"
              onClick={handleRefresh}
              disabled={refreshing}
              title="목록 새로고침 (필터·페이지 유지)"
              style={{
                height: 36,
                display: 'flex',
                alignItems: 'center',
                gap: 6,
                padding: '0 14px',
                borderRadius: 8,
                border: `1px solid ${t.border}`,
                background: t.surface2,
                color: t.text,
                fontSize: 13,
                cursor: refreshing ? 'default' : 'pointer',
              }}
            >
              <RefreshCw size={15} className={refreshing ? 'animate-spin' : undefined} />
              새로고침
            </button>
          </div>
        }
      >
        <SearchField
          value={searchQuery}
          onChange={setSearchQuery}
          placeholder="유저명 / UID / 이메일 / TXID 검색"
          minWidth={280}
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
          value={typeFilter}
          onChange={handleTypeFilterChange}
          width={180}
          height={36}
          fontSize={13}
          paddingLeft={12}
          background={t.surface2}
          borderColor={t.border}
          textColor={t.text}
          iconColor={t.text}
          options={TRANSACTION_APPROVAL_TYPE_FILTER}
        />

        <DateRangeFilter
          startValue={startDate}
          onStartChange={(value) => {
            updateParams({ start_date: value, page: 1 });
          }}
          endValue={endDate}
          onEndChange={(value) => {
            updateParams({ end_date: value, page: 1 });
          }}
          startMax={endDate || undefined}
          endMin={startDate || undefined}
          height={36}
          fontSize={13}
          background={t.surface2}
          borderColor={t.border}
          textColor={t.text}
        />
      </TableFilterBar>

      <DataTable
        columns={[
          { key: 'user', label: '유저' },
          { key: 'type', label: '유형' },
          { key: 'deposit', label: '입금' },
          {
            key: 'withdraw',
            label: (
              <>
                <div>출금</div>
                <div style={{ marginTop: 2, fontSize: 10, fontWeight: 400, color: t.textHint }}>
                  (수수료 / 실수령)
                </div>
              </>
            ),
          },
          { key: 'sourceAccount', label: '출처 계좌' },
          { key: 'timestamp', label: '신청일시' },
          { key: 'status', label: '상태' },
        ]}
        rows={paginatedData}
        isLoading={requestsQuery.isLoading}
        rowKey={(transfer) => `${transfer.source}-${transfer.id}`}
        onRowClick={(transfer) => setSelectedTransfer(transfer)}
        rowStyle={(_, __, isHovered) => ({
          borderBottom: `1px solid ${t.border}`,
          cursor: 'pointer',
          background: isHovered ? t.surface2 : 'transparent',
        })}
        shellStyle={{
          background: t.surface,
          borderRadius: 12,
          border: `1px solid ${t.border}`,
          overflow: 'hidden',
          marginBottom: 20,
        }}
        tableStyle={{ width: '100%', borderCollapse: 'collapse' }}
        headerRowStyle={{ background: t.surface2, borderBottom: `1px solid ${t.border}` }}
        headerCellStyle={{
          padding: '12px 16px',
          textAlign: 'left',
          fontSize: 11,
          fontWeight: 600,
          color: t.textSec,
          whiteSpace: 'nowrap',
        }}
        footer={
          <TablePagination
            summary={buildPaginationSummary({
              totalItems: totalPending,
              start: paginationRange.start,
              end: paginationRange.end,
            })}
            containerStyle={{ padding: '12px 16px' }}
            borderColor={t.border}
            textColor={t.textHint}
            activeBackground={t.accent}
            inactiveBackground={t.surface2}
            inactiveBorderColor={t.border}
            items={paginationItems}
          />
        }
        rowRenderer={(transfer: WalletTransaction) => {
              const statusLabel = transfer.display_status ?? transfer.status;
              const statusConfig = getWalletStatusBadge(statusLabel);

              return (
                <>
                  <td style={{ padding: '16px' }}>
                    <div style={{ fontSize: 13, fontWeight: 500, color: t.text, marginBottom: 2 }}>
                      {transfer.user_nickname}
                    </div>
                    <div style={{ fontSize: 12, color: t.textHint }}>{transfer.user_email}</div>
                  </td>
                  <td style={{ padding: '16px' }}>
                    <span style={{ fontSize: 13, color: isKrw(transfer) ? '#2563EB' : t.textSec }}>
                      {getWalletTypeLabel(transfer)}
                    </span>
                    {isKrwDeposit(transfer) && (
                      <div style={{ marginTop: 2, fontSize: 11, color: t.textHint }}>
                        송금인 {transfer.sender_name || '—'}
                      </div>
                    )}
                    {isKrwWithdrawal(transfer) && (
                      <div style={{ marginTop: 2, fontSize: 11, color: t.textHint }}>
                        예금주 {transfer.account_holder || '—'}
                        {transfer.krw_withdrawal?.holder_matches === false && (
                          <span style={{ marginLeft: 6, color: '#DC2626', fontWeight: 600 }}>이름 다름</span>
                        )}
                      </div>
                    )}
                  </td>
                  <td style={{ padding: '16px' }}>
                    <span
                      style={{
                        fontSize: 13,
                        fontWeight: 600,
                        color: transfer.direction === 'IN' ? '#16A34A' : t.textHint,
                        fontFamily: "'DM Mono', monospace",
                      }}
                    >
                      {transfer.direction === 'IN' ? formatUsdMoney(transfer.amount) : '—'}
                    </span>
                    {isKrwDeposit(transfer) && (
                      <div
                        style={{ marginTop: 3, fontSize: 11, color: t.textHint, fontFamily: "'DM Mono', monospace" }}
                      >
                        {formatKrw(transfer.krw_amount)}
                      </div>
                    )}
                  </td>
                  <td style={{ padding: '16px' }}>
                    {transfer.direction === 'OUT' ? (() => {
                      const showExternalWalletBreakdown =
                        transfer.display_tx_type === 'External Wallet';
                      const withdrawalAmount = Math.abs(transfer.amount);

                      if (isKrwWithdrawal(transfer)) {
                        return (
                          <div style={{ fontFamily: "'DM Mono', monospace" }}>
                            <div style={{ fontSize: 13, fontWeight: 600, color: '#DC2626' }}>
                              -{formatUsdMoney(withdrawalAmount)}
                            </div>
                            <div style={{ marginTop: 3, fontSize: 11, fontWeight: 600, color: '#2563EB' }}>
                              송금 {formatKrw(transfer.krw_amount)}
                            </div>
                          </div>
                        );
                      }

                      if (!showExternalWalletBreakdown) {
                        return (
                          <span
                            style={{
                              fontSize: 13,
                              fontWeight: 600,
                              color: '#DC2626',
                              fontFamily: "'DM Mono', monospace",
                            }}
                          >
                            -{formatUsdMoney(withdrawalAmount)}
                          </span>
                        );
                      }

                      const fee = Math.abs(transfer.fee);
                      const netAmount = withdrawalAmount - fee;

                      return (
                        <div style={{ fontFamily: "'DM Mono', monospace" }}>
                          <div style={{ fontSize: 13, fontWeight: 600, color: '#DC2626' }}>
                            -{formatUsdMoney(withdrawalAmount)}
                          </div>
                          <div style={{ marginTop: 3, fontSize: 10, whiteSpace: 'nowrap' }}>
                            <span style={{ color: '#DC2626' }}>-{formatUsdMoney(fee)}</span>
                            <span style={{ color: t.textHint }}> / </span>
                            <span style={{ fontWeight: 600, color: t.textSec }}>
                              {formatUsdMoney(netAmount)}
                            </span>
                          </div>
                        </div>
                      );
                    })() : (
                      <span
                        style={{
                          fontSize: 13,
                          fontWeight: 600,
                          color: t.textHint,
                          fontFamily: "'DM Mono', monospace",
                        }}
                      >
                        —
                      </span>
                    )}
                  </td>
                  <td style={{ padding: '16px' }}>
                    <span style={{ fontSize: 12, color: t.textSec }}>
                      {transfer.source_account || '—'}
                    </span>
                  </td>
                  <td style={{ padding: '16px' }}>
                    <div
                      style={{ fontSize: 12, color: t.textSec, fontFamily: "'DM Mono', monospace" }}
                    >
                      {formatKstDateTime(transfer.created_at)}
                    </div>
                  </td>
                  <td style={{ padding: '16px' }}>
                    <span
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        padding: '4px 10px',
                        borderRadius: 9999,
                        fontSize: 11,
                        fontWeight: 600,
                        background: statusConfig.bg,
                        color: statusConfig.color,
                        border: `1px solid ${statusConfig.border}`,
                      }}
                    >
                      {statusLabel}
                    </span>
                    {isKrwDeposit(transfer) && isKrwOverdue(transfer) && (
                      <div style={{ marginTop: 4, fontSize: 11, color: '#DC2626' }}>송금 기한 지남</div>
                    )}
                  </td>
                </>
              );
            }}
      />

      {/* Detail Modal (Approval mode) */}
      {selectedTransfer && (
        <TransactionDetailModal
          transfer={selectedTransfer}
          dark={dark}
          mode="approval"
          onClose={() => setSelectedTransfer(null)}
          onApprove={async (requestId, txHash, krw, krwWithdrawal) => {
            try {
              if (isKrwWithdrawal(selectedTransfer)) {
                await approveWithdrawalMutation.mutateAsync({ requestId, krw: krwWithdrawal });
              } else if (selectedTransfer.direction === 'OUT') {
                const requiresTxHash = selectedTransfer.source !== 'PAYOUT_REQ';

                if (requiresTxHash && !txHash?.trim()) {
                  setToast({ message: 'Withdrawal approval requires tx_hash.', type: 'warning' });
                  return;
                }

                if (selectedTransfer.source === 'PAYOUT_REQ') {
                  await approvePayoutMutation.mutateAsync(getPayoutId(selectedTransfer, requestId));
                } else {
                  await approveWithdrawalMutation.mutateAsync({
                    requestId,
                    txHash: txHash!.trim(),
                  });
                }
              } else {
                await approveDepositMutation.mutateAsync({ requestId, krw });
              }
              setSelectedTransfer(null);
              setToast({ message: '승인이 완료되었습니다.', type: 'success' });
            } catch {
              setToast({ message: '승인 처리에 실패했습니다.', type: 'warning' });
            }
          }}
          onReject={async (requestId, reason) => {
            try {
              if (selectedTransfer.direction === 'OUT') {
                if (selectedTransfer.source === 'PAYOUT_REQ') {
                  await rejectPayoutMutation.mutateAsync({
                    payoutId: getPayoutId(selectedTransfer, requestId),
                    note: reason,
                  });
                } else {
                  await rejectWithdrawalMutation.mutateAsync({ requestId, note: reason });
                }
              } else {
                await rejectDepositMutation.mutateAsync({ requestId, reason });
              }
              setSelectedTransfer(null);
              setToast({ message: '반려 처리되었습니다.', type: 'warning' });
            } catch {
              setToast({ message: '반려 처리에 실패했습니다.', type: 'warning' });
            }
          }}
        />
      )}

      {toast && (
        <Toast
          message={toast.message}
          type={toast.type}
          dark={dark}
          onDone={() => setToast(null)}
        />
      )}
    </div>
  );
}
