import { useCallback, useEffect, useSyncExternalStore } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  getAnnouncement,
  getAnnouncementLatest,
  getAnnouncementCategories,
  getAnnouncements,
  type ListAnnouncementsParams,
} from '@/api/announcements';
import type { Locale } from '@/app/i18n/translations';

export const announcementsQueryKey = ['announcements'] as const;
export const announcementQueryKey = ['announcement'] as const;
export const announcementLatestQueryKey = ['announcement-latest'] as const;
export const announcementCategoriesQueryKey = ['announcement-categories'] as const;

export function useAnnouncementsQuery(params?: ListAnnouncementsParams, locale?: Locale) {
  return useQuery({
    queryKey: [...announcementsQueryKey, params, locale] as const,
    queryFn: () => getAnnouncements(params),
    retry: false,
  });
}

export function useAnnouncementQuery(id: number, locale?: Locale) {
  return useQuery({
    queryKey: [...announcementQueryKey, id, locale] as const,
    queryFn: () => getAnnouncement(id),
    enabled: Number.isFinite(id),
    retry: false,
  });
}

export function useAnnouncementCategoriesQuery(locale?: Locale) {
  return useQuery({
    queryKey: [...announcementCategoriesQueryKey, locale] as const,
    queryFn: getAnnouncementCategories,
    retry: false,
  });
}

// ── New 배지 ────────────────────────────────────────────────
// 메뉴 배지: 가장 최근 공지가 등록 후 48시간 안이고, 이 브라우저에서 공지사항을 연 뒤에 올라온 것이면 보인다.
// 목록의 글 New 표시: 등록 후 48시간 안이면 열어 봤는지와 상관없이 보인다.
// 시각 비교는 서버 시각 기준(회원 PC 시계가 틀려도 같게 나오도록 시계 차이를 보정).

const SEEN_STORAGE_KEY = 'af_announcements_seen_at';
const SEEN_EVENT = 'af-announcements-seen';

const readSeenAt = () => {
  try {
    return Number(window.localStorage.getItem(SEEN_STORAGE_KEY)) || 0;
  } catch {
    return 0;
  }
};

const subscribeSeenAt = (onChange: () => void) => {
  const onStorage = (event: StorageEvent) => {
    if (event.key === SEEN_STORAGE_KEY) onChange();
  };
  window.addEventListener(SEEN_EVENT, onChange);
  window.addEventListener('storage', onStorage);
  return () => {
    window.removeEventListener(SEEN_EVENT, onChange);
    window.removeEventListener('storage', onStorage);
  };
};

const parseTime = (value: string | null | undefined) => {
  const time = value ? Date.parse(value) : NaN;
  return Number.isFinite(time) ? time : null;
};

export function useAnnouncementLatestQuery() {
  return useQuery({
    queryKey: announcementLatestQueryKey,
    queryFn: async () => ({ ...(await getAnnouncementLatest()), fetched_at: Date.now() }),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

export function useAnnouncementNewBadge() {
  const { data } = useAnnouncementLatestQuery();
  const seenAt = useSyncExternalStore(subscribeSeenAt, readSeenAt, () => 0);

  const latestAt = parseTime(data?.latest_created_at);
  const serverTime = parseTime(data?.server_time);
  const clockOffset = data && serverTime !== null ? serverTime - data.fetched_at : 0;
  const windowMs = (data?.new_hours ?? 48) * 60 * 60 * 1000;
  const serverNow = () => Date.now() + clockOffset;

  const isNewAt = useCallback(
    (createdAt: string | null | undefined) => {
      const time = parseTime(createdAt);
      if (time === null || !data) return false;
      const age = Date.now() + clockOffset - time;
      return age >= 0 && age < windowMs;
    },
    [data, clockOffset, windowMs],
  );

  const hasUnseenNew =
    latestAt !== null && latestAt > seenAt && serverNow() - latestAt < windowMs;

  /** 공지사항 화면을 열면 지금까지 올라온 공지는 본 것으로 기록한다. */
  const markSeen = useCallback(() => {
    if (latestAt === null || latestAt <= readSeenAt()) return;
    try {
      window.localStorage.setItem(SEEN_STORAGE_KEY, String(latestAt));
    } catch {
      return;
    }
    window.dispatchEvent(new Event(SEEN_EVENT));
  }, [latestAt]);

  return { hasUnseenNew, isNewAt, markSeen };
}

/** 공지사항 목록·상세 화면에서 호출: 열어 보면 메뉴 New 배지가 사라진다. */
export function useMarkAnnouncementsSeen() {
  const { markSeen } = useAnnouncementNewBadge();
  useEffect(() => {
    markSeen();
  }, [markSeen]);
}
