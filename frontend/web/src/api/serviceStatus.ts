// 긴급 점검 상태 (백오피스 '운영 관리 > 긴급 점검', 2026-12-09).
// 꺼진 기능은 Core도 503 service_paused로 거절한다. 웹은 화면 진입·탭 복귀·버튼 클릭 때만 읽는다 (주기 확인 없음).
import api from './axios';

export type ServiceFeature = 'purchase' | 'deposit' | 'withdraw';

export interface ServiceStatus {
  purchase_enabled: boolean;
  deposit_enabled: boolean;
  withdraw_enabled: boolean;
  message_ko: string;
  message_en: string;
}

export const getServiceStatus = async (): Promise<ServiceStatus> => {
  const response = await api.get<ServiceStatus>('/v1/service-status');
  return response.data;
};
