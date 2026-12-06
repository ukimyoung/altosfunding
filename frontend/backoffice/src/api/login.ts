import api from './axios';
import { clearAccessToken, setAccessToken } from '@altosfunding/shared/auth/tokenStore';

export interface LoginRequest {
  email: string;
  password: string;
  recaptcha_token?: string;
}

export interface LoginResponse {
  access_token?: string;
  refresh_token?: string;
  token_type?: 'bearer' | string;
  user_id?: string;
  role?: string;
  is_new_user?: boolean;
  requires_2fa?: boolean;
  temp_token?: string;
}

export const login = async (payload: LoginRequest) => {
  const response = await api.post<LoginResponse>('/v1/auth/login', payload);
  const { access_token } = response.data;

  if (access_token) {
    setAccessToken(access_token);
  }

  return response.data;
};

export type TwoFactorLoginRequest = {
  temp_token: string;
  code: string;
};

export const loginTwoFactor = async (payload: TwoFactorLoginRequest) => {
  // 코드가 틀려 401이 와도 토큰 재발급·로그인 화면 이동 없이 오류를 그대로 받는다.
  const response = await api.post<LoginResponse>('/v1/auth/2fa/login', payload, {
    _retry: true,
  } as Parameters<typeof api.post>[2]);
  const { access_token } = response.data;

  if (access_token) {
    setAccessToken(access_token);
  }

  return response.data;
};

export const logout = async () => {
  try {
    const response = await api.post('/v1/auth/logout');
    return response.data;
  } finally {
    clearAccessToken();
  }
};
