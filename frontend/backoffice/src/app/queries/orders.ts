import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  cancelOrder,
  getChallengeOrder,
  getChallengeOrdersSummary,
  listChallengeOrders,
  previewOrderCancel,
} from '@/api/order';
import type { ListChallengeOrdersParams } from '@/api/order';

export const ordersQueryKeys = {
  all: ['admin', 'orders'] as const,
  challengeOrders: (params: ListChallengeOrdersParams) =>
    [...ordersQueryKeys.all, 'challenge-orders', params] as const,
  challengeOrder: (orderId: string) => [...ordersQueryKeys.all, 'challenge-order', orderId] as const,
  cancelPreview: (orderId: string, accountIds: string[]) =>
    [...ordersQueryKeys.challengeOrder(orderId), 'cancel-preview', accountIds] as const,
  challengeOrdersSummary: () => [...ordersQueryKeys.all, 'challenge-orders-summary'] as const,
};

export function useListChallengeOrdersQuery(params: ListChallengeOrdersParams = {}) {
  return useQuery({
    queryKey: ordersQueryKeys.challengeOrders(params),
    queryFn: () => listChallengeOrders(params),
    placeholderData: keepPreviousData,
  });
}

export function useChallengeOrdersSummaryQuery() {
  return useQuery({
    queryKey: ordersQueryKeys.challengeOrdersSummary(),
    queryFn: getChallengeOrdersSummary,
  });
}

export function useChallengeOrderQuery(orderId: string) {
  return useQuery({
    queryKey: ordersQueryKeys.challengeOrder(orderId),
    queryFn: () => getChallengeOrder(orderId),
    refetchOnMount: 'always',
  });
}

export function useOrderCancelPreviewQuery(orderId: string, accountIds: string[], enabled: boolean) {
  return useQuery({
    queryKey: ordersQueryKeys.cancelPreview(orderId, accountIds),
    queryFn: () => previewOrderCancel(orderId, accountIds),
    enabled: enabled && accountIds.length > 0,
    gcTime: 0,
    staleTime: 0,
    retry: false,
  });
}

export function useCancelOrderMutation(orderId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ accountIds, reason }: { accountIds: string[]; reason: string }) =>
      cancelOrder(orderId, accountIds, reason),
    // 주문·매출·계좌·커미션·리워드·쿠폰 화면이 모두 바뀐다.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin'] }),
  });
}
