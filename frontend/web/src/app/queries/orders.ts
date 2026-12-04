import { useQuery } from '@tanstack/react-query';
import { getDailyPurchaseLimit, ListUserOrders, type ListOrdersParams } from '@/api/orders';

export const ordersQueryKeys = {
  all: ['orders'] as const,
  list: (params: ListOrdersParams) => [...ordersQueryKeys.all, 'list', params] as const,
  dailyLimit: () => [...ordersQueryKeys.all, 'daily-limit'] as const,
};

export function useOrdersQuery(params: ListOrdersParams) {
  return useQuery({
    queryKey: ordersQueryKeys.list(params),
    queryFn: () => ListUserOrders(params),
  });
}

/** 오늘(한국 시간) 챌린지 구매 한도·남은 수량 */
export function useDailyPurchaseLimitQuery() {
  return useQuery({
    queryKey: ordersQueryKeys.dailyLimit(),
    queryFn: getDailyPurchaseLimit,
  });
}
