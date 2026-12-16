import { markSessionStart } from './idleSession';

const GOOGLE_LOGIN_PATH = '/api/v1/auth/google/login';
const GOOGLE_AUTH_IN_PROGRESS_KEY = 'googleAuthInProgress';

// referralCode: 가입 화면에서 시작할 때 추천 링크(?ref=)의 코드. 새로 가입하는 경우에만 추천인으로 연결된다.
export function navigateToGoogleAuth(referralCode?: string) {
  const apiBaseUrl = import.meta.env.VITE_API_BASE_URL;

  if (!apiBaseUrl) {
    throw new Error('VITE_API_BASE_URL is not configured.');
  }

  const authUrl = new URL(GOOGLE_LOGIN_PATH, apiBaseUrl);

  authUrl.searchParams.set('prompt', 'select_account');
  authUrl.searchParams.set('state', `${window.location.origin}`);

  const ref = referralCode?.trim();
  if (ref) {
    authUrl.searchParams.set('ref', ref);
  }

  sessionStorage.setItem(GOOGLE_AUTH_IN_PROGRESS_KEY, 'true');
  // Google에서 돌아왔을 때 이전 세션의 기록(로그아웃·오래된 활동 시각) 때문에 바로 로그아웃되지 않게 한다.
  markSessionStart();
  window.location.assign(authUrl.toString());
}

export function consumeGoogleAuthInProgress() {
  const isInProgress = sessionStorage.getItem(GOOGLE_AUTH_IN_PROGRESS_KEY) === 'true';

  sessionStorage.removeItem(GOOGLE_AUTH_IN_PROGRESS_KEY);

  return isInProgress;
}

export function clearGoogleAuthInProgress() {
  sessionStorage.removeItem(GOOGLE_AUTH_IN_PROGRESS_KEY);
}
