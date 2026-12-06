import type { AxiosError, InternalAxiosRequestConfig } from 'axios';
import { createApiClient } from '@altosfunding/shared/api/createApiClient';

// 관리자 화면은 한국 시간 기준으로 데이터를 보여주므로 타임존을 고정한다.
const APP_TIMEZONE = 'Asia/Seoul';

// Core는 이 헤더로 백오피스 요청을 구분한다 (관리자 로그인은 백오피스에서만, RBAC 4단계).
export const CLIENT_APP_HEADERS = { 'X-Client-App': 'backoffice' };

const api = createApiClient({
  getTimeZone: () => APP_TIMEZONE,
  headers: CLIENT_APP_HEADERS,
});

// ── 재인증(OTP 다시 입력) ─────────────────────────────────────────
// 역할·권한 변경, 관리자 지정·해제, 입출금·펀디드 출금 승인은 Core가 403 reauth_required를 돌려준다.
// 그러면 재인증 창(ReauthDialog)을 띄워 토큰을 받고 같은 요청을 다시 보낸다. 토큰은 만료(5분)까지 재사용한다.

let reauth: { token: string; expiresAt: number } | null = null;
let requester: (() => Promise<string | null>) | null = null;
let pending: Promise<string | null> | null = null;

export const setReauthToken = (token: string, expiresAt: string) => {
  reauth = { token, expiresAt: new Date(expiresAt).getTime() - 10_000 };
};

/** App에 붙은 재인증 창이 등록한다. 창에서 취소하면 null. */
export const setReauthRequester = (fn: (() => Promise<string | null>) | null) => {
  requester = fn;
};

const validReauth = () => (reauth && reauth.expiresAt > Date.now() ? reauth.token : null);

type ReauthConfig = InternalAxiosRequestConfig & { _reauthRetry?: boolean };

api.interceptors.request.use((config) => {
  const token = validReauth();
  if (token && !config.headers.has('X-Reauth-Token')) config.headers.set('X-Reauth-Token', token);
  return config;
});

api.interceptors.response.use(undefined, async (error: AxiosError<{ error_code?: string }>) => {
  const config = error.config as ReauthConfig | undefined;
  const code = error.response?.status === 403 ? error.response.data?.error_code : undefined;
  if (code === 'reauth_required' && config && !config._reauthRetry && requester) {
    reauth = null;
    pending ??= requester().finally(() => { pending = null; });
    const token = await pending;
    if (!token) return Promise.reject(error);
    config._reauthRetry = true;
    config.headers.set('X-Reauth-Token', token);
    return api(config);
  }
  if (code === 'admin_2fa_required' && typeof window !== 'undefined') {
    // 2FA 필수인데 아직 설정하지 않았다: App이 권한 정보를 다시 받아 2FA 설정 화면을 보여 준다.
    window.dispatchEvent(new Event('admin-2fa-required'));
  }
  return Promise.reject(error);
});

export default api;
