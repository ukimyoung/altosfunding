// 원화(KRW) 출금 설정 — Core /api/v1/admin/krw-withdrawal/*
// 기준 환율(자동·수동)은 원화 입금 설정과 같이 쓴다.
import api from './axios';
import type { KrwEligibility, KrwRateStatus } from './krwDeposit';

export interface KrwWithdrawalSettings {
  enabled: boolean;
  eligibility: KrwEligibility;
  markdown_pct: number;
  fee_pct: number;
  min_usdt: number;
  max_usdt: number | null;
  daily_max_usdt: number | null;
  round_unit: 1 | 10 | 100;
  notice: string;
}

export interface KrwWithdrawalQuoteExample {
  usdt: number;
  converted_krw: number;
  fee_krw: number;
  rounding_krw: number;
  payout_krw: number;
}

export interface KrwWithdrawalOverview {
  settings: KrwWithdrawalSettings;
  rate: KrwRateStatus;
  example: KrwWithdrawalQuoteExample | null;
}

export interface KrwWithdrawalHistoryItem {
  id: number;
  changes: string[];
  old_value: KrwWithdrawalSettings | null;
  new_value: KrwWithdrawalSettings;
  reason: string | null;
  admin_email: string | null;
  changed_at: string;
}

export interface KrwWithdrawalHistoryPage {
  items: KrwWithdrawalHistoryItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

const BASE = '/v1/admin/krw-withdrawal';

export const getKrwWithdrawalSettings = async (): Promise<KrwWithdrawalOverview> =>
  (await api.get<KrwWithdrawalOverview>(`${BASE}/settings`)).data;

export const updateKrwWithdrawalSettings = async (
  settings: KrwWithdrawalSettings,
  reason: string,
): Promise<KrwWithdrawalOverview> => (await api.put<KrwWithdrawalOverview>(`${BASE}/settings`, { settings, reason })).data;

export const listKrwWithdrawalSettingsHistory = async (page = 1, size = 20): Promise<KrwWithdrawalHistoryPage> =>
  (await api.get<KrwWithdrawalHistoryPage>(`${BASE}/settings/history`, { params: { page, size } })).data;
