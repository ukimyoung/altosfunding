// 원화(KRW) 출금 — Core /api/v1/wallets/me/krw-withdraw/*
import api from './axios';

export type KrwWithdrawUnavailableReason = 'disabled' | 'kyc_required' | 'rate_unavailable';
export type KrwWithdrawStatus = 'REQUESTED' | 'APPROVED' | 'REJECTED' | 'CANCELLED';

export interface KrwBankAccount {
  bank_name: string;
  account_number: string;
  account_holder: string;
}

export interface KrwWithdrawRequest extends KrwBankAccount {
  request_id: number;
  status: KrwWithdrawStatus;
  usdt: number;
  fee_usdt: number;
  payout_krw: number;
  converted_krw: number;
  fee_krw: number;
  fee_pct: number;
  applied_rate: number;
  created_at: string;
  sent_at: string | null;
  processed_at: string | null;
  cancelled_at: string | null;
  reject_reason: string | null;
}

export interface KrwWithdrawConfig {
  enabled: boolean;
  available: boolean;
  unavailable_reason: KrwWithdrawUnavailableReason | null;
  /** 이용 대상이 'KYC 완료 회원만'인데 KYC 미승인 — USDT·원화 출금 모두 막힘 */
  kyc_required: boolean;
  applied_rate: number | null;
  rate_at: string | null;
  fee_pct: number;
  round_unit: number;
  min_usdt: number;
  max_usdt: number | null;
  daily_max_usdt: number | null;
  daily_remaining_usdt: number | null;
  notice: string[];
  saved_account: KrwBankAccount | null;
  open_requests: KrwWithdrawRequest[];
}

export interface KrwWithdrawQuote {
  usdt: number;
  applied_rate: number;
  rate_at: string | null;
  fee_pct: number;
  round_unit: number;
  converted_krw: number;
  fee_krw: number;
  rounding_krw: number;
  payout_krw: number;
}

export interface KrwWithdrawCreate extends KrwBankAccount {
  amount: number;
  verification_code?: string;
  totp_code?: string;
  expected_payout_krw?: number;
}

const BASE = '/v1/wallets/me/krw-withdraw';

export const getKrwWithdrawConfig = async (): Promise<KrwWithdrawConfig> =>
  (await api.get<KrwWithdrawConfig>(`${BASE}/config`)).data;

export const getKrwWithdrawQuote = async (amount: number): Promise<KrwWithdrawQuote> =>
  (await api.post<KrwWithdrawQuote>(`${BASE}/quote`, { amount })).data;

export const createKrwWithdraw = async (payload: KrwWithdrawCreate): Promise<KrwWithdrawRequest> =>
  (await api.post<KrwWithdrawRequest>(BASE, payload)).data;

export const cancelKrwWithdraw = async (requestId: number): Promise<KrwWithdrawRequest> =>
  (await api.post<KrwWithdrawRequest>(`${BASE}/${requestId}/cancel`)).data;
