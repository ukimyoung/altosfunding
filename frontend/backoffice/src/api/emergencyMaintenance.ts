// 운영 관리 > 긴급 점검: 회원 웹의 결제 진행하기(챌린지 구매)·입금·출금을 각각 멈추는 스위치.
// 꺼진 기능은 Core가 503 service_paused로 거절한다. 사유는 항상 필요하고,
// 다시 켤 때만 Core가 403 reauth_required를 돌려준다 → axios.ts가 재인증 창을 띄우고 다시 보낸다.
import api from './axios';

export type EmergencySwitchKey = 'purchase_enabled' | 'deposit_enabled' | 'withdraw_enabled';

export interface EmergencySettings {
  purchase_enabled: boolean;
  deposit_enabled: boolean;
  withdraw_enabled: boolean;
  message_ko: string;
  message_en: string;
  default_message_ko: string;
  default_message_en: string;
  updated_at: string | null;
  updated_by_email: string | null;
  last_reason: string | null;
}

export interface UpdateEmergencySettingsRequest {
  purchase_enabled: boolean;
  deposit_enabled: boolean;
  withdraw_enabled: boolean;
  message_ko: string | null;
  message_en: string | null;
  reason: string;
}

export interface EmergencyChange {
  field: EmergencySwitchKey | 'message_ko' | 'message_en';
  label: string;
  old: boolean | string | null;
  new: boolean | string | null;
}

export interface EmergencyHistoryItem {
  id: number;
  changes: EmergencyChange[];
  reason: string | null;
  admin_email: string | null;
  changed_at: string;
}

export interface EmergencyHistoryResponse {
  items: EmergencyHistoryItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export const getEmergencySettings = async (): Promise<EmergencySettings> => {
  const response = await api.get<EmergencySettings>('/v1/admin/emergency-maintenance');
  return response.data;
};

export const updateEmergencySettings = async (payload: UpdateEmergencySettingsRequest): Promise<EmergencySettings> => {
  const response = await api.put<EmergencySettings>('/v1/admin/emergency-maintenance', payload);
  return response.data;
};

export const listEmergencyHistory = async (
  params: { page?: number; size?: number } = {},
): Promise<EmergencyHistoryResponse> => {
  const response = await api.get<EmergencyHistoryResponse>('/v1/admin/emergency-maintenance/history', { params });
  return response.data;
};
