import api from './axios';
import type { ApiRequestConfig } from '@altosfunding/shared/api/createApiClient';
import type { KycStatus } from './kyc';

type AuthRequestConfig = ApiRequestConfig;

export interface MeResponse {
  id?: string;
  uid?: string;
  user_id?: string;
  email?: string;
  role?: string;
  is_active?: boolean;
  auth_provider?: string;
  first_name?: string;
  last_name?: string;
  country?: string;
  city?: string;
  state_province?: string;
  address_line1?: string;
  address_line2?: string;
  zip_code?: string;
  phone?: string;
  avatar_url?: string;
  registration_date?: string;
  created_at?: string;
  email_verified?: boolean;
  kyc_status?: KycStatus;
  is_2fa_enabled?: boolean;
  can_change_password?: boolean;
  account_count?: number;
  ticket_count?: number;
  referrer_code?: string;
  referral_code?: string;
  agreed_to_terms?: boolean;
  subscribed_newsletter?: boolean;
  grade?: string;
  total_referrals?: number;
  is_email_enabled?: boolean;
  /** 회원 언어 (알림 메일 언어) */
  locale?: 'en' | 'ko';
  /** 제휴사(10Power·xnsoft) 회원 계정이면 true. 이메일 변경은 제휴 회원만 가능. */
  is_partner_member?: boolean;
  /** 제휴사 Member ID (일반 계정은 null) */
  partner_member_id?: string | null;
  [key: string]: unknown;
}

export type UpdateProfileRequest = {
  first_name: string;
  last_name: string;
  // 국가를 고르지 않으면 보내지 않아 기존 값을 유지한다.
  country?: string;
  city: string;
  state_province: string;
  address_line1: string;
  address_line2: string;
  zip_code: string;
  phone: string;
  // 현재 프로필 수정 화면에서는 avatar_url을 수정하지 않음.
  // avatar_url: string;
  referrer_code?: string;
};

export type UpdatePasswordRequest = {
  old_password: string;
  new_password: string;
};

export type TwoFactorSetupResponse = {
  secret: string;
  qr_uri: string;
  [key: string]: unknown;
};

export type TwoFactorVerifyRequest = {
  code: string;
};

export type TwoFactorDisableRequest = {
  code: string;
};

export type TwoFactorBackupCodesRegenerateRequest = {
  code: string;
};

export type TwoFactorBackupCodesRegenerateResponse =
  | string[]
  | {
      backup_codes?: string[];
      codes?: string[];
      [key: string]: unknown;
    };

export type UpdateWithdrawEmailRequest = {
  enabled: boolean;
};

export type UpdateWithdrawEmailResponse = {
  ok?: boolean;
  is_email_enabled?: boolean;
  [key: string]: unknown;
};

export type LoginHistoryItem = {
  id: number;
  ip_address: string | null;
  user_agent: string | null;
  created_at: string;
};

export type LoginHistoryResponse = {
  items: LoginHistoryItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
};

export type WithdrawAccountResponse = {
  ok?: boolean;
  [key: string]: unknown;
};

export const getMe = async (config?: AuthRequestConfig) => {
  const response = await api.get<MeResponse>('/v1/auth/me', config);
  return response.data;
};

export const updateProfile = async (payload: UpdateProfileRequest) => {
  const response = await api.put<MeResponse>('/v1/auth/profile', payload);
  return response.data;
};

// 회원 언어 저장. 로그인한 상태에서 웹 언어를 바꾸면 알림 메일(입출금 승인, KYC 결과 등)도 그 언어로 받는다.
export const updateLocale = async (locale: 'en' | 'ko') => {
  await api.put('/v1/auth/account/locale', { locale }, { skipAuthRedirect: true } as AuthRequestConfig);
};

// 회원 탈퇴 조건 확인 결과. blockers가 하나라도 있으면 탈퇴 불가, warnings는 안내만.
export type WithdrawCheckItem = {
  code: string;
  count: number;
  amount?: number | null;
  limit?: number | null;
};

export type WithdrawVerifyMethod = '2FA' | 'PASSWORD' | 'EMAIL_CODE';

export type WithdrawCheckResponse = {
  can_withdraw: boolean;
  blockers: WithdrawCheckItem[];
  warnings: WithdrawCheckItem[];
  balance: number;
  forfeit_limit: number;
  // 잔액이 0보다 크고 forfeit_limit 이하 → '잔액 포기 동의'가 있어야 탈퇴된다.
  forfeit_required: boolean;
  verify_method: WithdrawVerifyMethod;
};

export type WithdrawAccountRequest = {
  password?: string;
  // 2FA 코드(또는 백업 코드) 또는 이메일 인증코드
  code?: string;
  forfeit_balance?: boolean;
};

export const getWithdrawCheck = async () => {
  const response = await api.get<WithdrawCheckResponse>('/v1/auth/account/withdraw/check');
  return response.data;
};

// 비밀번호가 없는 계정(Google 가입·2FA 꺼짐)의 탈퇴 인증코드를 본인 이메일로 보낸다.
export const sendWithdrawCode = async () => {
  const response = await api.post<{ ok: boolean; expiry_minutes: number }>('/v1/auth/account/withdraw/send-code');
  return response.data;
};

export const withdrawAccount = async (payload: WithdrawAccountRequest) => {
  const response = await api.post<WithdrawAccountResponse>('/v1/auth/account/withdraw', payload);

  return response.data;
};

export const updatePassword = async (payload: UpdatePasswordRequest) => {
  const response = await api.put('/v1/auth/password', payload);
  return response.data;
};

export const setupTwoFactor = async () => {
  const response = await api.post<TwoFactorSetupResponse>('/v1/auth/2fa/setup');
  return response.data;
};

export const verifyTwoFactor = async (payload: TwoFactorVerifyRequest) => {
  const response = await api.post('/v1/auth/2fa/verify', payload);
  return response.data;
};

export const disableTwoFactor = async (payload: TwoFactorDisableRequest) => {
  const response = await api.post('/v1/auth/2fa/disable', payload);
  return response.data;
};

export const regenerateTwoFactorBackupCodes = async (
  payload: TwoFactorBackupCodesRegenerateRequest,
) => {
  const response = await api.post<TwoFactorBackupCodesRegenerateResponse>(
    '/v1/auth/2fa/backup-codes/regenerate',
    payload,
  );
  return response.data;
};

export const updateWithdrawEmail = async (payload: UpdateWithdrawEmailRequest) => {
  const response = await api.patch<UpdateWithdrawEmailResponse>(
    '/v1/auth/security/withdraw-email',
    payload,
  );
  return response.data;
};

export const getLoginHistory = async () => {
  const response = await api.get<LoginHistoryResponse>('/v1/auth/login-history');
  return response.data;
};

// 이메일 변경 (제휴사 회원만). 새 이메일로 인증코드를 받고, 코드를 확인하면 바뀐다.
export const sendEmailChangeCode = async (newEmail: string) => {
  const response = await api.post<{ ok?: boolean; expiry_minutes?: number }>(
    '/v1/auth/email/change/send-code',
    { new_email: newEmail },
  );
  return response.data;
};

export const changeEmail = async (payload: { new_email: string; code: string }) => {
  const response = await api.post<MeResponse>('/v1/auth/email/change', payload);
  return response.data;
};
