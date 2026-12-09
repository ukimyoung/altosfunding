import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  approveDepositRequest,
  approvePayoutRequest,
  approveWithdrawalRequest,
  getWalletRequestHistoryTotals,
  getWalletRequestsSummary,
  listPendingWalletRequests,
  listWalletRequestHistory,
  rejectDepositRequest,
  rejectPayoutRequest,
  rejectWithdrawalRequest,
} from '@/api/wallet';
import type {
  KrwApproval,
  ListPendingWalletRequestsParams,
  ListWalletRequestHistoryParams,
  WalletRequestHistoryTotalsParams,
  WalletRequestsSummaryParams,
} from '@/api/wallet';
import { pendingWatchOptions } from './watch';

export const walletQueryKeys = {
  all: ['admin', 'wallet'] as const,
  listPendingWalletRequestsRoot: () =>
    [...walletQueryKeys.all, 'ListPendingWalletRequests'] as const,
  listPendingWalletRequests: (params: ListPendingWalletRequestsParams = {}) =>
    [...walletQueryKeys.listPendingWalletRequestsRoot(), params] as const,
  listWalletRequestHistoryRoot: () => [...walletQueryKeys.all, 'ListWalletRequestHistory'] as const,
  listWalletRequestHistory: (params: ListWalletRequestHistoryParams = {}) =>
    [...walletQueryKeys.listWalletRequestHistoryRoot(), params] as const,
  walletRequestHistoryTotalsRoot: () =>
    [...walletQueryKeys.all, 'WalletRequestHistoryTotals'] as const,
  walletRequestHistoryTotals: (params: WalletRequestHistoryTotalsParams = {}) =>
    [...walletQueryKeys.walletRequestHistoryTotalsRoot(), params] as const,
  walletRequestsSummaryRoot: () => [...walletQueryKeys.all, 'WalletRequestsSummary'] as const,
  walletRequestsSummary: (params: WalletRequestsSummaryParams = {}) =>
    [...walletQueryKeys.walletRequestsSummaryRoot(), params] as const,
};

export function useListPendingWalletRequestsQuery(
  params: ListPendingWalletRequestsParams = {},
  enabled = true,
) {
  return useQuery({
    queryKey: walletQueryKeys.listPendingWalletRequests(params),
    queryFn: () => listPendingWalletRequests(params),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useListWalletRequestHistoryQuery(
  params: ListWalletRequestHistoryParams = {},
  enabled = true,
) {
  return useQuery({
    queryKey: walletQueryKeys.listWalletRequestHistory(params),
    queryFn: () => listWalletRequestHistory(params),
    enabled,
  });
}

export function useWalletRequestHistoryTotalsQuery(
  params: WalletRequestHistoryTotalsParams = {},
) {
  return useQuery({
    queryKey: walletQueryKeys.walletRequestHistoryTotals(params),
    queryFn: () => getWalletRequestHistoryTotals(params),
    placeholderData: keepPreviousData,
  });
}

export function useWalletRequestsSummaryQuery(params: WalletRequestsSummaryParams = {}) {
  return useQuery({
    queryKey: walletQueryKeys.walletRequestsSummary(params),
    queryFn: () => getWalletRequestsSummary(params),
  });
}

/** '입출금 승인 관리' 화면·사이드 메뉴 배지·탭 제목이 함께 쓰는 대기 건수 (검색 조건 없음). */
export const PENDING_WALLET_SUMMARY_PARAMS: WalletRequestsSummaryParams = { status: 'WAITING' };

/**
 * 대기 건수만 주기적으로 확인한다 (목록은 다시 부르지 않음).
 * 승인 화면에서는 30초, 다른 화면에서는 60초, 브라우저 탭이 안 보이면 2분마다.
 * 탭으로 돌아오면 바로 한 번 확인한다.
 */
export function usePendingWalletWatchQuery({ enabled, fast }: { enabled: boolean; fast: boolean }) {
  return useQuery({
    queryKey: walletQueryKeys.walletRequestsSummary(PENDING_WALLET_SUMMARY_PARAMS),
    queryFn: () => getWalletRequestsSummary(PENDING_WALLET_SUMMARY_PARAMS),
    enabled,
    ...pendingWatchOptions(fast),
  });
}

const useWalletRequestActionMutation = <TVariables,>(
  mutationFn: (variables: TVariables) => Promise<void>,
) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: walletQueryKeys.listPendingWalletRequestsRoot() });
      queryClient.invalidateQueries({ queryKey: walletQueryKeys.listWalletRequestHistoryRoot() });
      queryClient.invalidateQueries({ queryKey: walletQueryKeys.walletRequestsSummaryRoot() });
      queryClient.invalidateQueries({ queryKey: walletQueryKeys.walletRequestHistoryTotalsRoot() });
    },
  });
};

export function useApproveDepositRequestMutation() {
  return useWalletRequestActionMutation(
    ({ requestId, krw }: { requestId: string | number; krw?: KrwApproval }) =>
      approveDepositRequest(requestId, krw),
  );
}

export function useRejectDepositRequestMutation() {
  return useWalletRequestActionMutation(
    ({ requestId, reason, reasonEn }: { requestId: string | number; reason: string; reasonEn?: string | null }) =>
      rejectDepositRequest(requestId, { reason, reason_en: reasonEn || null }),
  );
}

export function useApproveWithdrawalRequestMutation() {
  return useWalletRequestActionMutation(
    ({
      requestId,
      txHash,
      krw,
    }: {
      requestId: string | number;
      txHash?: string;
      krw?: { sent_at: string; memo: string };
    }) =>
      approveWithdrawalRequest(
        requestId,
        krw ? { sent_at: krw.sent_at, memo: krw.memo || undefined } : { tx_hash: txHash },
      ),
  );
}

export function useRejectWithdrawalRequestMutation() {
  return useWalletRequestActionMutation(
    ({ requestId, note, noteEn }: { requestId: string | number; note: string; noteEn?: string | null }) =>
      rejectWithdrawalRequest(requestId, { note, note_en: noteEn || null }),
  );
}

export function useApprovePayoutRequestMutation() {
  return useWalletRequestActionMutation((payoutId: string | number) =>
    approvePayoutRequest(payoutId),
  );
}

export function useRejectPayoutRequestMutation() {
  return useWalletRequestActionMutation(
    ({ payoutId, note, noteEn }: { payoutId: string | number; note: string; noteEn?: string | null }) =>
      rejectPayoutRequest(payoutId, { note, note_en: noteEn || null }),
  );
}
