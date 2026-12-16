import { useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { Clock } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import {
  getAccessToken,
  setAccessToken,
  subscribeAccessToken,
} from '@altosfunding/shared/auth/tokenStore';
import api from '@/api/axios';
import { logout } from '@/api/login';
import { useLocale } from '@/app/i18n/LocaleContext';
import {
  IDLE_TIMEOUT_MS,
  IDLE_WARNING_MS,
  isIdleLogoutPaused,
  markSessionStart,
  readLastActivity,
  saveIdleReturnTo,
  writeLastActivity,
} from '@/app/utils/auth/idleSession';

/** 활동 기록은 이 간격보다 자주 쓰지 않는다. */
const ACTIVITY_WRITE_MS = 5_000;
/** 사용 중인데 로그인 유지 토큰이 이만큼 오래되면 미리 갱신한다 (서버 유휴 만료 90분 전에). */
const KEEPALIVE_MS = 20 * 60_000;
/** 최근 이 시간 안에 활동이 있어야 '사용 중'으로 보고 미리 갱신한다. */
const RECENT_ACTIVITY_MS = 60_000;

const ACTIVITY_EVENTS: (keyof WindowEventMap)[] = [
  'mousemove',
  'mousedown',
  'keydown',
  'wheel',
  'touchstart',
  'scroll',
];

const isAuthPath = (pathname: string) =>
  pathname === '/login' || pathname.startsWith('/login/') || pathname.startsWith('/signup');

/**
 * 로그인한 회원이 일정 시간(60분) 아무 동작이 없으면 1분 전에 경고하고 자동으로 로그아웃한다.
 * 화면이 저절로 부르는 API(주기 조회)는 활동으로 보지 않고, 마우스·키보드·터치·스크롤만 본다.
 */
export function IdleLogoutManager() {
  const { T } = useLocale();
  const text = T.idleLogout;
  const queryClient = useQueryClient();
  const [isLoggedIn, setIsLoggedIn] = useState(() => Boolean(getAccessToken()));
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);
  const warningRef = useRef(false);
  const lastWriteRef = useRef(0);
  const tokenIssuedAtRef = useRef(Date.now());
  const refreshingRef = useRef(false);
  const loggingOutRef = useRef(false);

  const hadTokenRef = useRef(Boolean(getAccessToken()));

  useEffect(
    () =>
      subscribeAccessToken((token) => {
        if (token) {
          tokenIssuedAtRef.current = Date.now();
          const last = readLastActivity();
          // 기록이 없으면(이 기능 배포 전부터 로그인) 지금부터 센다.
          // 이 탭에서 처음 받은 토큰인데 '로그아웃됨' 기록이 남아 있으면, 서버 세션이 살아 있으므로
          // 그 뒤에 새로 로그인한 것이다. 이전 기록 때문에 바로 로그아웃하지 않고 새 세션으로 센다.
          if (last === null || (last === 'ended' && !hadTokenRef.current)) {
            markSessionStart();
          }
          hadTokenRef.current = true;
        }
        setIsLoggedIn(Boolean(token));
      }),
    [],
  );

  const keepAlive = useCallback(async () => {
    if (refreshingRef.current || !getAccessToken()) {
      return;
    }
    refreshingRef.current = true;
    try {
      const response = await api.post<{ access_token: string }>('/v1/auth/refresh', {});
      if (response.data?.access_token) {
        setAccessToken(response.data.access_token);
      }
    } catch {
      // 갱신이 실패하면 공통 처리(로그인 화면 이동)를 따른다.
    } finally {
      refreshingRef.current = false;
    }
  }, []);

  const signOut = useCallback(
    async (reason: 'idle' | 'manual') => {
      if (loggingOutRef.current) {
        return;
      }
      loggingOutRef.current = true;
      warningRef.current = false;
      setSecondsLeft(null);

      const { pathname, search } = window.location;
      if (reason === 'idle' && !isAuthPath(pathname)) {
        saveIdleReturnTo(`${pathname}${search}`);
      }
      try {
        // logout()이 서버 세션을 끊고 다른 탭에도 로그아웃을 알린다.
        await logout();
      } catch {
        // 서버 호출이 실패해도 화면은 로그아웃한다.
      }
      queryClient.clear();
      window.location.assign(reason === 'idle' ? '/login?reason=idle' : '/login');
    },
    [queryClient],
  );

  const check = useCallback(() => {
    if (!getAccessToken() || loggingOutRef.current) {
      return;
    }
    const now = Date.now();

    if (isIdleLogoutPaused()) {
      if (now - lastWriteRef.current >= ACTIVITY_WRITE_MS) {
        lastWriteRef.current = now;
        writeLastActivity(now);
      }
    }

    const last = readLastActivity();
    if (last === 'ended') {
      // 다른 탭에서 로그아웃했다.
      void signOut('manual');
      return;
    }
    if (last === null) {
      writeLastActivity(now);
      return;
    }

    const idle = now - last;
    if (idle >= IDLE_TIMEOUT_MS) {
      void signOut('idle');
      return;
    }

    if (idle >= IDLE_TIMEOUT_MS - IDLE_WARNING_MS) {
      warningRef.current = true;
      setSecondsLeft(Math.max(1, Math.ceil((IDLE_TIMEOUT_MS - idle) / 1000)));
    } else if (warningRef.current) {
      // 다른 탭에서 '계속 사용'을 눌렀거나 활동이 있었다.
      warningRef.current = false;
      setSecondsLeft(null);
    }

    if (idle < RECENT_ACTIVITY_MS && now - tokenIssuedAtRef.current >= KEEPALIVE_MS) {
      void keepAlive();
    }
  }, [keepAlive, signOut]);

  useEffect(() => {
    if (!isLoggedIn) {
      warningRef.current = false;
      setSecondsLeft(null);
      return;
    }

    const onActivity = () => {
      // 경고 팝업이 떠 있으면 '계속 사용'을 눌러야 이어진다.
      if (warningRef.current) {
        return;
      }
      const now = Date.now();
      if (now - lastWriteRef.current >= ACTIVITY_WRITE_MS) {
        lastWriteRef.current = now;
        writeLastActivity(now);
      }
    };
    const onVisible = () => {
      if (document.visibilityState === 'visible') {
        check();
      }
    };

    ACTIVITY_EVENTS.forEach((name) => window.addEventListener(name, onActivity, { passive: true, capture: true }));
    document.addEventListener('visibilitychange', onVisible);
    window.addEventListener('focus', check);
    check();
    const timer = window.setInterval(check, 1000);

    return () => {
      ACTIVITY_EVENTS.forEach((name) => window.removeEventListener(name, onActivity, { capture: true }));
      document.removeEventListener('visibilitychange', onVisible);
      window.removeEventListener('focus', check);
      window.clearInterval(timer);
    };
  }, [check, isLoggedIn]);

  const handleStay = () => {
    warningRef.current = false;
    setSecondsLeft(null);
    lastWriteRef.current = Date.now();
    writeLastActivity();
    void keepAlive();
  };

  const isOpen = isLoggedIn && secondsLeft !== null;

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="fixed inset-0 z-[100] bg-black/80 backdrop-blur-sm"
          />
          <motion.div
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="idle-logout-title"
            initial={{ opacity: 0, scale: 0.95, y: 20 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 20 }}
            transition={{ duration: 0.3, type: 'spring', damping: 25, stiffness: 300 }}
            className="fixed inset-0 z-[100] flex items-center justify-center p-4"
          >
            <div className="w-full max-w-md overflow-hidden rounded-2xl border border-amber-500/30 bg-[#0f0f17] shadow-2xl shadow-amber-500/20">
              <div className="flex items-center gap-3 border-b border-amber-500/20 bg-gradient-to-r from-amber-500/10 to-amber-600/10 px-8 py-6">
                <div className="flex h-12 w-12 items-center justify-center rounded-lg border border-amber-500/30 bg-amber-500/20">
                  <Clock size={24} className="text-amber-400" />
                </div>
                <h2 id="idle-logout-title" className="text-xl font-medium text-white">
                  {text.warningTitle}
                </h2>
              </div>
              <div className="p-8">
                <p className="mb-6 text-sm leading-relaxed text-gray-300">
                  {text.warningMessage.replace('{seconds}', String(secondsLeft))}
                </p>
                <div className="flex gap-3">
                  <button
                    type="button"
                    onClick={() => void signOut('manual')}
                    className="flex-1 rounded-lg border border-white/10 px-4 py-3 text-sm text-gray-300 transition-colors hover:bg-white/5"
                  >
                    {text.logout}
                  </button>
                  <button
                    type="button"
                    autoFocus
                    onClick={handleStay}
                    className="flex-1 rounded-lg bg-gradient-to-r from-amber-500 to-amber-600 px-4 py-3 text-sm font-medium text-black transition-opacity hover:opacity-90"
                  >
                    {text.stay}
                  </button>
                </div>
              </div>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
