// 운영 관리 > 입출금 반려 사유 관리 (2026-12-09)
// 입출금 상세 팝업의 '반려 사유 선택' 목록. 한국어·영어를 함께 저장하고, 회원에게는 회원 언어로 보인다.
// '직접 입력'은 목록에 없고 팝업이 항상 맨 끝에 붙인다.
import api from './axios';

export type RejectReasonAppliesTo = 'ALL' | 'DEPOSIT' | 'WITHDRAWAL';

export interface RejectReasonItem {
  id: string;
  ko: string;
  en: string;
  applies_to: RejectReasonAppliesTo;
  enabled: boolean;
}

export interface RejectReasonsSettings {
  items: RejectReasonItem[];
  updated_at: string | null;
  updated_by_email: string | null;
  last_reason: string | null;
}

export interface UpdateRejectReasonsRequest {
  items: Array<Omit<RejectReasonItem, 'id'> & { id?: string }>;
  reason: string;
}

export interface RejectReasonHistoryItem {
  id: number;
  changes: string[];
  reason: string | null;
  admin_email: string | null;
  changed_at: string;
}

export interface RejectReasonHistoryResponse {
  items: RejectReasonHistoryItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export const getRejectReasons = async (): Promise<RejectReasonsSettings> => {
  const response = await api.get<RejectReasonsSettings>('/v1/admin/reject-reasons');
  return response.data;
};

export const updateRejectReasons = async (payload: UpdateRejectReasonsRequest): Promise<RejectReasonsSettings> => {
  const response = await api.put<RejectReasonsSettings>('/v1/admin/reject-reasons', payload);
  return response.data;
};

export const listRejectReasonHistory = async (
  params: { page?: number; size?: number } = {},
): Promise<RejectReasonHistoryResponse> => {
  const response = await api.get<RejectReasonHistoryResponse>('/v1/admin/reject-reasons/history', { params });
  return response.data;
};

/** 반려 팝업용: 사용 중인 사유만. direction IN=입금, OUT=출금·펀디드 수익 출금 */
export const getWalletRejectReasonOptions = async (direction?: 'IN' | 'OUT'): Promise<RejectReasonItem[]> => {
  const response = await api.get<{ items: RejectReasonItem[] }>('/v1/admin/wallets/reject-reasons', {
    params: direction ? { direction } : {},
  });
  return response.data.items;
};
