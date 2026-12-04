import api from './axios';

// 대회 > 양방향 거래 검토 (Core /api/v1/admin/hedge-reviews)
// 대회 종료 판정에서 다른 챌린지 계좌와 반대 방향 짝 거래가 나온 합격 예정 계좌를 보류하고,
// 관리자가 사유를 적어 혐의 없음(합격 반영)·위반 확정(탈락)·소명 요청을 처리한다.

export type HedgeReviewStatus = 'OPEN' | 'INFO_REQUESTED' | 'CLEARED' | 'CONFIRMED';
export type HedgeReviewMode = 'SHADOW' | 'HOLD';

export interface HedgeReview {
  id: string;
  status: HedgeReviewStatus | string;
  mode: HedgeReviewMode | string;
  account_id: string;
  mt4_login: number | null;
  account_status: string;
  product_id: string | null;
  product_name: string | null;
  challenge_id: string | null;
  user_id: string | null;
  user_email: string | null;
  user_name: string | null;
  pairs_count: number;
  counterpart_accounts: number;
  same_user: boolean;
  same_ip: boolean;
  referral: boolean;
  created_at: string;
  deadline_at: string | null;
  overdue: boolean;
  info_requested_at: string | null;
  info_request_message: string | null;
  decided_at: string | null;
  decided_by: string | null;
  decision_reason: string | null;
  member_note: string | null;
}

export interface HedgeReviewPage {
  items: HedgeReview[];
  total: number;
  page: number;
  size: number;
  pages: number;
  counts: Record<HedgeReviewStatus, number>;
  overdue: number;
}

export interface HedgeEvaluationCheck {
  key: string;
  label: string;
  passed: boolean;
  detail?: string | null;
}

export interface HedgeEvaluation {
  result: string;
  equity: number | string;
  profit: number | string;
  profit_rate: number | string;
  period_start: string;
  period_end: string;
  evaluated_at: string;
  checks: HedgeEvaluationCheck[];
}

export interface HedgePair {
  mt4_order: number;
  symbol: string | null;
  volume: number | string | null;
  action: string;
  open_time: string | null;
  close_time: string | null;
  profit: number | string | null;
  counter_account_id: string;
  counter_mt4_login: number | null;
  counter_mt4_order: number;
  counter_action: string;
  counter_open_time: string | null;
  counter_close_time: string | null;
  counter_profit: number | string | null;
  open_diff_seconds: number | string;
  close_diff_seconds: number | string | null;
  close_match: boolean;
  pnl_match: boolean;
}

export interface HedgeCounterpart {
  account_id: string;
  mt4_login: number | null;
  account_status: string;
  challenge_id: string | null;
  user_id: string | null;
  user_email: string | null;
  user_name: string | null;
  same_user: boolean;
  same_ips: string[];
  referral: string | null;
  pairs_count: number;
  profit: number;
}

export interface HedgeTrade {
  mt4_order: number;
  symbol: string | null;
  volume: number | string | null;
  action: string;
  is_open: boolean;
  open_time: string | null;
  close_time: string | null;
  open_price: number | string | null;
  close_price: number | string | null;
  profit: number | string | null;
  commission: number | string | null;
  swap: number | string | null;
  // 짝으로 잡힌 상대 계좌 주문 (없으면 빈 배열)
  pairs: { mt4_login: number | null; mt4_order: number; open_diff_seconds: number | string }[];
}

export interface HedgeHistory {
  action: string;
  from_status: string | null;
  to_status: string | null;
  reason: string | null;
  admin_email: string | null;
  created_at: string;
}

export interface HedgeReviewDetail extends HedgeReview {
  capital: number | string | null;
  evaluation: HedgeEvaluation | null;
  pairs: HedgePair[];
  counterparts: HedgeCounterpart[];
  trades: HedgeTrade[];
  trades_limit: number;
  history: HedgeHistory[];
}

export interface ListHedgeReviewsParams {
  status?: string;
  q?: string;
  date_from?: string;
  date_to?: string;
  overdue?: boolean;
  sort?: 'newest' | 'oldest';
  page?: number;
  size?: number;
}

const BASE = '/v1/admin/hedge-reviews';

export const listHedgeReviews = async (params: ListHedgeReviewsParams = {}): Promise<HedgeReviewPage> => {
  const response = await api.get<HedgeReviewPage>(BASE, {
    params: { ...params, overdue: params.overdue || undefined, page: params.page ?? 1, size: params.size ?? 20 },
  });
  return response.data;
};

export const getHedgeReview = async (id: string): Promise<HedgeReviewDetail> => {
  const response = await api.get<HedgeReviewDetail>(`${BASE}/${id}`);
  return response.data;
};

export type HedgeReviewAction = 'clear' | 'confirm' | 'request-info' | 'reopen' | 'note';

export const runHedgeReviewAction = async (
  id: string,
  action: HedgeReviewAction,
  text: string,
): Promise<HedgeReviewDetail> => {
  if (action === 'note') {
    const response = await api.put<HedgeReviewDetail>(`${BASE}/${id}/note`, { note: text });
    return response.data;
  }
  const body = action === 'request-info' ? { message: text } : { reason: text };
  const response = await api.post<HedgeReviewDetail>(`${BASE}/${id}/${action}`, body);
  return response.data;
};
