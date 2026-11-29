import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  getPayoutRules,
  getProfitSplitSettings,
  listProfitSplitHistory,
  listNetworkFeeSettings,
  updateNetworkFeeSettings,
  updatePayoutRules,
  updateProfitSplitSettings,
} from '@/api/payoutSettings';
import type {
  ListProfitSplitHistoryParams,
  NetworkFeeSettings,
  PayoutRules,
  ProfitSplitSettings,
  UpdateNetworkFeeSettingsRequest,
  UpdateProfitSplitSettingsRequest,
} from '@/api/payoutSettings';

export const payoutSettingsQueryKeys = {
  all: ['admin', 'payout-settings'] as const,
  profitSplit: () => [...payoutSettingsQueryKeys.all, 'profit-split'] as const,
  profitSplitHistoryRoot: () => [...payoutSettingsQueryKeys.profitSplit(), 'history'] as const,
  profitSplitHistory: (params: ListProfitSplitHistoryParams = {}) =>
    [...payoutSettingsQueryKeys.profitSplitHistoryRoot(), params] as const,
  networkFees: () => [...payoutSettingsQueryKeys.all, 'network-fees'] as const,
  payoutRules: () => [...payoutSettingsQueryKeys.all, 'payout-rules'] as const,
};

export function useProfitSplitSettingsQuery() {
  return useQuery({
    queryKey: payoutSettingsQueryKeys.profitSplit(),
    queryFn: getProfitSplitSettings,
  });
}

export function useProfitSplitHistoryQuery(params: ListProfitSplitHistoryParams = {}) {
  return useQuery({
    queryKey: payoutSettingsQueryKeys.profitSplitHistory(params),
    queryFn: () => listProfitSplitHistory(params),
    placeholderData: keepPreviousData,
  });
}

export function usePayoutRulesQuery() {
  return useQuery({
    queryKey: payoutSettingsQueryKeys.payoutRules(),
    queryFn: getPayoutRules,
  });
}

export function useUpdatePayoutRulesMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: PayoutRules) => updatePayoutRules(payload),
    onSuccess: (data: PayoutRules) => {
      queryClient.setQueryData(payoutSettingsQueryKeys.payoutRules(), data);
    },
  });
}

export function useNetworkFeeSettingsQuery() {
  return useQuery({
    queryKey: payoutSettingsQueryKeys.networkFees(),
    queryFn: listNetworkFeeSettings,
  });
}

export function useUpdateProfitSplitSettingsMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: UpdateProfitSplitSettingsRequest) => updateProfitSplitSettings(payload),
    onSuccess: (data: ProfitSplitSettings) => {
      queryClient.setQueryData(payoutSettingsQueryKeys.profitSplit(), data);
      void queryClient.invalidateQueries({
        queryKey: payoutSettingsQueryKeys.profitSplitHistoryRoot(),
      });
    },
  });
}

export function useUpdateNetworkFeeSettingsMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: UpdateNetworkFeeSettingsRequest) => updateNetworkFeeSettings(payload),
    onSuccess: (data: NetworkFeeSettings[]) => {
      queryClient.setQueryData(payoutSettingsQueryKeys.networkFees(), data);
    },
  });
}
