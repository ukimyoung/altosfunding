import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { getViolationDetail, getViolationSummary, listViolations } from '@/api/violation';
import type { ListViolationsParams } from '@/api/violation';

export const violationQueryKeys = {
  all: ['admin', 'violation-history'] as const,
  list: (params: ListViolationsParams) => [...violationQueryKeys.all, 'list', params] as const,
  summary: (params: { date_from?: string; date_to?: string }) =>
    [...violationQueryKeys.all, 'summary', params] as const,
  detail: (eventId: string) => [...violationQueryKeys.all, 'detail', eventId] as const,
};

export function useViolationsQuery(params: ListViolationsParams) {
  return useQuery({
    queryKey: violationQueryKeys.list(params),
    queryFn: () => listViolations(params),
    placeholderData: keepPreviousData,
  });
}

export function useViolationSummaryQuery(params: { date_from?: string; date_to?: string }) {
  return useQuery({
    queryKey: violationQueryKeys.summary(params),
    queryFn: () => getViolationSummary(params),
    placeholderData: keepPreviousData,
  });
}

export function useViolationDetailQuery(eventId: string | null) {
  return useQuery({
    queryKey: violationQueryKeys.detail(eventId ?? ''),
    queryFn: () => getViolationDetail(eventId as string),
    enabled: eventId != null,
  });
}
