// 뉴스 발표 일정 화면 공통 (테마·모달·버튼·시각 표시)
import { useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { X } from 'lucide-react';

export const theme = (dark: boolean) => ({
  surface: dark ? '#0F1829' : '#ffffff',
  surface2: dark ? '#1A2035' : '#F4F5F7',
  border: dark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.09)',
  border2: dark ? 'rgba(255,255,255,0.14)' : 'rgba(0,0,0,0.14)',
  text: dark ? '#E8EAF0' : '#1A1A1A',
  textSec: dark ? '#8B8FA8' : '#4A4A58',
  textHint: dark ? '#5A6080' : '#A0A0AA',
  pageBg: dark ? '#0A0F1E' : '#F4F5F7',
  accent: '#7C6AF7',
  accentBg: dark ? 'rgba(124,106,247,0.16)' : '#F0EEFE',
  danger: '#DC2626',
  dangerBg: dark ? 'rgba(220,38,38,0.14)' : '#FEF2F2',
  success: dark ? '#34D399' : '#047857',
  successBg: dark ? 'rgba(16,185,129,0.14)' : '#ECFDF5',
  warnBg: dark ? 'rgba(245,158,11,0.12)' : '#FFFBEB',
  warnText: dark ? '#FBBF24' : '#B45309',
});
export type Theme = ReturnType<typeof theme>;

export type ToastState = { message: string; type: 'success' | 'warning' } | null;

export function Modal({ t, title, width = 480, onClose, children, footer }: {
  t: Theme;
  title: ReactNode;
  width?: number;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div
      onClick={onClose}
      style={{
        position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', display: 'flex',
        alignItems: 'center', justifyContent: 'center', zIndex: 1000,
      }}
    >
      <div
        onClick={(event) => event.stopPropagation()}
        style={{
          background: t.surface, borderRadius: 12, width, maxWidth: 'calc(100vw - 32px)',
          maxHeight: 'calc(100vh - 48px)', overflowY: 'auto', padding: 24, border: `1px solid ${t.border}`,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 20 }}>
          <div style={{ fontSize: 15, fontWeight: 600, color: t.text }}>{title}</div>
          <button type="button" onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', color: t.textSec, padding: 4 }}>
            <X size={18} />
          </button>
        </div>
        {children}
        {footer && <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 24 }}>{footer}</div>}
      </div>
    </div>
  );
}

export const buttonStyle = (t: Theme, kind: 'primary' | 'ghost' | 'outline' | 'danger', disabled = false, small = false): CSSProperties => ({
  height: small ? 28 : 34,
  padding: small ? '0 10px' : '0 16px',
  borderRadius: 8,
  border: kind === 'outline' ? `1px solid ${t.border2}` : 'none',
  background: kind === 'primary' ? t.accent : kind === 'danger' ? t.danger : kind === 'ghost' ? t.surface2 : 'transparent',
  color: kind === 'primary' || kind === 'danger' ? '#fff' : t.textSec,
  fontSize: 12,
  fontWeight: kind === 'primary' || kind === 'danger' ? 600 : 500,
  cursor: disabled ? 'not-allowed' : 'pointer',
  opacity: disabled ? 0.6 : 1,
  display: 'inline-flex',
  alignItems: 'center',
  gap: 5,
  whiteSpace: 'nowrap',
});

export const inputStyle = (t: Theme): CSSProperties => ({
  width: '100%', height: 34, padding: '0 10px', borderRadius: 8, border: `1px solid ${t.border}`, background: t.surface2,
  color: t.text, fontSize: 13, boxSizing: 'border-box',
});

export const thStyle = (t: Theme): CSSProperties => ({
  textAlign: 'left', padding: '8px 10px', fontSize: 11, fontWeight: 600, color: t.textHint, whiteSpace: 'nowrap',
});

export const tdStyle = (t: Theme): CSSProperties => ({
  padding: '9px 10px', borderBottom: `1px solid ${t.border}`, fontSize: 12, color: t.textSec, verticalAlign: 'middle',
});

export const cardStyle = (t: Theme): CSSProperties => ({
  background: t.surface, borderRadius: 14, border: `1px solid ${t.border}`, padding: '20px 24px',
});

export function Pill({ children, color, bg }: { children: ReactNode; color: string; bg: string }) {
  return (
    <span
      style={{
        display: 'inline-flex', alignItems: 'center', height: 20, padding: '0 8px', borderRadius: 10,
        fontSize: 11, fontWeight: 600, color, background: bg, whiteSpace: 'nowrap',
      }}
    >
      {children}
    </span>
  );
}

export function Label({ t, children, required }: { t: Theme; children: ReactNode; required?: boolean }) {
  return (
    <div style={{ fontSize: 12, fontWeight: 500, color: t.textSec, marginBottom: 6 }}>
      {children} {required && <span style={{ color: t.danger }}>*</span>}
    </div>
  );
}

export function ReasonField({ t, value, onChange, placeholder }: {
  t: Theme;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}) {
  return (
    <>
      <Label t={t} required>변경 사유</Label>
      <textarea
        value={value}
        onChange={(event) => onChange(event.target.value)}
        maxLength={500}
        rows={3}
        placeholder={placeholder}
        style={{
          width: '100%', padding: '8px 12px', borderRadius: 8, border: `1px solid ${t.border}`, background: t.surface2,
          color: t.text, fontSize: 13, resize: 'none', boxSizing: 'border-box',
        }}
      />
    </>
  );
}

/** 사유 하나만 받는 확인 창 */
export function ReasonModal({ t, title, description, confirmLabel, saving, danger, onClose, onConfirm }: {
  t: Theme;
  title: string;
  description: ReactNode;
  confirmLabel: string;
  saving: boolean;
  danger?: boolean;
  onClose: () => void;
  onConfirm: (reason: string) => void;
}) {
  const [reason, setReason] = useState('');
  const disabled = saving || !reason.trim();
  return (
    <Modal
      t={t}
      title={title}
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} style={buttonStyle(t, 'ghost')}>취소</button>
          <button type="button" disabled={disabled} onClick={() => onConfirm(reason.trim())} style={buttonStyle(t, danger ? 'danger' : 'primary', disabled)}>
            {saving ? '처리 중' : confirmLabel}
          </button>
        </>
      }
    >
      <div style={{ fontSize: 13, color: t.textSec, lineHeight: 1.7, marginBottom: 16 }}>{description}</div>
      <ReasonField t={t} value={reason} onChange={setReason} />
    </Modal>
  );
}

export function Pager({ t, page, pages, onChange }: { t: Theme; page: number; pages: number; onChange: (page: number) => void }) {
  if (pages <= 1) return null;
  return (
    <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: 8, marginTop: 14 }}>
      <button type="button" disabled={page <= 1} onClick={() => onChange(page - 1)} style={buttonStyle(t, 'outline', page <= 1, true)}>이전</button>
      <span style={{ fontSize: 12, color: t.textSec }}>{page} / {pages}</span>
      <button type="button" disabled={page >= pages} onClick={() => onChange(page + 1)} style={buttonStyle(t, 'outline', page >= pages, true)}>다음</button>
    </div>
  );
}

export function EmptyRow({ t, colSpan, children }: { t: Theme; colSpan: number; children: ReactNode }) {
  return (
    <tr>
      <td colSpan={colSpan} style={{ padding: 28, textAlign: 'center', fontSize: 13, color: t.textHint }}>{children}</td>
    </tr>
  );
}

const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];

/** 'YYYY-MM-DD' → '12/13(일)' */
export const shortDate = (value: string) => {
  const [y, m, d] = value.split('-').map(Number);
  const day = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
  return `${m}/${d}(${WEEKDAYS[day]})`;
};

/** ISO → 'MM-DD(요일) HH:mm' (KST) */
export const kstShort = (value: string | null | undefined) => {
  if (!value) return '-';
  const date = new Date(value);
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Seoul', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', weekday: 'short', hour12: false,
  }).formatToParts(date);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? '';
  const weekday = WEEKDAYS[['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].indexOf(get('weekday'))] ?? '';
  return `${get('month')}-${get('day')}(${weekday}) ${get('hour') === '24' ? '00' : get('hour')}:${get('minute')}`;
};

/** ISO → 'HH:mm' (뉴욕) — Forex Factory 화면과 대조용 */
export const newYorkTime = (value: string) =>
  new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(value));

/** ISO → datetime-local 입력값 (KST) */
export const isoToKstLocal = (value: string) => {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  }).formatToParts(new Date(value));
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? '';
  return `${get('year')}-${get('month')}-${get('day')}T${get('hour') === '24' ? '00' : get('hour')}:${get('minute')}`;
};

export const minutes = (seconds: number) => (seconds % 60 === 0 ? `${seconds / 60}분` : `${seconds}초`);

export const SCOPE_LABEL: Record<string, string> = {
  USD: '미국 달러', EUR: '유로', GBP: '영국 파운드', CAD: '캐나다 달러', AUD: '호주 달러', NZD: '뉴질랜드 달러', CHF: '스위스 프랑', OIL: '원유',
};

export const CATEGORY_LABEL: Record<string, string> = {
  RATE: '금리', EMPLOYMENT: '고용', INFLATION: '물가', GDP: 'GDP', INVENTORY: '재고', OTHER: '기타',
};
