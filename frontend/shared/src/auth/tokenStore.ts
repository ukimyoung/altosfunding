// access token은 XSS 노출을 줄이기 위해 메모리에만 둔다.
// 새로고침하면 사라지고, 다음 API 호출의 401 응답에서 refresh token 쿠키로 다시 발급받는다.
let accessToken: string | null = null;

type Listener = (token: string | null) => void;
const listeners = new Set<Listener>();

const notify = () => {
  listeners.forEach((listener) => listener(accessToken));
};

export const setAccessToken = (token: string | null) => {
  accessToken = token;
  notify();
};

export const getAccessToken = () => accessToken;

export const clearAccessToken = () => {
  accessToken = null;
  notify();
};

/** access token이 바뀔 때(로그인·재발급·로그아웃) 알림을 받는다. 해제 함수를 돌려준다. */
export const subscribeAccessToken = (listener: Listener) => {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
};
