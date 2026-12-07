import api from './axios';

// 재무/정산 > 제휴 프로그램(IB) · 운영 관리 > 마케팅 비율 관리 — Core /api/v1/admin/affiliate

export type IbStatus = 'ACTIVE' | 'INACTIVE' | 'BANNED';

export interface UserBrief {
  user_id: string;
  uid: string;
  name: string | null;
  email: string;
  /** 파트너 메뉴(제휴사 범위): 이메일 대신 제휴사 Member ID */
  partner_member_id?: string | null;
  /** 파트너 메뉴: 범위 밖 회원(다른 제휴사·일반 회원)이라 가림 */
  masked?: boolean;
}

export interface IbPartner extends UserBrief {
  /** 파트너 메뉴에서는 보내지 않음 */
  phone?: string | null;
  level: number;
  status: IbStatus;
  registered_at: string;
  upline: UserBrief | null;
  downline_ibs: UserBrief[];
  downline_ib_count: number;
  downline_count: number;
  commission_total: number;
}

export interface IbPartnerList {
  items: IbPartner[];
  total: number;
  page: number;
  size: number;
  summary: { total: number; active: number; inactive: number; banned: number };
}

export interface IbCandidate extends UserBrief {
  is_ib: boolean;
  upline: UserBrief | null;
}

export interface NetworkNode extends UserBrief {
  /** 제휴사 회원 Member ID (일반 회원은 null) */
  partner_member_id: string | null;
  /** 파트너 메뉴에서 범위 밖 회원 (이름·UID·이메일 없음) */
  masked?: boolean;
  depth: number;
  is_ib: boolean;
  level: number | null;
  ib_status: IbStatus | null;
  member_status: string;
  commission_total: number;
  children: NetworkNode[];
}

export interface NetworkResponse {
  root: NetworkNode;
  total: number;
  active: number;
  truncated: boolean;
}

export interface LevelRateSet {
  id: number;
  version: number;
  effective_from: string;
  reason: string | null;
  actor_name: string | null;
  created_at: string;
  rates?: { level: number; rate: number }[];
}

export interface LevelRatesOverview {
  current: LevelRateSet | null;
  scheduled: LevelRateSet[];
  history: LevelRateSet[];
  marketing_rate: number | null;
}

export interface MarketingVersion {
  id: number;
  version: number;
  rate: number;
  effective_from: string;
  reason: string;
  actor_name: string | null;
  created_at: string;
}

export interface MarketingOverview {
  current: MarketingVersion | null;
  scheduled: MarketingVersion[];
  history: MarketingVersion[];
}

export interface CommissionItem {
  id: number;
  created_at: string;
  order_id: string;
  product_name: string | null;
  base_amount: number;
  buyer: UserBrief | null;
  ib: UserBrief | null;
  depth: number;
  level: number | null;
  level_rate: number | null;
  prev_max_rate: number;
  applied_rate: number;
  amount: number;
  clawed_back_amount: number;
  net_amount: number;
  status: 'CREDITED' | 'PARTIAL_CLAWBACK' | 'CLAWED_BACK';
}

export interface CommissionList {
  items: CommissionItem[];
  total: number;
  page: number;
  size: number;
  summary: { paid: number; clawed_back: number; net: number };
}

export interface CommissionFlowLine {
  depth: number;
  member: UserBrief | null;
  is_ib: boolean;
  level: number | null;
  ib_status: IbStatus | null;
  member_status: string;
  level_rate: number | null;
  prev_max_rate: number;
  applied_rate: number;
  amount: number;
  clawed_back_amount: number;
  result: 'PAID' | 'ZERO' | 'SKIPPED_NOT_IB' | 'SKIPPED_INACTIVE';
}

export interface CommissionFlow {
  id: number;
  order_id: string;
  product_name: string | null;
  created_at: string;
  buyer: UserBrief | null;
  base_amount: number;
  marketing_rate: number;
  budget: number;
  paid_amount: number;
  retained_amount: number;
  refunded_base: number;
  clawed_back_amount: number;
  lines?: CommissionFlowLine[];
}

const BASE = '/v1/admin/affiliate';

// site가 있으면 제휴 프로그램(파트너) > 파트너(site) > IB 파트너 관리 — 그 제휴사 회원만 (Core /admin/partner-ib/{site})
const partnersBase = (site?: PartnerSite) => (site ? `/v1/admin/partner-ib/${site}` : BASE);

export const listPartners = async (params: { keyword?: string; status?: IbStatus; page?: number; size?: number }, site?: PartnerSite) =>
  (await api.get<IbPartnerList>(`${partnersBase(site)}/partners`, { params })).data;

export const searchCandidates = async (keyword: string, site?: PartnerSite) =>
  (await api.get<{ items: IbCandidate[] }>(`${partnersBase(site)}/partners/candidates`, { params: { keyword } })).data.items;

export const addPartner = async (body: { user_id: string; level: number; status: IbStatus }, site?: PartnerSite) =>
  (await api.post<IbPartner>(`${partnersBase(site)}/partners`, body)).data;

export const updatePartner = async (userId: string, body: { level?: number; status?: IbStatus; reason?: string }, site?: PartnerSite) =>
  (await api.patch<IbPartner>(`${partnersBase(site)}/partners/${userId}`, body)).data;

export const getNetwork = async (params: { user_id?: string; keyword?: string }) =>
  (await api.get<NetworkResponse>(`${BASE}/network`, { params })).data;

/** 조직도 재배치 '이동 대상 멤버' 검색: 전체 회원(탈퇴 제외), IB 먼저 */
export const searchNetworkMembers = async (keyword?: string) =>
  (await api.get<{ items: PartnerNetworkMember[] }>(`${BASE}/network/members`, { params: { keyword: keyword || undefined } })).data.items;

export const relocate = async (body: { member_id: string; new_parent_id: string; reason: string }) =>
  (await api.post<IbPartner | { ok: boolean; user_id: string }>(`${BASE}/network/relocate`, body)).data;

// 제휴 프로그램(파트너) > 파트너(10power)·파트너(xnsoft) > 네트워크 및 조직도 관리 — 그 제휴사 회원만
export type PartnerSite = '10power' | 'xnsoft';

export interface PartnerNetworkMember extends UserBrief {
  partner_member_id?: string | null;
  is_ib: boolean;
  /** IB가 아니면 null */
  level: number | null;
  status: IbStatus | null;
}

const PARTNER_BASE = '/v1/admin/partner-network';

export const getPartnerNetwork = async (site: PartnerSite, params: { user_id?: string; keyword?: string }) =>
  (await api.get<Omit<NetworkResponse, 'root'> & { root: NetworkNode | null }>(`${PARTNER_BASE}/${site}/network`, { params })).data;

/** purpose: 'member' = 이동 대상(그 제휴사 회원 전체), 'upline' = 새 Upline(그 제휴사 IB만) */
export const searchPartnerMembers = async (site: PartnerSite, purpose: 'member' | 'upline', keyword?: string) =>
  (await api.get<{ items: PartnerNetworkMember[] }>(`${PARTNER_BASE}/${site}/members`, { params: { for: purpose, keyword: keyword || undefined } })).data.items;

export const relocatePartner = async (site: PartnerSite, body: { member_id: string; new_parent_id: string; reason: string }) =>
  (await api.post<{ ok: boolean }>(`${PARTNER_BASE}/${site}/relocate`, body)).data;

export const getLevelRates = async () => (await api.get<LevelRatesOverview>(`${BASE}/level-rates`)).data;

export const saveLevelRates = async (body: { rates: { level: number; rate: number }[]; effective_from?: string; reason?: string }) =>
  (await api.put<LevelRatesOverview>(`${BASE}/level-rates`, body)).data;

export const getMarketingPolicy = async () => (await api.get<MarketingOverview>(`${BASE}/marketing-policy`)).data;

export const createMarketingPolicy = async (body: { rate: number; effective_from?: string; reason: string }) =>
  (await api.post<MarketingOverview>(`${BASE}/marketing-policy`, body)).data;

export const listCommissions = async (params: { keyword?: string; start_date?: string; end_date?: string; page?: number; size?: number }) =>
  (await api.get<CommissionList>(`${BASE}/commissions`, { params })).data;

export const listCommissionFlows = async (params: { keyword?: string; page?: number; size?: number }) =>
  (await api.get<{ items: CommissionFlow[]; total: number }>(`${BASE}/commission-flows`, { params })).data;

export const getCommissionFlow = async (orderId: string) =>
  (await api.get<CommissionFlow>(`${BASE}/commission-flows/${encodeURIComponent(orderId)}`)).data;

const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null;

export const apiErrorMessage = (error: unknown, fallback: string) => {
  const data = isRecord(error) && isRecord(error.response) && isRecord(error.response.data) ? error.response.data : null;
  if (typeof data?.message === 'string') return data.message;
  return fallback;
};

/** ISO 시각 → 'YYYY-MM-DD HH:mm' (KST) */
export const formatKst = (value: string | null | undefined, withSeconds = false) => {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', ...(withSeconds ? { second: '2-digit' } : {}), hour12: false,
  }).formatToParts(date);
  const get = (type: string) => parts.find(part => part.type === type)?.value ?? '';
  return `${get('year')}-${get('month')}-${get('day')} ${get('hour') === '24' ? '00' : get('hour')}:${get('minute')}${withSeconds ? `:${get('second')}` : ''}`;
};

/** datetime-local 값(KST로 입력) → ISO */
export const kstLocalToIso = (value: string) => (value ? new Date(`${value}:00+09:00`).toISOString() : undefined);

export const usd = (value: number | null | undefined) =>
  `$${(value ?? 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const pct = (value: number | null | undefined) => `${Number((value ?? 0).toFixed(4))}%`;
