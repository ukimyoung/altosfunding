import { useEffect, useState } from 'react';
import { BellRing, RefreshCw } from 'lucide-react';

/**
 * 목록 화면 공통 새로고침 도구 (입출금 승인 관리·문의하기).
 * - RefreshButton: 필터 영역 끝의 '새로고침' 버튼 + 마지막 갱신 시각
 * - NewItemsBanner: 마지막으로 불러온 뒤 새 건이 생겼을 때 보이는 알림 띠
 */

type Theme = { text: string; textHint: string; border: string; surface2: string; accent: string };

export function RefreshButton({
  t,
  refreshing,
  onRefresh,
  lastLoadedAt,
}: {
  t: Theme;
  refreshing: boolean;
  onRefresh: () => void;
  /** 목록을 마지막으로 받은 시각 (react-query dataUpdatedAt, ms) */
  lastLoadedAt?: number;
}) {
  const label = lastLoadedAt
    ? new Date(lastLoadedAt).toLocaleTimeString('ko-KR', { hour12: false })
    : null;
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
      {label && <span style={{ fontSize: 12, color: t.textHint }}>마지막 갱신 {label}</span>}
      <button
        type="button"
        onClick={onRefresh}
        disabled={refreshing}
        title="목록 새로고침 (필터·페이지 유지)"
        style={{
          height: 36,
          display: 'flex',
          alignItems: 'center',
          gap: 6,
          padding: '0 14px',
          borderRadius: 8,
          border: `1px solid ${t.border}`,
          background: t.surface2,
          color: t.text,
          fontSize: 13,
          cursor: refreshing ? 'default' : 'pointer',
        }}
      >
        <RefreshCw size={15} className={refreshing ? 'animate-spin' : undefined} />
        새로고침
      </button>
    </div>
  );
}

export function NewItemsBanner({
  t,
  dark,
  message,
  refreshing,
  onRefresh,
}: {
  t: Theme;
  dark: boolean;
  message: string;
  refreshing: boolean;
  onRefresh: () => void;
}) {
  return (
    <div
      role="status"
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 10,
        padding: '12px 16px',
        marginBottom: 16,
        borderRadius: 12,
        background: dark ? 'rgba(124,106,247,0.16)' : '#EFEBFF',
        border: `1px solid ${dark ? 'rgba(124,106,247,0.4)' : '#D6CCFF'}`,
        color: t.text,
        fontSize: 13,
      }}
    >
      <BellRing size={16} color={t.accent} />
      <span style={{ flex: 1 }}>{message}</span>
      <button
        type="button"
        onClick={onRefresh}
        disabled={refreshing}
        style={{
          height: 30,
          padding: '0 14px',
          borderRadius: 8,
          border: 'none',
          background: t.accent,
          color: '#fff',
          fontSize: 12,
          fontWeight: 600,
          cursor: refreshing ? 'default' : 'pointer',
        }}
      >
        지금 새로고침
      </button>
    </div>
  );
}

/**
 * '새 건' 감지: 처음 받은 '가장 최근 시각'을 기준으로 두고, 주기 확인에서 더 새 시각이 오면 hasNew=true.
 * 새로고침 후 markSeen(그때의 최근 시각)으로 기준을 옮긴다.
 */
export function useNewItemsWatch(latest: string | null | undefined, loaded: boolean) {
  const [seen, setSeen] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    if (seen === undefined && loaded) setSeen(latest ?? null);
  }, [latest, loaded, seen]);
  const hasNew =
    !!latest &&
    seen !== undefined &&
    (seen === null || new Date(latest).getTime() > new Date(seen).getTime());
  return { hasNew, markSeen: (value: string | null | undefined) => setSeen(value ?? null) };
}
