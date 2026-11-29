import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { getAdminPayout, getAdminPayoutSummary, listAdminPayouts } from '@/api/payout';
import type { AdminPayoutSummaryParams, ListAdminPayoutsParams } from '@/api/payout';

export const payoutQueryKeys = {
  all: ['admin', 'payouts'] as const,
  list: (params: ListAdminPayoutsParams = {}) => [...payoutQueryKeys.all, 'list', params] as const,
  summary: (params: AdminPayoutSummaryParams = {}) => [...payoutQueryKeys.all, 'summary', params] as const,
  detail: (payoutId: number) => [...payoutQueryKeys.all, 'detail', payoutId] as const,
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
