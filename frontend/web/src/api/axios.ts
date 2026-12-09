import { createApiClient } from '@altosfunding/shared/api/createApiClient';
import type { Locale } from '@/app/i18n/translations';

const isAuthPage = () => {
  const { pathname } = window.location;
  return pathname === '/login' || pathname.startsWith('/login/') || pathname.startsWith('/signup');
};

const getBrowserTimeZone = () => {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone;
  } catch {
    return undefined;
  }
};

const getCurrentLocale = (): Locale => {
  try {
    // 화면 언어: 주소의 ?lang= → 저장해 둔 언어(LocaleContext) → 영어
    const lang =
      new URLSearchParams(window.location.search).get('lang') ??
      window.localStorage.getItem('altos.locale');
    return lang === 'ko' ? 'ko' : 'en';
  } catch {
    return 'en';
  }
};

const api = createApiClient({
  getTimeZone: getBrowserTimeZone,
  getLocale: getCurrentLocale,
  isAuthPage,
});

// 긴급 점검(503 service_paused): 서버 메시지를 화면 언어로 바꾸고, 열린 화면이 버튼 상태를 다시 읽도록 알린다.
// 기존 화면들은 getApiErrorMessage로 data.message를 보여 주므로 이것만으로 언어에 맞는 안내가 나온다.
export const SERVICE_PAUSED_EVENT = 'altos:service-paused';

api.interceptors.response.use(undefined, (error) => {
  const body = error?.response?.data;
  if (body && typeof body === 'object' && body.error_code === 'service_paused') {
    const data = body.data ?? body.detail?.data;
    const message = getCurrentLocale() === 'ko' ? data?.message_ko : data?.message_en;
    if (typeof message === 'string' && message) {
      body.message = message;
      if (body.detail && typeof body.detail === 'object') body.detail.message = message;
    }
    window.dispatchEvent(new CustomEvent(SERVICE_PAUSED_EVENT));
  }
  return Promise.reject(error);
});

export default api;
