import api from './axios';

// 시스템 > 권한 관리·관리자 계정·감사 로그 (Core /api/v1/admin/...)
// 내 권한(/admin/me/permissions)으로 메뉴·화면·버튼을 보이거나 숨긴다.

export interface MyPermissions {
  role: { id: string; code: string | null; name: string; is_system: boolean } | null;
  is_super: boolean;
  permissions: string[];
  /** shadow: 서버가 아직 권한으로 막지 않음(기록만), enforce: 막음 */
  mode: 'shadow' | 'enforce' | string;
  two_factor_enabled?: boolean;
  /** 서버 설정 ADMIN_2FA_REQUIRED. true인데 2FA를 안 켰으면 2FA 설정 화면만 쓸 수 있다 */
  two_factor_required?: boolean;
  reauth_required?: boolean;
  /** 재인증 방법: 2FA를 켠 관리자는 otp, 아니면 password */
  reauth_method?: 'otp' | 'password';
}

export interface CatalogPermission {
  key: string;
  action: string;
  sensitive: boolean;
}

export interface CatalogResource {
  key: string;
  section: string;
  label: string;
  menu_ids: string[];
  permissions: CatalogPermission[];
}

export interface PermissionCatalog {
  actions: { key: string; label: string }[];
  resources: CatalogResource[];
}

export interface PersonRef {
  id: string;
  email: string;
  name: string | null;
}

export interface AdminRole {
  id: string;
  code: string | null;
  name: string;
  description: string | null;
  is_system: boolean;
  is_active: boolean;
  version: number;
  admin_count: number;
  updated_at: string | null;
  updated_by: PersonRef | null;
  permissions?: string[];
}

export interface RoleHistoryItem {
  id: number;
  event: string;
  role_id: string | null;
  role_name: string | null;
  target_user: PersonRef | null;
  actor: PersonRef | null;
  added: string[] | null;
  removed: string[] | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  reason: string;
  created_at: string;
}

export interface PageResult<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface AdminAccount {
  user_id: string;
  uid: string | null;
  email: string;
  name: string | null;
  status: string;
  is_2fa_enabled: boolean;
  role: { id: string; code: string | null; name: string; is_system: boolean; is_active: boolean } | null;
  last_login_at: string | null;
  last_login_ip: string | null;
}

export interface AdminCandidate {
  user_id: string;
  uid: string | null;
  email: string;
  name: string | null;
}

export type AuditResult = 'ALLOWED' | 'DENIED' | 'WOULD_DENY' | 'ERROR';

export interface AuditLogItem {
  id: number;
  permission_key: string | null;
  method: string;
  path: string;
  target_type: string | null;
  target_id: string | null;
  result: AuditResult | string;
  status_code: number | null;
  mode: string;
  ip: string | null;
  user_agent: string | null;
  detail: Record<string, unknown> | null;
  created_at: string;
  actor: PersonRef | null;
  role_name: string | null;
}

export interface AuditLogParams {
  archived?: boolean;
  actor_id?: string;
  result?: string;
  permission?: string;
  keyword?: string;
  date_from?: string;
  date_to?: string;
  page?: number;
  size?: number;
}

const BASE = '/v1/admin';

export const getMyPermissions = async () => (await api.get<MyPermissions>(`${BASE}/me/permissions`)).data;

export const getPermissionCatalog = async () => (await api.get<PermissionCatalog>(`${BASE}/permissions`)).data;

export const listRoles = async () => (await api.get<AdminRole[]>(`${BASE}/roles`)).data;

export const getRole = async (id: string) => (await api.get<AdminRole>(`${BASE}/roles/${id}`)).data;

export const createRole = async (body: {
  name: string;
  description?: string | null;
  copy_from?: string | null;
  permissions?: string[];
  reason: string;
}) => (await api.post<AdminRole>(`${BASE}/roles`, body)).data;

export const updateRole = async (
  id: string,
  body: { name?: string; description?: string | null; is_active?: boolean; version?: number; reason: string },
) => (await api.patch<AdminRole>(`${BASE}/roles/${id}`, body)).data;

export const saveRolePermissions = async (id: string, body: { permissions: string[]; version: number; reason: string }) =>
  (await api.put<AdminRole & { added: string[]; removed: string[] }>(`${BASE}/roles/${id}/permissions`, body)).data;

export const deleteRole = async (id: string, reason: string) =>
  (await api.delete<{ ok: boolean }>(`${BASE}/roles/${id}`, { data: { reason } })).data;

export const listRoleHistory = async (params: { role_id?: string; user_id?: string; page?: number; size?: number }) => {
  const { role_id, user_id, ...rest } = params;
  const path = role_id ? `${BASE}/roles/${role_id}/history` : user_id ? `${BASE}/admins/${user_id}/history` : `${BASE}/role-history`;
  return (await api.get<PageResult<RoleHistoryItem>>(path, { params: { page: 1, size: 20, ...rest } })).data;
};

export const listAdmins = async (params: { keyword?: string; role_id?: string } = {}) =>
  (await api.get<AdminAccount[]>(`${BASE}/admins`, { params: { keyword: params.keyword || undefined, role_id: params.role_id || undefined } })).data;

export const searchAdminCandidates = async (keyword: string) =>
  (await api.get<AdminCandidate[]>(`${BASE}/admins/candidates`, { params: { keyword } })).data;

export const grantAdmin = async (body: { user_id: string; role_id: string; reason: string }) =>
  (await api.post<{ ok: boolean }>(`${BASE}/admins`, body)).data;

export const changeAdminRole = async (userId: string, body: { role_id: string; reason: string }) =>
  (await api.put<{ ok: boolean }>(`${BASE}/admins/${userId}/role`, body)).data;

export type AdminAccountAction = 'revoke' | 'reset-2fa' | 'logout';

export const runAdminAction = async (userId: string, action: AdminAccountAction, reason: string) =>
  (await api.post<{ ok: boolean }>(`${BASE}/admins/${userId}/${action}`, { reason })).data;

export const listAuditLogs = async (params: AuditLogParams = {}) =>
  (await api.get<PageResult<AuditLogItem>>(`${BASE}/audit-logs`, {
    params: {
      ...params,
      archived: params.archived || undefined,
      result: params.result || undefined,
      permission: params.permission || undefined,
      keyword: params.keyword || undefined,
      actor_id: params.actor_id || undefined,
      page: params.page ?? 1,
      size: params.size ?? 50,
    },
  })).data;

/** 역할 변경 이력 event → 화면 문구 */
export const HISTORY_EVENT_LABEL: Record<string, string> = {
  ROLE_CREATED: '역할 추가',
  ROLE_UPDATED: '역할 정보 수정',
  ROLE_PERMISSIONS: '권한 변경',
  ROLE_DELETED: '역할 삭제',
  ADMIN_GRANTED: '관리자 지정',
  ADMIN_ROLE_CHANGED: '역할 변경',
  ADMIN_REVOKED: '관리자 해제',
  ADMIN_2FA_RESET: '2FA 초기화',
  ADMIN_LOGOUT: '강제 로그아웃',
};

export const AUDIT_RESULT_LABEL: Record<string, string> = {
  ALLOWED: '허용',
  DENIED: '거부',
  WOULD_DENY: '권한 밖(기록만)',
  ERROR: '오류',
};

export const requestReauth = async (body: { code?: string; password?: string }) =>
  (await api.post<{ reauth_token: string; expires_at: string }>(`${BASE}/me/reauth`, body)).data;

export interface TwoFactorSetup {
  secret: string;
  qr_uri: string;
  backup_codes: string[];
}

export const setupTwoFactor = async () => (await api.post<TwoFactorSetup>('/v1/auth/2fa/setup')).data;

export const verifyTwoFactor = async (code: string) => (await api.post('/v1/auth/2fa/verify', { code })).data;
