import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getHedgeReview, listHedgeReviews, runHedgeReviewAction } from '@/api/hedgeReview';
import type { HedgeReviewAction, ListHedgeReviewsParams } from '@/api/hedgeReview';

export const hedgeReviewQueryKeys = {
  all: ['admin', 'hedge-reviews'] as const,
  list: (params: ListHedgeReviewsParams = {}) => [...hedgeReviewQueryKeys.all, 'list', params] as const,
  detail: (id: string) => [...hedgeReviewQueryKeys.all, 'detail', id] as const,
};

export function useHedgeReviewsQuery(params: ListHedgeReviewsParams = {}) {
  return useQuery({
    queryKey: hedgeReviewQueryKeys.list(params),
    queryFn: () => listHedgeReviews(params),
    placeholderData: keepPreviousData,
  });
}

export function useHedgeReviewQuery(id: string | null) {
  return useQuery({
    queryKey: hedgeReviewQueryKeys.detail(id ?? ''),
    queryFn: () => getHedgeReview(id as string),
    enabled: id != null,
  });
}

export function useHedgeReviewActionMutation(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ action, text }: { action: HedgeReviewAction; text: string }) =>
      runHedgeReviewAction(id, action, text),
    onSuccess: (data) => {
      queryClient.setQueryData(hedgeReviewQueryKeys.detail(id), data);
      queryClient.invalidateQueries({ queryKey: [...hedgeReviewQueryKeys.all, 'list'] });
      queryClient.invalidateQueries({ queryKey: ['admin', 'dashboard'] });
    },
  });
}
