import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  getRejectReasons,
  getWalletRejectReasonOptions,
  listRejectReasonHistory,
  updateRejectReasons,
} from '@/api/rejectReasons';
import type { RejectReasonsSettings, UpdateRejectReasonsRequest } from '@/api/rejectReasons';

export const rejectReasonQueryKeys = {
  all: ['admin', 'reject-reasons'] as const,
  settings: () => [...rejectReasonQueryKeys.all, 'settings'] as const,
  historyRoot: () => [...rejectReasonQueryKeys.all, 'history'] as const,
  history: (page: number, size: number) => [...rejectReasonQueryKeys.historyRoot(), page, size] as const,
  options: (direction?: 'IN' | 'OUT') => [...rejectReasonQueryKeys.all, 'options', direction ?? 'ALL'] as const,
};

export function useRejectReasonsQuery() {
  return useQuery({ queryKey: rejectReasonQueryKeys.settings(), queryFn: getRejectReasons });
}

export function useRejectReasonHistoryQuery(page: number, size: number) {
  return useQuery({
    queryKey: rejectReasonQueryKeys.history(page, size),
    queryFn: () => listRejectReasonHistory({ page, size }),
    placeholderData: keepPreviousData,
  });
}

/** 입출금 상세 팝업의 반려 사유 목록. 반려 영역을 열 때만 부른다. */
export function useWalletRejectReasonOptionsQuery(direction: 'IN' | 'OUT' | undefined, enabled: boolean) {
  return useQuery({
    queryKey: rejectReasonQueryKeys.options(direction),
    queryFn: () => getWalletRejectReasonOptions(direction),
    enabled,
    staleTime: 60_000,
  });
}

export function useUpdateRejectReasonsMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: UpdateRejectReasonsRequest) => updateRejectReasons(payload),
    onSuccess: (data: RejectReasonsSettings) => {
      queryClient.setQueryData(rejectReasonQueryKeys.settings(), data);
      void queryClient.invalidateQueries({ queryKey: rejectReasonQueryKeys.historyRoot() });
      void queryClient.invalidateQueries({ queryKey: [...rejectReasonQueryKeys.all, 'options'] });
    },
  });
}
