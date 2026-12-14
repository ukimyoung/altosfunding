import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  getAdminPayout,
  getAdminPayoutSummary,
  getPayoutHedgeCheck,
  getPayoutNewsCheck,
  listAdminPayouts,
  recheckPayoutHedge,
  recheckPayoutNews,
  requestPayoutHedgeInfo,
} from '@/api/payout';
import type { AdminPayoutSummaryParams, ListAdminPayoutsParams } from '@/api/payout';

export const payoutQueryKeys = {
  all: ['admin', 'payouts'] as const,
  list: (params: ListAdminPayoutsParams = {}) => [...payoutQueryKeys.all, 'list', params] as const,
  summary: (params: AdminPayoutSummaryParams = {}) => [...payoutQueryKeys.all, 'summary', params] as const,
  detail: (payoutId: number) => [...payoutQueryKeys.all, 'detail', payoutId] as const,
  newsCheck: (payoutId: number) => [...payoutQueryKeys.all, 'news-check', payoutId] as const,
  hedgeCheck: (payoutId: number) => [...payoutQueryKeys.all, 'hedge-check', payoutId] as const,
};

export function useAdminPayoutsQuery(params: ListAdminPayoutsParams = {}) {
  return useQuery({
    queryKey: payoutQueryKeys.list(params),
    queryFn: () => listAdminPayouts(params),
    placeholderData: keepPreviousData,
  });
}

export function useAdminPayoutSummaryQuery(params: AdminPayoutSummaryParams = {}) {
  return useQuery({
    queryKey: payoutQueryKeys.summary(params),
    queryFn: () => getAdminPayoutSummary(params),
  });
}

export function useAdminPayoutQuery(payoutId: number | null) {
  return useQuery({
    queryKey: payoutQueryKeys.detail(payoutId ?? 0),
    queryFn: () => getAdminPayout(payoutId as number),
    enabled: payoutId != null,
  });
}

/** 뉴스 거래 점검 결과. 점검 대기(WAITING) 중이면 15초마다 다시 본다. */
export function usePayoutNewsCheckQuery(payoutId: number | null) {
  return useQuery({
    queryKey: payoutQueryKeys.newsCheck(payoutId ?? 0),
    queryFn: () => getPayoutNewsCheck(payoutId as number),
    enabled: payoutId != null,
    refetchInterval: (query) => (query.state.data?.current?.status === 'WAITING' ? 15_000 : false),
  });
}

export function useRecheckPayoutNewsMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ payoutId, reason }: { payoutId: number; reason?: string | null }) => recheckPayoutNews(payoutId, reason),
    onSuccess: (data, { payoutId }) => {
      queryClient.setQueryData(payoutQueryKeys.newsCheck(payoutId), data);
      void queryClient.invalidateQueries({ queryKey: payoutQueryKeys.all });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'wallet'] });
    },
  });
}

/** 양방(헤지) 거래 점검 결과. 점검 대기(WAITING) 중이면 15초마다 다시 본다. */
export function usePayoutHedgeCheckQuery(payoutId: number | null) {
  return useQuery({
    queryKey: payoutQueryKeys.hedgeCheck(payoutId ?? 0),
    queryFn: () => getPayoutHedgeCheck(payoutId as number),
    enabled: payoutId != null,
    refetchInterval: (query) => (query.state.data?.current?.status === 'WAITING' ? 15_000 : false),
  });
}

export function useRecheckPayoutHedgeMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ payoutId, reason }: { payoutId: number; reason?: string | null }) => recheckPayoutHedge(payoutId, reason),
    onSuccess: (data, { payoutId }) => {
      queryClient.setQueryData(payoutQueryKeys.hedgeCheck(payoutId), data);
      // '걸린 거래 수익 빼고 지급' 금액은 뉴스·양방 합산이라 뉴스 점검 쪽 미리 계산도 다시 받는다.
      void queryClient.invalidateQueries({ queryKey: payoutQueryKeys.all });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'wallet'] });
    },
  });
}

export function useRequestPayoutHedgeInfoMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ payoutId, message }: { payoutId: number; message: string }) => requestPayoutHedgeInfo(payoutId, message),
    onSuccess: (data, { payoutId }) => {
      queryClient.setQueryData(payoutQueryKeys.hedgeCheck(payoutId), data);
      void queryClient.invalidateQueries({ queryKey: payoutQueryKeys.all });
    },
  });
}
