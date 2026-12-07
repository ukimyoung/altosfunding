// 운영 관리 > 암호화폐 입출금 설정: 네트워크별 USDT 입금 주소와 출금 수수료.
// 입금 주소를 바꾸면 Core가 사유를 요구하고 403 reauth_required를 돌려준다 → axios.ts가 재인증 창을 띄우고 다시 보낸다.
import api from './axios';

export interface CryptoNetwork {
  name: string;
  desc: string;
  fee: number;
  is_active: boolean;
  deposit_address: string | null;
}

export interface UpdateCryptoNetworksRequest {
  networks: CryptoNetwork[];
  reason?: string | null;
}

export type CryptoNetworkChangeField = 'ADDED' | 'REMOVED' | 'DEPOSIT_ADDRESS' | 'FEE' | 'DESC' | 'ACTIVE';

export interface CryptoNetworkChange {
  network: string;
  field: CryptoNetworkChangeField;
  old: string | number | boolean | null;
  new: string | number | boolean | null;
}

export interface CryptoNetworksHistoryItem {
  id: number;
  changes: CryptoNetworkChange[];
  reason: string | null;
  admin_email: string | null;
  changed_at: string;
}

export interface CryptoNetworksHistoryResponse {
  items: CryptoNetworksHistoryItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export const listCryptoNetworks = async (): Promise<CryptoNetwork[]> => {
  const response = await api.get<CryptoNetwork[]>('/v1/admin/crypto-settings/networks');
  return response.data;
};

export const updateCryptoNetworks = async (
  payload: UpdateCryptoNetworksRequest,
): Promise<CryptoNetwork[]> => {
  const response = await api.put<CryptoNetwork[]>('/v1/admin/crypto-settings/networks', payload);
  return response.data;
};

export const listCryptoNetworksHistory = async (
  params: { page?: number; size?: number } = {},
): Promise<CryptoNetworksHistoryResponse> => {
  const response = await api.get<CryptoNetworksHistoryResponse>(
    '/v1/admin/crypto-settings/networks/history',
    { params },
  );
  return response.data;
};
