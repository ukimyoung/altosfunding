import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  confirmNewsWeek,
  createNewsEvent,
  createNewsEventType,
  deleteNewsSymbol,
  getNewsSettings,
  listNewsEventHistory,
  listNewsEvents,
  listNewsEventTypes,
  listNewsImports,
  listNewsScopes,
  listNewsSettingsHistory,
  listNewsSymbols,
  listNewsWeeks,
  saveNewsSymbol,
  unconfirmNewsWeek,
  updateNewsEvent,
  updateNewsEventType,
  updateNewsSettings,
  uploadNewsCalendar,
} from '@/api/newsCalendar';
import type { NewsEventListParams, NewsEventTypeInput, NewsSettings } from '@/api/newsCalendar';

export const newsQueryKeys = {
  all: ['admin', 'news-calendar'] as const,
  settings: () => [...newsQueryKeys.all, 'settings'] as const,
  settingsHistory: (page: number) => [...newsQueryKeys.all, 'settings-history', page] as const,
  scopes: () => [...newsQueryKeys.all, 'scopes'] as const,
  eventTypes: () => [...newsQueryKeys.all, 'event-types'] as const,
  symbols: () => [...newsQueryKeys.all, 'symbols'] as const,
  imports: (page: number) => [...newsQueryKeys.all, 'imports', page] as const,
  weeks: (from?: string, to?: string) => [...newsQueryKeys.all, 'weeks', from ?? '', to ?? ''] as const,
  events: (params: NewsEventListParams) => [...newsQueryKeys.all, 'events', params] as const,
  eventHistory: (id: number) => [...newsQueryKeys.all, 'event-history', id] as const,
};

const useInvalidateAll = () => {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: newsQueryKeys.all });
};

export const useNewsSettingsQuery = () => useQuery({ queryKey: newsQueryKeys.settings(), queryFn: getNewsSettings });

export const useNewsSettingsHistoryQuery = (page: number, enabled: boolean) =>
  useQuery({
    queryKey: newsQueryKeys.settingsHistory(page),
    queryFn: () => listNewsSettingsHistory({ page, size: 10 }),
    placeholderData: keepPreviousData,
    enabled,
  });

export const useNewsScopesQuery = () =>
  useQuery({ queryKey: newsQueryKeys.scopes(), queryFn: listNewsScopes, staleTime: 10 * 60_000 });

export const useNewsEventTypesQuery = () => useQuery({ queryKey: newsQueryKeys.eventTypes(), queryFn: listNewsEventTypes });

export const useNewsSymbolsQuery = () => useQuery({ queryKey: newsQueryKeys.symbols(), queryFn: listNewsSymbols });

export const useNewsImportsQuery = (page: number) =>
  useQuery({
    queryKey: newsQueryKeys.imports(page),
    queryFn: () => listNewsImports({ page, size: 20 }),
    placeholderData: keepPreviousData,
  });

export const useNewsWeeksQuery = (dateFrom?: string, dateTo?: string) =>
  useQuery({
    queryKey: newsQueryKeys.weeks(dateFrom, dateTo),
    queryFn: () => listNewsWeeks({ date_from: dateFrom, date_to: dateTo }),
  });

export const useNewsEventsQuery = (params: NewsEventListParams, enabled = true) =>
  useQuery({
    queryKey: newsQueryKeys.events(params),
    queryFn: () => listNewsEvents(params),
    placeholderData: keepPreviousData,
    enabled,
  });

export const useNewsEventHistoryQuery = (id: number | null) =>
  useQuery({
    queryKey: newsQueryKeys.eventHistory(id ?? 0),
    queryFn: () => listNewsEventHistory(id as number),
    enabled: id !== null,
  });

export function useUpdateNewsSettingsMutation() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: (payload: NewsSettings & { reason: string }) => updateNewsSettings(payload),
    onSuccess: () => void invalidate(),
  });
}

/** 파일 미리보기 (저장 안 함) */
export function usePreviewNewsCalendarMutation() {
  return useMutation({ mutationFn: (file: File) => uploadNewsCalendar(file, true) });
}

export function useApplyNewsCalendarMutation() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: (file: File) => uploadNewsCalendar(file, false),
    onSuccess: () => void invalidate(),
  });
}

export function useConfirmNewsWeekMutation() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ weekStart, note }: { weekStart: string; note?: string }) => confirmNewsWeek(weekStart, note),
    onSuccess: () => void invalidate(),
  });
}

export function useUnconfirmNewsWeekMutation() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ weekStart, reason }: { weekStart: string; reason: string }) => unconfirmNewsWeek(weekStart, reason),
    onSuccess: () => void invalidate(),
  });
}

export function useCreateNewsEventMutation() {
  const invalidate = useInvalidateAll();
  return useMutation({ mutationFn: createNewsEvent, onSuccess: () => void invalidate() });
}

export function useUpdateNewsEventMutation() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ id, ...payload }: Parameters<typeof updateNewsEvent>[1] & { id: number }) => updateNewsEvent(id, payload),
    onSuccess: () => void invalidate(),
  });
}

export function useSaveNewsEventTypeMutation() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number | null; payload: NewsEventTypeInput }) =>
      id === null ? createNewsEventType(payload) : updateNewsEventType(id, payload),
    onSuccess: () => void invalidate(),
  });
}

export function useSaveNewsSymbolMutation() {
  const invalidate = useInvalidateAll();
  return useMutation({
    mutationFn: ({ symbol, scope_codes, note }: { symbol: string; scope_codes: string[]; note?: string | null }) =>
      saveNewsSymbol(symbol, { scope_codes, note }),
    onSuccess: () => void invalidate(),
  });
}

export function useDeleteNewsSymbolMutation() {
  const invalidate = useInvalidateAll();
  return useMutation({ mutationFn: (symbol: string) => deleteNewsSymbol(symbol), onSuccess: () => void invalidate() });
}
