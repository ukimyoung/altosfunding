import api from './axios';

/** COMPANY: 회사 발행(할인만) / PARTNER: 담당 파트너 발행(할인 + 파트너 커미션) */
export type CouponIssuer = 'COMPANY' | 'PARTNER';
export type AdminCouponStatus = 'ACTIVE' | 'INACTIVE' | 'EXPIRED' | 'EXHAUSTED';
export type CouponTier = 'STARTER' | 'PROFESSIONAL' | 'ELITE' | 'PRIME';

export interface AdminCoupon {
  id: number;
  code: string;
  name: string;
  issuer_type: CouponIssuer;
  partner_id: string | null;
  partner_email: string | null;
  partner_name: string | null;
  /** 0.1 = 10% */
  discount_rate: number;
  commission_rate: number;
  /** 빈 배열 = 전체 상품 */
  applicable_tiers: CouponTier[];
  max_uses: number;
  used_count: number;
  per_user_limit: number;
  /** 한국 날짜 YYYY-MM-DD (시작일 00:00 ~ 종료일 23:59) */
  valid_from: string;
  valid_until: string;
  is_active: boolean;
  note: string | null;
  status: AdminCouponStatus;
  created_at: string;
  updated_at: string;
}

export interface AdminCouponDetail extends AdminCoupon {
  /** 금액은 환불분을 뺀 값 */
  summary: {
    history_count: number;
    refunded_count: number;
    total_final_amount: number;
    total_discount_amount: number;
    total_commission_amount: number;
  };
}

export interface ListCouponsParams {
  /** 쿠폰 코드, 쿠폰명, 담당 파트너 이름·이메일 */
  keyword?: string;
  status?: AdminCouponStatus;
  page?: number;
  size?: number;
  partner_id?: string;
}

export interface ListCouponsResponse {
  items: AdminCoupon[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface CouponWriteRequest {
  name: string;
  issuer_type: CouponIssuer;
  partner_id: string | null;
  discount_rate: number;
  commission_rate: number | null;
  applicable_tiers: CouponTier[];
  max_uses: number;
  valid_from: string;
  valid_until: string;
  is_active: boolean;
  note: string | null;
}

export interface CreateCouponRequest extends CouponWriteRequest {
  code: string;
}
/** 보낸 값만 바뀐다. 쿠폰 코드는 바꿀 수 없다. */
export type UpdateCouponRequest = Partial<CouponWriteRequest>;

export interface CouponStats {
  total_coupons: number;
  active_coupons: number;
  total_usage_count: number;
  total_discount_amount: number;
}

/** PARTIAL_REFUND: 주문의 계좌 일부만 환불됨 (사용 횟수에는 포함) */
export type CouponUsageStatus = 'USED' | 'PARTIAL_REFUND' | 'REFUNDED';

export interface CouponUsage {
  id: number;
  user_id: string;
  user_email: string;
  user_name: string;
  order_id: string;
  product_name: string;
  quantity: number;
  original_amount: number;
  discount_rate: number;
  discount_amount: number;
  final_amount: number;
  commission_amount: number;
  clawed_back_amount: number;
  refunded_amount: number;
  status: CouponUsageStatus;
  used_at: string;
}

export interface ListCouponUsagesParams {
  keyword?: string;
  status?: 'USED' | 'REFUNDED';
  page?: number;
  size?: number;
}

export interface ListCouponUsagesResponse {
  coupon_id: number;
  coupon_code: string;
  items: CouponUsage[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export async function listCoupons(params: ListCouponsParams = {}): Promise<ListCouponsResponse> {
  const response = await api.get<ListCouponsResponse>('/v1/admin/coupons', { params });
  return response.data;
}

export async function getCoupon(couponId: number): Promise<AdminCouponDetail> {
  const response = await api.get<AdminCouponDetail>(`/v1/admin/coupons/${couponId}`);
  return response.data;
}

export async function createCoupon(payload: CreateCouponRequest): Promise<AdminCoupon> {
  const response = await api.post<AdminCoupon>('/v1/admin/coupons', payload);
  return response.data;
}

export async function updateCoupon(couponId: number, payload: UpdateCouponRequest): Promise<AdminCoupon> {
  const response = await api.patch<AdminCoupon>(`/v1/admin/coupons/${couponId}`, payload);
  return response.data;
}

export async function deleteCoupon(couponId: number): Promise<void> {
  await api.delete(`/v1/admin/coupons/${couponId}`);
}

export async function getCouponStats(): Promise<CouponStats> {
  const response = await api.get<CouponStats>('/v1/admin/coupons/stats');
  return response.data;
}

export async function listCouponUsages(
  couponId: number,
  params: ListCouponUsagesParams = {},
): Promise<ListCouponUsagesResponse> {
  const response = await api.get<ListCouponUsagesResponse>(`/v1/admin/coupons/${couponId}/usages`, {
    params: { ...params, page: params.page ?? 1, size: params.size ?? 10 },
  });
  return response.data;
}
