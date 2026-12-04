// 원화(KRW) 입금 설정 — Core /api/v1/admin/krw-deposit/*
import api from './axios';

export type KrwEligibility = 'ALL' | 'KYC_APPROVED';
export type KrwRateMode = 'AUTO' | 'MANUAL';

export interface KrwBankInfo {
  bank_name: string;
  account_number: string;
  account_holder: string;
}

export interface KrwDepositSettings {
  enabled: boolean;
  eligibility: KrwEligibility;
  bank: KrwBankInfo;
  rate_mode: KrwRateMode;
  rate_source: 'UPBIT';
  manual_rate: number | null;
  markup_pct: number;
  fee_pct: number;
  quote_minutes: number;
  min_usdt: number;
  max_usdt: number | null;
  daily_max_usdt: number | null;
  round_unit: 1 | 10 | 100;
  notice: string;
}

export interface KrwRateStatus {
  mode: KrwRateMode;
  base_rate: number | null;
  base_rate_at: string | null;
  applied_rate: number | null;
  available: boolean;
  auto: { source: string; rate: number | null; fetched_at: string | null; stale: boolean };
}

export interface KrwQuoteExample {
  usdt: number;
  converted_krw: number;
  fee_krw: number;
  total_krw: number;
}

export interface KrwDepositOverview {
  settings: KrwDepositSettings;
  rate: KrwRateStatus;
  example: KrwQuoteExample | null;
}

export interface KrwSettingsHistoryItem {
  id: number;
  changes: string[];
  old_value: KrwDepositSettings | null;
  new_value: KrwDepositSettings;
  reason: string | null;
  admin_email: string | null;
  changed_at: string;
}

export interface KrwSettingsHistoryPage {
  items: KrwSettingsHistoryItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

const BASE = '/v1/admin/krw-deposit';

export const getKrwDepositSettings = async (): Promise<KrwDepositOverview> =>
  (await api.get<KrwDepositOverview>(`${BASE}/settings`)).data;

export const updateKrwDepositSettings = async (settings: KrwDepositSettings, reason: string): Promise<KrwDepositOverview> =>
  (await api.put<KrwDepositOverview>(`${BASE}/settings`, { settings, reason })).data;

export const listKrwDepositSettingsHistory = async (page = 1, size = 20): Promise<KrwSettingsHistoryPage> =>
  (await api.get<KrwSettingsHistoryPage>(`${BASE}/settings/history`, { params: { page, size } })).data;

export const refreshKrwRate = async (): Promise<KrwDepositOverview> =>
  (await api.post<KrwDepositOverview>(`${BASE}/rate/refresh`)).data;

// 원화 입금 승인 전 미리 계산 — 받은 원화·입금 시각으로 적립할 USDT
export interface KrwSettlementPreview {
  received_krw: number;
  received_at: string;
  on_time: boolean;
  rate: number;
  rate_basis: 'QUOTE' | 'CURRENT';
  credited_usdt: number;
  fee_usdt: number;
  requested_usdt: number;
  difference_krw: number;
}

export const previewKrwSettlement = async (
  requestId: string | number,
  body: { received_krw: number; received_at?: string },
): Promise<KrwSettlementPreview> =>
  (await api.post<KrwSettlementPreview>(`${BASE}/requests/${requestId}/preview`, body)).data;
