import api from './axios';

export interface ChallengeOrder {
  id: string;
  uid: string;
  user_id: string;
  user_email: string;
  user_nickname: string;
  product_name: string;
  quantity: number;
  /** 가격(단가, USDT). 없으면 화면에서 total_price ÷ quantity로 계산 */
  unit_price?: number | null;
  total_price: number;
  coupon_code?: string | null;
  coupon_discount_amount?: number;
  issued_quantity: number;
  refunded_quantity: number;
  refunded_amount: number;
  payment_method: string;
  status: string;
  created_at: string;
}

export interface ChallengeOrderAccount {
  account_id: string;
  mt4_login: number | null;
  /** QUEUED: 발급 중 / DONE: 발급 완료 / FAILED: 발급 실패(자동 환불) */
  provision_status: string;
  status: string;
  provision_error: string | null;
  issued_at: string | null;
  /** 이 계좌의 결제 몫 (쿠폰 할인 뒤) */
  paid_amount: number;
  cancellable: boolean;
  /** 관리자가 주문을 취소한 기록 */
  cancel: { cancelled_at: string; reason: string | null; admin_name: string | null } | null;
}

export interface ChallengeOrderDetail extends ChallengeOrder {
  challenge_id: string;
  challenge_name: string | null;
  challenge_status: string | null;
  challenge_start_at: string | null;
  challenge_end_at: string | null;
  /** 주문을 취소할 수 없는 이유. 취소할 수 있으면 null */
  cancel_blocked: string | null;
  accounts: ChallengeOrderAccount[];
}

export type OrderCancelWalletKind = 'REFUND' | 'IB_COMMISSION' | 'COUPON_COMMISSION' | 'REFERRAL_REWARD';

export interface OrderCancelResult {
  order_id: string;
  status: string;
  quantity: number;
  refund_amount: number;
  /** REFUND는 구매 회원 환불, 나머지는 받은 회원 지갑에서 회수 */
  wallets: { uid: string; name: string | null; kind: OrderCancelWalletKind; amount: number; balance_after: number }[];
  referral_reward: 'REJECTED' | 'CLAWED_BACK' | null;
}

export interface ListChallengeOrdersParams {
  keyword?: string | null;
  product_type?: string | null;
  status?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  page?: number;
  size?: number;
}

export interface ListChallengeOrdersResponse {
  items: ChallengeOrder[];
  total?: number;
  page?: number;
  size?: number;
  pages?: number;
}

export interface ChallengeOrderSummary {
  total_orders: number;
  total_payment: number;
  this_month_completed: number;
  total_refunds: number;
}

export const listChallengeOrders = async (
  params: ListChallengeOrdersParams = {},
): Promise<ListChallengeOrdersResponse> => {
  const page = params.page ?? 1;
  const size = params.size ?? 20;
  const response = await api.get<ListChallengeOrdersResponse>('/v1/admin/challenges/orders', {
    params: { ...params, page, size },
  });
  return response.data;
};

export const getChallengeOrdersSummary = async (): Promise<ChallengeOrderSummary> => {
  const response = await api.get<ChallengeOrderSummary>('/v1/admin/challenges/orders/summary');
  return response.data;
};

const orderPath = (orderId: string) => `/v1/admin/challenges/orders/${encodeURIComponent(orderId)}`;

export const getChallengeOrder = async (orderId: string): Promise<ChallengeOrderDetail> =>
  (await api.get<ChallengeOrderDetail>(orderPath(orderId))).data;

/** 취소하면 바뀔 금액을 미리 계산한다. 실제로 바뀌는 것은 없다. */
export const previewOrderCancel = async (orderId: string, accountIds: string[]): Promise<OrderCancelResult> =>
  (await api.post<OrderCancelResult>(`${orderPath(orderId)}/cancel/preview`, { account_ids: accountIds })).data;

/** 대회 시작 전 주문 취소(환불). 재인증 창이 뜰 수 있다. */
export const cancelOrder = async (orderId: string, accountIds: string[], reason: string): Promise<OrderCancelResult> =>
  (await api.post<OrderCancelResult>(`${orderPath(orderId)}/cancel`, { account_ids: accountIds, reason })).data;
