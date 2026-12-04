// 원화(KRW) 입금 — Core /api/v1/wallets/me/krw-deposit/*
import api from './axios';

export type KrwUnavailableReason = 'disabled' | 'kyc_required' | 'rate_unavailable';
export type KrwRequestStatus = 'PENDING' | 'APPROVED' | 'REJECTED' | 'EXPIRED' | 'CANCELLED';

export interface KrwBankInfo {
  bank_name: string;
  account_number: string;
  account_holder: string;
}

export interface KrwDepositRequest {
  request_id: number;
  status: KrwRequestStatus;
  usdt: number;
  credited_usdt: number | null;
  total_krw: number;
  converted_krw: number;
  fee_krw: number;
  fee_pct: number;
  applied_rate: number;
  sender_name: string;
  bank: KrwBankInfo;
  expires_at: string;
  created_at: string;
  reject_reason: string | null;
}

export interface KrwDepositConfig {
  enabled: boolean;
  available: boolean;
  unavailable_reason: KrwUnavailableReason | null;
  applied_rate: number | null;
  rate_at: string | null;
  fee_pct: number;
  round_unit: number;
  quote_minutes: number;
  min_usdt: number;
  max_usdt: number | null;
  daily_max_usdt: number | null;
  daily_remaining_usdt: number | null;
  notice: string[];
  open_request: KrwDepositRequest | null;
}

export interface KrwQuote {
  usdt: number;
  applied_rate: number;
  rate_at: string | null;
  fee_pct: number;
  converted_krw: number;
  fee_krw: number;
  total_krw: number;
  quote_minutes: number;
}

const BASE = '/v1/wallets/me/krw-deposit';

export const getKrwDepositConfig = async (): Promise<KrwDepositConfig> =>
  (await api.get<KrwDepositConfig>(`${BASE}/config`)).data;

export const getKrwQuote = async (amount: number): Promise<KrwQuote> =>
  (await api.post<KrwQuote>(`${BASE}/quote`, { amount })).data;

export const createKrwDeposit = async (payload: {
  amount: number;
  sender_name: string;
  expected_total_krw?: number;
}): Promise<KrwDepositRequest> => (await api.post<KrwDepositRequest>(BASE, payload)).data;

export const getKrwDeposit = async (requestId: number): Promise<KrwDepositRequest> =>
  (await api.get<KrwDepositRequest>(`${BASE}/${requestId}`)).data;

export const cancelKrwDeposit = async (requestId: number): Promise<KrwDepositRequest> =>
  (await api.post<KrwDepositRequest>(`${BASE}/${requestId}/cancel`)).data;
