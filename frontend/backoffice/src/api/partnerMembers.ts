import api from './axios';

// 트레이더 관리 > 제휴사 회원 — Core /api/v1/admin/partner-members
// 제휴사(10Power·xnsoft) 회원 조회 API에서 가져온 회원과 가져오기 실행·이력.

export type PartnerSite = '10power' | 'xnsoft';
export type PartnerStatus = 'active' | 'unconfirmed' | 'suspended' | 'deleted';
export type SyncMode = 'INCREMENTAL' | 'FULL';
export type SyncStatus = 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED';

export interface PartnerMember {
  member_id: string;
  site: PartnerSite;
  name: string;
  email: string | null;
  phone: string | null;
  sponsor_member_id: string | null;
  status: PartnerStatus;
  joined_at: string;
  membership_expires_on: string | null;
  membership_active: boolean;
  /** 제휴사가 준 membership_active 값 그대로 ('멤버십 상태' 열) */
  membership_active_partner: boolean;
  partner_updated_at: string;
  last_synced_at: string;
  user_id: string | null;
  user_uid: string | null;
  user_email: string | null;
  user_status: string | null;
  /** 활성화 시각. 사전 가입만 하고 아직 활성화하지 않았으면 null */
  activated_at: string | null;
  /** 사전 가입으로 계정을 만든 시각 (버튼 또는 자동) */
  pre_registered_at: string | null;
  /** 자동 사전가입(Worker)으로 만든 계정이면 true, '회원사전가입' 버튼이면 false */
  pre_registered_auto: boolean;
  /** Altos 추천인(member_relations)의 제휴사 Member ID·UID. 추천인이 없거나 제휴 회원이 아니면 null */
  linked_sponsor_member_id: string | null;
  linked_sponsor_uid: string | null;
  /** 계정이 있고 Altos 추천인이 제휴사 추천인과 다르면 true */
  sponsor_mismatch: boolean;
}

export interface PartnerMemberPage {
  items: PartnerMember[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface PartnerMemberSummary {
  total: number;
  status: Record<PartnerStatus, number>;
  linked: number;
  membership_active: number;
  no_email: number;
  /** linked 중 사전 가입만 하고 아직 활성화하지 않은 계정 */
  pending: number;
}

export interface SyncRun {
  id: number;
  mode: SyncMode;
  status: SyncStatus;
  requested_by: string | null;
  requested_by_email: string | null;
  since: string | null;
  as_of: string | null;
  pages: number;
  fetched: number;
  inserted: number;
  updated: number;
  unchanged: number;
  failed: number;
  deactivated: number;
  reactivated: number;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  /** 자동 사전가입 결과 (null = 실행 안 함: 스위치 꺼짐·가져오기 실패) */
  preregister_status: SyncStatus | null;
  preregister_created: number;
  preregister_skipped: number;
  preregister_failed: number;
  /** 끝났을 때 남은 대상 수 (오류 회원 포함, 다음 회차에 다시 시도) */
  preregister_remaining: number | null;
  preregister_started_at: string | null;
  preregister_finished_at: string | null;
}

export interface SyncRunDetail extends SyncRun {
  failures: { member_id: string; reason: string }[];
  /** 자동 사전가입에서 건너뛰거나 오류가 난 회원 */
  preregister_failures: { member_id: string; reason: string }[];
}

export interface SyncRunPage {
  items: SyncRun[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface SyncState {
  configured: boolean;
  mock: boolean;
  interval_minutes: number;
  running: SyncRun | null;
  last_succeeded: SyncRun | null;
  next_auto_at: string | null;
  /** 자동 사전가입 스위치 */
  auto_preregister_enabled: boolean;
}

export interface PartnerMemberParams {
  keyword?: string;
  site?: PartnerSite;
  status?: PartnerStatus;
  linked?: boolean;
  /** none=계정 없음, pending=사전 가입(활성화 전), activated=활성화 완료 */
  account?: 'none' | 'pending' | 'activated';
  membership?: 'active' | 'expired' | 'none';
  page?: number;
  size?: number;
}

const BASE = '/v1/admin/partner-members';

export const getPartnerMembers = async (params: PartnerMemberParams) =>
  (await api.get<PartnerMemberPage>(BASE, { params })).data;

export const getPartnerMemberSummary = async () =>
  (await api.get<PartnerMemberSummary>(`${BASE}/summary`)).data;

export const getSyncState = async () => (await api.get<SyncState>(`${BASE}/sync`)).data;

export const startSync = async (mode: SyncMode) => (await api.post<SyncRun>(`${BASE}/sync`, { mode })).data;

export const getSyncRuns = async (page: number, size = 20) =>
  (await api.get<SyncRunPage>(`${BASE}/sync-runs`, { params: { page, size } })).data;

export const getSyncRun = async (id: number) => (await api.get<SyncRunDetail>(`${BASE}/sync-runs/${id}`)).data;

export type PreRegisterSkipReason = 'already_exists' | 'no_email' | 'withdrawn' | 'not_found';

export interface PreRegisterResult {
  created: string[];
  /** 만들었지만 제휴사에서 삭제(deleted)된 회원이라 비활성으로 둔 계정 */
  created_inactive: string[];
  skipped: { member_id: string; reason: PreRegisterSkipReason }[];
  /** 추천인 연결 결과 (IB 등록은 하지 않음) */
  network: NetworkResult;
}

export type SponsorSkipReason = 'sponsor_not_found' | 'sponsor_no_account' | 'relation_cycle' | 'already_set';

export interface NetworkResult {
  sponsors_linked: number;
  /** 추천인을 연결하지 못한 사유별 건수 */
  sponsor_skipped: Partial<Record<SponsorSkipReason, number>>;
}

/** 회원사전가입: 고른 제휴 회원의 Altos 계정을 활성화 전 상태로 미리 만든다 (한 번에 최대 1,000명). */
export const preRegisterPartnerMembers = async (memberIds: string[]) =>
  (await api.post<PreRegisterResult>(`${BASE}/pre-register`, { member_ids: memberIds })).data;

/** 추천인 연결 다시 맞추기: 계정이 있는 모든 제휴 회원 (이미 추천인이 있으면 그대로, IB 등록 없음) */
export const resyncPartnerNetwork = async () => (await api.post<NetworkResult>(`${BASE}/network-resync`)).data;

// ── 자동 사전가입 (가져오기 성공 직후 Worker가 계정 없는 제휴 회원의 계정을 만든다) ──

export interface AutoPreRegister {
  enabled: boolean;
  /** 지금 자동 사전가입 대상 회원 수 (계정 없음 + 이메일 있음 + 탈퇴 이력 없음 + 제휴사 삭제 아님) */
  pending_count: number;
}

export interface AutoPreRegisterHistoryItem {
  id: number;
  old_enabled: boolean | null;
  new_enabled: boolean;
  reason: string | null;
  admin_email: string | null;
  changed_at: string;
}

export interface AutoPreRegisterHistoryPage {
  items: AutoPreRegisterHistoryItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export const getAutoPreRegister = async () => (await api.get<AutoPreRegister>(`${BASE}/auto-preregister`)).data;

export const updateAutoPreRegister = async (enabled: boolean, reason: string) =>
  (await api.put<AutoPreRegister>(`${BASE}/auto-preregister`, { enabled, reason })).data;

export const getAutoPreRegisterHistory = async (page: number, size = 20) =>
  (await api.get<AutoPreRegisterHistoryPage>(`${BASE}/auto-preregister/history`, { params: { page, size } })).data;
