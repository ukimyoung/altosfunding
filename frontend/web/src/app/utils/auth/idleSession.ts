// 웹 미사용 시 자동 로그아웃 (2026-12-16 사용자 결정: 60분 미사용, 1분 전 경고).
// 마지막 활동 시각을 localStorage에 두어 같은 브라우저의 탭들이 함께 쓴다.
// 탭 A에서 작업 중이면 탭 B도 로그아웃되지 않고, 한 탭에서 로그아웃되면 다른 탭도 따라간다.

const LAST_ACTIVITY_KEY = 'altos.lastActivityAt';
const RETURN_TO_KEY = 'altos.idleReturnTo';
/** 로그아웃된 세션 표시. 다른 탭이 보고 함께 로그아웃한다. */
const ENDED = 'ended';

const minutesFromEnv = Number(import.meta.env.VITE_IDLE_LOGOUT_MINUTES);
/** 아무 동작이 없으면 로그아웃까지의 시간. 테스트용으로 VITE_IDLE_LOGOUT_MINUTES로 바꿀 수 있다. */
export const IDLE_TIMEOUT_MS = (Number.isFinite(minutesFromEnv) && minutesFromEnv > 0 ? minutesFromEnv : 60) * 60_000;
/** 로그아웃 이 시간 전에 경고 팝업을 띄운다. */
export const IDLE_WARNING_MS = Math.min(60_000, IDLE_TIMEOUT_MS / 2);

export type LastActivity = number | 'ended' | null;

export function readLastActivity(): LastActivity {
  try {
    const value = localStorage.getItem(LAST_ACTIVITY_KEY);
    if (value === null) return null;
    if (value === ENDED) return 'ended';
    const ts = Number(value);
    return Number.isFinite(ts) ? ts : null;
  } catch {
    return null;
  }
}

export function writeLastActivity(ts = Date.now()) {
  try {
    localStorage.setItem(LAST_ACTIVITY_KEY, String(ts));
  } catch {
    // 저장소를 못 쓰면 이 탭에서만 판단한다.
  }
}

/** 새로 로그인했을 때 부른다. 이전 세션의 오래된 활동 시각 때문에 바로 로그아웃되지 않게 한다. */
export function markSessionStart() {
  writeLastActivity(Date.now());
}

/** 로그아웃했을 때 부른다. 열린 다른 탭도 로그아웃한다. */
export function markSessionEnded() {
  try {
    localStorage.setItem(LAST_ACTIVITY_KEY, ENDED);
  } catch {
    // 무시
  }
}

/** 자동 로그아웃 직전 화면. 다시 로그인하면 이 화면으로 돌아간다. */
export function saveIdleReturnTo(path: string) {
  try {
    sessionStorage.setItem(RETURN_TO_KEY, path);
  } catch {
    // 무시
  }
}

export function consumeIdleReturnTo(): string | null {
  try {
    const path = sessionStorage.getItem(RETURN_TO_KEY);
    sessionStorage.removeItem(RETURN_TO_KEY);
    // 같은 사이트 안의 경로만 받는다.
    return path && path.startsWith('/') && !path.startsWith('//') ? path : null;
  } catch {
    return null;
  }
}

// Google 로그인은 /my-page?login_success=true로 돌아온다. 화면이 이 값을 주소에서 지우기 전에
// (모듈을 처음 불러올 때) 새 로그인으로 기록한다.
try {
  if (new URLSearchParams(window.location.search).get('login_success') === 'true') {
    markSessionStart();
  }
} catch {
  // 무시
}

let pauseCount = 0;

/** KYC 창처럼 우리 화면이 입력을 볼 수 없는 동안 자동 로그아웃을 멈춘다. 돌려준 함수로 해제한다. */
export function pauseIdleLogout(): () => void {
  pauseCount += 1;
  let released = false;
  return () => {
    if (!released) {
      released = true;
      pauseCount -= 1;
    }
  };
}

export function isIdleLogoutPaused() {
  return pauseCount > 0;
}
