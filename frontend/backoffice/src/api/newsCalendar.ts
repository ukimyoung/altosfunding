// 운영 관리 > 뉴스 발표 일정 (펀디드 뉴스 거래 점검, 2026-12-14)
// 관리자가 매주 Forex Factory 주간 내보내기 파일(JSON·XML)을 올리고 그 주 일정을 확인한다.
// 펀디드 출금 신청 때 이 일정의 발표 시각 전후(기본 5분)에 관련 종목 체결이 있었는지 점검한다 (3단계).
// Core: /api/v1/admin/news/*
import api from './axios';

export type NewsScopeCode = 'USD' | 'EUR' | 'GBP' | 'CAD' | 'AUD' | 'NZD' | 'CHF' | 'OIL' | string;
export type NewsCategory = 'RATE' | 'EMPLOYMENT' | 'INFLATION' | 'GDP' | 'INVENTORY' | 'OTHER';
export type ImportAction = 'NEW' | 'TIME_CHANGED' | 'UNCHANGED' | 'RESTORED' | 'CANCELLED' | 'KEPT_MANUAL';

export interface NewsSettings {
  before_seconds: number;
  after_seconds: number;
}

export interface NewsSettingsHistoryItem {
  id: number;
  old_value: NewsSettings | null;
  new_value: NewsSettings;
  reason: string | null;
  admin_email: string | null;
  changed_at: string;
}

export interface Paged<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface NewsScope {
  code: NewsScopeCode;
  name_ko: string;
  name_en: string;
  description: string | null;
}

export interface NewsAlias {
  country: string;
  title: string;
}

export interface NewsEventType {
  id: number;
  code: string;
  scope_code: NewsScopeCode;
  name_ko: string;
  name_en: string;
  category: NewsCategory;
  is_active: boolean;
  sort: number;
  aliases: Array<NewsAlias & { id: number; provider: string }>;
  updated_at: string;
}

export interface NewsEventTypeInput {
  code?: string;
  scope_code?: string;
  name_ko?: string;
  name_en?: string;
  category?: NewsCategory;
  is_active?: boolean;
  sort?: number;
  aliases?: NewsAlias[];
}

export interface NewsSymbol {
  symbol_base: string;
  scope_codes: string[];
  note: string | null;
  updated_at: string;
  updated_by_email: string | null;
}

export interface NewsSymbolList {
  items: NewsSymbol[];
  unmapped: Array<{ symbol_base: string; trade_count: number; last_trade_at: string | null }>;
}

export interface ImportItem {
  action: ImportAction;
  event_id: number | null;
  country: string;
  title: string;
  impact: string | null;
  scheduled_at: string;
  previous_scheduled_at: string | null;
  time_unknown: boolean;
  restricted: boolean;
  event_type_id: number | null;
  event_type_name: string | null;
  scope_code: string | null;
}

export interface ImportResult {
  dry_run: boolean;
  import_id: number | null;
  file_format: 'JSON' | 'XML';
  week_start: string;
  week_end: string;
  total_rows: number;
  skipped_rows: number;
  restricted_rows: number;
  reference_rows: number;
  counts: Record<ImportAction, number>;
  unconfirms_week: boolean;
  items: ImportItem[];
}

export interface ImportLog {
  id: number;
  file_name: string | null;
  file_format: string;
  week_start: string;
  total_rows: number;
  restricted_rows: number;
  reference_rows: number;
  inserted: number;
  updated: number;
  cancelled: number;
  restored: number;
  kept_manual: number;
  uploaded_by_email: string | null;
  created_at: string;
}

export interface NewsWeek {
  week_start: string;
  week_end: string;
  restricted_events: number;
  last_import_id: number | null;
  last_imported_at: string | null;
  confirmed_at: string | null;
  confirmed_by_email: string | null;
  note: string | null;
}

export interface NewsEvent {
  id: number;
  event_type_id: number | null;
  event_type_code: string | null;
  event_type_name: string | null;
  scope_code: string | null;
  restricted: boolean;
  source: 'FOREX_FACTORY' | 'ADMIN';
  country: string;
  title: string;
  impact: string | null;
  scheduled_at: string;
  time_unknown: boolean;
  week_start: string;
  status: 'SCHEDULED' | 'CANCELLED';
  manual_override: boolean;
  updated_at: string;
}

export interface NewsEventHistoryItem {
  id: number;
  action: 'CREATED' | 'TIME_CHANGED' | 'UPDATED' | 'CANCELLED' | 'RESTORED';
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  reason: string | null;
  import_id: number | null;
  admin_email: string | null;
  changed_at: string;
}

export interface NewsEventListParams {
  date_from: string;
  date_to: string;
  restricted_only?: boolean;
  include_cancelled?: boolean;
  scope_code?: string;
  page?: number;
  size?: number;
}

const BASE = '/v1/admin/news';

export const getNewsSettings = async () => (await api.get<NewsSettings>(`${BASE}/settings`)).data;
export const updateNewsSettings = async (payload: NewsSettings & { reason: string }) =>
  (await api.put<NewsSettings>(`${BASE}/settings`, payload)).data;
export const listNewsSettingsHistory = async (params: { page?: number; size?: number }) =>
  (await api.get<Paged<NewsSettingsHistoryItem>>(`${BASE}/settings/history`, { params })).data;

export const listNewsScopes = async () => (await api.get<NewsScope[]>(`${BASE}/scopes`)).data;
export const listNewsEventTypes = async () => (await api.get<NewsEventType[]>(`${BASE}/event-types`)).data;
export const createNewsEventType = async (payload: NewsEventTypeInput) =>
  (await api.post<NewsEventType>(`${BASE}/event-types`, payload)).data;
export const updateNewsEventType = async (id: number, payload: NewsEventTypeInput) =>
  (await api.patch<NewsEventType>(`${BASE}/event-types/${id}`, payload)).data;

export const listNewsSymbols = async () => (await api.get<NewsSymbolList>(`${BASE}/symbols`)).data;
export const saveNewsSymbol = async (symbol: string, payload: { scope_codes: string[]; note?: string | null }) =>
  (await api.put<NewsSymbol>(`${BASE}/symbols/${encodeURIComponent(symbol)}`, payload)).data;
export const deleteNewsSymbol = async (symbol: string) => {
  await api.delete(`${BASE}/symbols/${encodeURIComponent(symbol)}`);
};

export const uploadNewsCalendar = async (file: File, dryRun: boolean) => {
  const form = new FormData();
  form.append('file', file);
  form.append('dry_run', dryRun ? 'true' : 'false');
  return (await api.post<ImportResult>(`${BASE}/imports`, form)).data;
};
export const listNewsImports = async (params: { page?: number; size?: number }) =>
  (await api.get<Paged<ImportLog>>(`${BASE}/imports`, { params })).data;

export const listNewsWeeks = async (params: { date_from?: string; date_to?: string } = {}) =>
  (await api.get<NewsWeek[]>(`${BASE}/weeks`, { params })).data;
export const confirmNewsWeek = async (weekStart: string, note?: string) =>
  (await api.post<NewsWeek>(`${BASE}/weeks/${weekStart}/confirm`, { note: note || null })).data;
export const unconfirmNewsWeek = async (weekStart: string, reason: string) =>
  (await api.post<NewsWeek>(`${BASE}/weeks/${weekStart}/unconfirm`, { reason })).data;

export const listNewsEvents = async (params: NewsEventListParams) =>
  (await api.get<Paged<NewsEvent>>(`${BASE}/events`, { params })).data;
export const createNewsEvent = async (payload: { event_type_id: number; scheduled_at: string; reason: string }) =>
  (await api.post<NewsEvent>(`${BASE}/events`, payload)).data;
export const updateNewsEvent = async (
  id: number,
  payload: { scheduled_at?: string; status?: 'SCHEDULED' | 'CANCELLED'; event_type_id?: number | null; reason: string },
) => (await api.patch<NewsEvent>(`${BASE}/events/${id}`, payload)).data;
export const listNewsEventHistory = async (id: number) =>
  (await api.get<NewsEventHistoryItem[]>(`${BASE}/events/${id}/history`)).data;
