import api from './axios';

export interface WalletTransaction {
  id: string | number;
  source: string;
  ref_id?: number;
  user_id: string;
  user_email: string;
  user_nickname: string;
  display_tx_type: string;
  tx_type: string;
  direction: 'IN' | 'OUT' | string;
  amount: number;
  fee: number;
  balance_after?: number | null;
  source_account: string | null;
  status: string;
  display_status?: string;
  wallet_type: string | null;
  tx_hash: string | null;
  network: string | null;
  wallet_address: string | null;
  description: string | null;
  reject_reason: string | null;
  reject_reason_en?: string | null;
  created_at: string;
  processed_at?: string | null;
  // 원화(KRW) 입금 (method === 'KRW')
  method?: 'USDT' | 'KRW';
  krw_amount?: number | null;
  received_krw?: number | null;
  received_at?: string | null; // 승인 때 관리자가 확인한 통장 입금 시각
  requested_usdt?: number | null;
  sender_name?: string | null;
  quote_expires_at?: string | null;
  // 원화(KRW) 출금: 받는 계좌와 계산 내역 (krw_amount = 받을 원화)
  bank_name?: string | null;
  account_number?: string | null;
  account_holder?: string | null;
  krw_withdrawal?: KrwWithdrawalDetail;
  // USDT 입금: 회원 화면에 보인 입금 주소, 지금 '암호화폐 입출금 설정'의 주소와 같은지 (false = 이전 주소)
  deposit_address?: string | null;
  deposit_address_is_current?: boolean | null;
  // 펀디드 수익 출금(PAYOUT_REQ): 뉴스 거래 점검 요약·승인 방식
  news_check?: PayoutNewsCheckSummary | null;
  // 펀디드 수익 출금(PAYOUT_REQ): 양방(헤지) 거래 점검 요약 (다른 펀디드 계좌와의 짝)
  hedge_check?: PayoutHedgeCheckSummary | null;
  payout_mode?: PayoutApproveMode | string;
}

export interface PayoutNewsCheckSummary {
  id: number;
  status: 'WAITING' | 'CLEAN' | 'HITS' | string;
  complete: boolean | null;
  hit_trades_count: number;
  hit_profit: number;
  checked_at: string | null;
}

export interface PayoutHedgeCheckSummary {
  id: number;
  status: 'WAITING' | 'CLEAN' | 'HITS' | string;
  complete: boolean | null;
  /** 짝이 있는 신청 계좌 거래 수 (중복 없이) */
  paired_trades_count: number;
  pairs_count: number;
  counter_accounts_count: number;
  /** 짝이 있는 신청 계좌 거래의 순손익 합계 */
  paired_profit: number;
  checked_at: string | null;
}

export interface KrwWithdrawalDetail {
  usdt: number;
  applied_rate: number;
  base_rate: number | null;
  rate_source: string | null;
  markdown_pct: number | null;
  fee_pct: number;
  converted_krw: number;
  fee_krw: number;
  rounding_krw: number;
  payout_krw: number;
  member_name: string;
  holder_matches: boolean;
  sent_at: string | null;
  admin_memo: string | null;
  cancelled_at: string | null;
}

export interface ListWalletRequestsResponse {
  items: WalletTransaction[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface ListPendingWalletRequestsParams {
  keyword?: string | null;
  display_tx_type?: string | null;
  direction?: 'IN' | 'OUT' | string | null;
  start_date?: string | null;
  end_date?: string | null;
  page?: number;
  size?: number;
}

export interface ListWalletRequestHistoryParams extends ListPendingWalletRequestsParams {
  display_status?: string | null;
}

export interface WalletRequestsSummary {
  pending_count: number;
  history_count: number;
  deposit_pending_count: number;
  withdraw_pending_count: number;
  /** 가장 최근 대기 신청 시각 (대기 건이 없으면 null). '새 요청' 알림 비교용 */
  latest_pending_at?: string | null;
}

export interface WalletRequestHistoryTotals {
  total_deposit_amount: number;
  total_withdraw_amount: number;
}

export type WalletRequestHistoryTotalsParams = Pick<
  ListWalletRequestHistoryParams,
  'keyword' | 'display_tx_type' | 'direction' | 'start_date' | 'end_date'
>;

export interface WalletRequestsSummaryParams {
  status?: string | null;
}

export const listPendingWalletRequests = async (
  params: ListPendingWalletRequestsParams = {},
): Promise<ListWalletRequestsResponse> => {
  const response = await api.get<ListWalletRequestsResponse>('/v1/admin/wallets/requests/pending', {
    params,
  });
  return response.data;
};

export const listWalletRequestHistory = async (
  params: ListWalletRequestHistoryParams = {},
): Promise<ListWalletRequestsResponse> => {
  const response = await api.get<ListWalletRequestsResponse>('/v1/admin/wallets/requests/history', {
    params,
  });
  return response.data;
};

export const getWalletRequestHistoryTotals = async (
  params: WalletRequestHistoryTotalsParams = {},
): Promise<WalletRequestHistoryTotals> => {
  const response = await api.get<WalletRequestHistoryTotals>(
    '/v1/admin/wallets/requests/history/totals',
    { params },
  );
  return response.data;
};

export const getWalletRequestsSummary = async (
  params: WalletRequestsSummaryParams = {},
): Promise<WalletRequestsSummary> => {
  const response = await api.get<WalletRequestsSummary>('/v1/admin/wallets/requests/summary', {
    params,
  });
  return response.data;
};

// 반려 사유: 한국어(reason/note)와 영어(reason_en/note_en). 영어가 비면 회원에게 한국어가 보인다.
export interface RejectDepositRequestParams {
  reason: string;
  reason_en?: string | null;
}

export interface ApproveWithdrawalRequestParams {
  tx_hash?: string;
  // 원화 출금: 송금 시각(비우면 지금)·메모
  sent_at?: string;
  memo?: string;
}

export interface KrwWithdrawalApproval {
  sent_at: string;
  memo: string;
}

export interface RejectWithdrawalRequestParams {
  note: string;
  note_en?: string | null;
}

export interface RejectPayoutRequestParams {
  note: string;
  note_en?: string | null;
}

// 원화 입금 승인 때 실제 받은 원화와 입금 시각 (USDT 입금은 비움)
export interface KrwApproval {
  received_krw: number;
  received_at?: string;
}

export const approveDepositRequest = async (
  requestId: string | number,
  krw?: KrwApproval,
): Promise<void> => {
  await api.post(`/v1/admin/wallets/deposits/${requestId}/approve`, krw);
};

export const rejectDepositRequest = async (
  requestId: string | number,
  params: RejectDepositRequestParams,
): Promise<void> => {
  await api.post(`/v1/admin/wallets/deposits/${requestId}/reject`, params);
};

export const approveWithdrawalRequest = async (
  requestId: string | number,
  params: ApproveWithdrawalRequestParams,
): Promise<void> => {
  await api.post(`/v1/admin/wallets/withdrawals/${requestId}/approve`, params);
};

export const rejectWithdrawalRequest = async (
  requestId: string | number,
  params: RejectWithdrawalRequestParams,
): Promise<void> => {
  await api.post(`/v1/admin/wallets/withdrawals/${requestId}/reject`, params);
};

/** FULL = 승인(전액), EXCLUDE_NEWS = 뉴스 거래 점검에 걸린 거래 수익 빼고 지급 */
export type PayoutApproveMode = 'FULL' | 'EXCLUDE_NEWS';

export const approvePayoutRequest = async (
  payoutId: string | number,
  params: { mode?: PayoutApproveMode; note?: string | null } = {},
): Promise<void> => {
  await api.post(`/v1/admin/payouts/${payoutId}/approve`, { mode: params.mode ?? 'FULL', note: params.note || null });
};

export const rejectPayoutRequest = async (
  payoutId: string | number,
  params: RejectPayoutRequestParams,
): Promise<void> => {
  await api.post(`/v1/admin/payouts/${payoutId}/reject`, params);
};
