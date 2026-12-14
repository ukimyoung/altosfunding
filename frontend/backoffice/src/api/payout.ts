import api from './axios';
import type { PayoutHedgeCheckSummary, PayoutNewsCheckSummary } from './wallet';

export type { PayoutHedgeCheckSummary, PayoutNewsCheckSummary };

// 재무/정산 > 펀디드 출금이력 (펀디드 계좌 수익 출금 신청 전체)
// 승인·거절은 입출금 승인 관리 화면(Payout 유형)에서 한다.

export type PayoutStatus = 'REQUESTED' | 'APPROVED' | 'EXECUTED' | 'REJECTED' | 'FAILED';

export interface AdminPayout {
  id: number;
  mt4_login: number;
  account_id: string;
  user_id: string;
  user_uid: string | null;
  user_email: string | null;
  user_nickname: string | null;
  product_name: string | null;
  capital: number;
  balance_at_request: number;
  gross_profit: number;
  profit_split_pct: number;
  trader_share: number;
  company_share: number;
  fee: number;
  amount: number;
  currency: string;
  status: PayoutStatus | string;
  approved_at: string | null;
  executed_at: string | null;
  rejected_at: string | null;
  rejected_reason: string | null;
  mt4_ticket: number | null;
  mt4_deducted_at: string | null;
  last_error: string | null;
  created_at: string;
  payout_mode?: 'FULL' | 'EXCLUDE_NEWS' | string;
  excluded_profit?: number;
  approve_note?: string | null;
  news_check?: PayoutNewsCheckSummary | null;
  hedge_check?: PayoutHedgeCheckSummary | null;
  info_requested_at?: string | null;
  info_request_message?: string | null;
}

export interface AdminPayoutHistory {
  from_status: string | null;
  to_status: string;
  note: string | null;
  actor_email: string | null;
  created_at: string;
}

export interface AdminPayoutDetail extends AdminPayout {
  account_status: string | null;
  approved_by_email: string | null;
  rejected_by_email: string | null;
  history: AdminPayoutHistory[];
}

export interface ListAdminPayoutsParams {
  keyword?: string;
  status?: string;
  start_date?: string;
  end_date?: string;
  /** 지금 양방(헤지) 점검 결과로 거르기: HITS(짝 있음) | WAITING | CLEAN */
  hedge?: 'HITS' | 'WAITING' | 'CLEAN';
  page?: number;
  size?: number;
}

export interface ListAdminPayoutsResponse {
  items: AdminPayout[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export type AdminPayoutSummaryParams = Pick<ListAdminPayoutsParams, 'keyword' | 'start_date' | 'end_date' | 'hedge'>;

export interface AdminPayoutSummary {
  total_count: number;
  pending_count: number;
  processing_count: number;
  executed_count: number;
  executed_amount: number;
  company_amount: number;
  rejected_count: number;
  /** 처리 대기 중 소명 요청을 보낸 건 */
  info_requested_count?: number;
}

export const listAdminPayouts = async (params: ListAdminPayoutsParams = {}) => {
  const response = await api.get<ListAdminPayoutsResponse>('/v1/admin/payouts', { params });
  return response.data;
};

export const getAdminPayoutSummary = async (params: AdminPayoutSummaryParams = {}) => {
  const response = await api.get<AdminPayoutSummary>('/v1/admin/payouts/summary', { params });
  return response.data;
};

export const getAdminPayout = async (payoutId: number) => {
  const response = await api.get<AdminPayoutDetail>(`/v1/admin/payouts/${payoutId}`);
  return response.data;
};

// ── 뉴스 거래 점검 (펀디드 출금 신청 때 발표 전후 거래 점검, 2026-12-14) ──

export interface PayoutNewsHit {
  mt4_order: number;
  symbol: string | null;
  symbol_base: string;
  trade_type: string | null;
  volume: number | null;
  leg: 'OPEN' | 'CLOSE';
  exec_time: string;
  close_reason: string | null;
  trade_profit: number;
  event_id: number;
  event_type_code: string | null;
  event_name: string | null;
  scope_code: string | null;
  scheduled_at: string;
  offset_seconds: number;
}

export interface PayoutNewsIncompleteReason {
  code: 'TRADES_NOT_SYNCED' | 'UNMAPPED_SYMBOLS' | 'TIME_UNKNOWN_EVENTS' | 'EMPTY_WEEKS' | string;
  message: string;
  symbols?: string[];
  weeks?: string[];
  events?: { id: number; name: string; date: string }[];
}

export interface PayoutNewsCheck extends PayoutNewsCheckSummary {
  payout_request_id: number;
  period_from: string;
  period_to: string;
  before_seconds: number;
  after_seconds: number;
  incomplete_reasons: PayoutNewsIncompleteReason[];
  events_count: number;
  trades_count: number;
  hits_count: number;
  unmapped_symbols: string[];
  empty_weeks: string[];
  unconfirmed_weeks: string[];
  trades_synced_at: string | null;
  is_current: boolean;
  requested_by_email: string | null;
  request_reason: string | null;
  last_error: string | null;
  created_at: string;
  hits: PayoutNewsHit[];
}

export interface PayoutExcludePreview {
  gross_profit: number;
  excluded_profit: number;
  payable_profit: number;
  profit_split_pct: number;
  trader_share: number;
  amount: number;
  full_amount: number;
  available: boolean;
}

export interface PayoutNewsCheckDetail {
  exclude_preview: PayoutExcludePreview | null;
  payout_mode: 'FULL' | 'EXCLUDE_NEWS' | string;
  excluded_profit: number;
  approve_note: string | null;
  current: PayoutNewsCheck | null;
  previous: PayoutNewsCheck[];
}

export const getPayoutNewsCheck = async (payoutId: number) =>
  (await api.get<PayoutNewsCheckDetail>(`/v1/admin/payouts/${payoutId}/news-check`)).data;

export const recheckPayoutNews = async (payoutId: number, reason?: string | null) =>
  (await api.post<PayoutNewsCheckDetail>(`/v1/admin/payouts/${payoutId}/news-check/recheck`, { reason: reason || null })).data;

// ── 양방(헤지) 거래 점검 (펀디드 출금 신청 때 다른 펀디드 계좌와 반대 방향 짝 점검, 2026-12-14) ──

export interface PayoutHedgePair {
  mt4_order: number;
  symbol: string | null;
  volume: number | null;
  action: 'BUY' | 'SELL' | string;
  open_time: string | null;
  close_time: string | null;
  is_open: boolean;
  /** 신청 계좌 거래의 순손익 (손익+수수료+스왑) */
  trade_profit: number;
  counter_account_id: string;
  counter_mt4_login: number | null;
  counter_account_status: string | null;
  counter_user_uid: string | null;
  counter_user_email: string | null;
  counter_mt4_order: number;
  counter_action: string;
  counter_open_time: string | null;
  counter_close_time: string | null;
  counter_profit: number | null;
  open_diff_seconds: number | null;
  close_diff_seconds: number | null;
  close_match: boolean;
  pnl_match: boolean;
  same_user: boolean;
  same_ips: string[];
  /** SPONSOR = 상대가 신청 회원의 추천인, SPONSORED = 신청 회원이 상대의 추천인 */
  referral: 'SPONSOR' | 'SPONSORED' | string | null;
}

export interface PayoutHedgeIncompleteReason {
  code: 'TRADES_NOT_SYNCED' | 'COUNTERPARTS_NOT_SYNCED' | string;
  message: string;
  count?: number;
  mt4_logins?: number[];
}

export interface PayoutHedgeCheck extends PayoutHedgeCheckSummary {
  payout_request_id: number;
  period_from: string;
  period_to: string;
  open_window_seconds: number;
  close_window_seconds: number;
  pnl_match_ratio: number;
  incomplete_reasons: PayoutHedgeIncompleteReason[];
  trades_count: number;
  trades_synced_at: string | null;
  is_current: boolean;
  requested_by_email: string | null;
  request_reason: string | null;
  last_error: string | null;
  created_at: string;
  pairs: PayoutHedgePair[];
}

export interface PayoutHedgeCheckDetail {
  exclude_preview: PayoutExcludePreview | null;
  payout_mode: 'FULL' | 'EXCLUDE_NEWS' | string;
  excluded_profit: number;
  approve_note: string | null;
  info_requested_at: string | null;
  info_requested_by_email: string | null;
  info_request_message: string | null;
  current: PayoutHedgeCheck | null;
  previous: PayoutHedgeCheck[];
}

export const getPayoutHedgeCheck = async (payoutId: number) =>
  (await api.get<PayoutHedgeCheckDetail>(`/v1/admin/payouts/${payoutId}/hedge-check`)).data;

export const recheckPayoutHedge = async (payoutId: number, reason?: string | null) =>
  (await api.post<PayoutHedgeCheckDetail>(`/v1/admin/payouts/${payoutId}/hedge-check/recheck`, { reason: reason || null })).data;

export const requestPayoutHedgeInfo = async (payoutId: number, message: string) =>
  (await api.post<PayoutHedgeCheckDetail>(`/v1/admin/payouts/${payoutId}/hedge-check/request-info`, { message })).data;
