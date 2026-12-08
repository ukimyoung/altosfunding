import type { PopupDisplayState, PopupLanguage } from '../types/marketingPopup';

const KST_OFFSET_MS = 9 * 60 * 60 * 1000;

/** ISO 시각 → <input type="datetime-local"> 값 (한국 시간, YYYY-MM-DDTHH:mm). */
export function isoToKstInput(iso: string | null | undefined): string {
  if (!iso) return '';
  const time = new Date(iso).getTime();
  if (Number.isNaN(time)) return '';
  return new Date(time + KST_OFFSET_MS).toISOString().slice(0, 16);
}

/** <input type="datetime-local"> 값(한국 시간) → ISO 8601 (+09:00). 비어 있으면 null. */
export function kstInputToIso(value: string): string | null {
  const v = value.trim();
  if (!v) return null;
  return `${v.length === 16 ? `${v}:00` : v}+09:00`;
}

/** ISO 시각 → "2026-12-08 21:00" (한국 시간). */
export function formatKst(iso: string | null | undefined): string {
  return isoToKstInput(iso).replace('T', ' ');
}

export const POPUP_LANGUAGE_LABEL: Record<PopupLanguage, string> = {
  all: '전체',
  en: '영어',
  ko: '한국어',
};

export const POPUP_STATE_LABEL: Record<PopupDisplayState, string> = {
  active: '게시중',
  scheduled: '게시 예정',
  expired: '기간 종료',
  draft: '종료',
};
