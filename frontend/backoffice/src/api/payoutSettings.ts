import api from './axios';

export interface ProfitSplitSettings {
  trader_pct: number;
  company_pct: number;
}

export interface ProfitSplitHistoryItem {
  id: number;
  old_pct: number;
  new_pct: number;
  admin_email: string;
  changed_at: string;
}

export interface ListProfitSplitHistoryParams {
  page?: number;
  size?: number;
}

export interface ListProfitSplitHistoryResponse {
  items: ProfitSplitHistoryItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface UpdateProfitSplitSettingsRequest {
  trader_pct: number;
}

/** 펀디드 수익 출금 조건. min_payout_amount 0이면 제한 없음 */
export interface PayoutRules {
  min_payout_amount: number;
}

export const getProfitSplitSettings = async (): Promise<ProfitSplitSettings> => {
  const response = await api.get<ProfitSplitSettings>('/v1/admin/payout-settings/profit-split');
  return response.data;
};

export const listProfitSplitHistory = async (
  params: ListProfitSplitHistoryParams = {},
): Promise<ListProfitSplitHistoryResponse> => {
  const response = await api.get<ListProfitSplitHistoryResponse>(
    '/v1/admin/payout-settings/profit-split/history',
    {
      params,
    },
  );
  return response.data;
};

export const updateProfitSplitSettings = async (
  payload: UpdateProfitSplitSettingsRequest,
): Promise<ProfitSplitSettings> => {
  const response = await api.put<ProfitSplitSettings>(
    '/v1/admin/payout-settings/profit-split',
    payload,
  );
  return response.data;
};

export const getPayoutRules = async (): Promise<PayoutRules> => {
  const response = await api.get<PayoutRules>('/v1/admin/payout-settings/payout-rules');
  return response.data;
};

export const updatePayoutRules = async (payload: PayoutRules): Promise<PayoutRules> => {
  const response = await api.put<PayoutRules>('/v1/admin/payout-settings/payout-rules', payload);
  return response.data;
};
