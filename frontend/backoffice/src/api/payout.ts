import api from './axios';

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

export type AdminPayoutSummaryParams = Pick<ListAdminPayoutsParams, 'keyword' | 'start_date' | 'end_date'>;

export interface AdminPayoutSummary {
  total_count: number;
  pending_count: number;
  processing_count: number;
  executed_count: number;
  executed_amount: number;
  company_amount: number;
  rejected_count: number;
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
