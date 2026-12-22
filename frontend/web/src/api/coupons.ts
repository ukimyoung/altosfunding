import api from './axios';

export interface ValidateCouponRequest {
  coupon_code: string;
  /** 지금 신청하는 회차. 상품·가격은 서버가 이 회차로 정한다. */
  challenge_id: string;
  quantity: number;
}

export interface ValidateCouponResponse {
  valid: boolean;
  coupon_code: string;
  /** 0.1 = 10% */
  discount_rate: number;
  unit_price: number;
  quantity: number;
  total_price: number;
  discount_amount: number;
  final_amount: number;
}

export const validateCoupon = async (payload: ValidateCouponRequest) => {
  const response = await api.post<ValidateCouponResponse>('/v1/coupons/validate', payload);
  return response.data;
};
