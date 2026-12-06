// 시스템 > 권한 관리·관리자 계정·감사 로그 화면이 같이 쓰는 작은 UI 조각.
import { useState, type CSSProperties, type ReactNode } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useAppShell } from '../../../layouts/AppShell';

export function useRbacTheme() {
  const { dark } = useAppShell();
  const t = {
    dark,
    surface: dark ? '#0F1829' : '#ffffff',
    surface2: dark ? '#1A2035' : '#F4F5F7',
    surface3: dark ? '#232C44' : '#E8EAF0',
    border: dark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.09)',
    border2: dark ? 'rgba(255,255,255,0.14)' : 'rgba(0,0,0,0.14)',
    text: dark ? '#E8EAF0' : '#1A1A1A',
    textSec: dark ? '#8B8FA8' : '#4A4A58',
    textHint: dark ? '#5A6080' : '#A0A0AA',
    pageBg: dark ? '#0A0F1E' : '#F4F5F7',
    accent: '#7C6AF7',
    accentBg: dark ? 'rgba(124,106,247,0.14)' : 'rgba(124,106,247,0.08)',
    danger: '#DC2626',
    dangerBg: dark ? 'rgba(220,38,38,0.16)' : 'rgba(220,38,38,0.08)',
    warn: '#D97706',
    warnBg: dark ? 'rgba(217,119,6,0.16)' : 'rgba(217,119,6,0.08)',
    ok: '#16A34A',
    okBg: dark ? 'rgba(22,163,74,0.16)' : 'rgba(22,163,74,0.08)',
  };
  const card: CSSProperties = { background: t.surface, borderRadius: 14, border: `1px solid ${t.border}`, padding: '20px 24px' };
  const field: CSSProperties = {
    width: '100%', height: 38, padding: '0 12px', borderRadius: 8, border: `1px solid ${t.border2}`,
    background: t.surface2, color: t.text, fontSize: 13, boxSizing: 'border-box', outline: 'none', fontFamily: 'inherit',
  };
  const label: CSSProperties = { fontSize: 12, fontWeight: 500, color: t.textSec, marginBottom: 6 };
  const th: CSSProperties = { padding: '10px 12px', textAlign: 'left', fontSize: 11, fontWeight: 600, color: t.textSec, borderBottom: `1px solid ${t.border}`, whiteSpace: 'nowrap', background: t.surface };
  const td: CSSProperties = { padding: '11px 12px', fontSize: 12, color: t.text, borderBottom: `1px solid ${t.border}`, verticalAlign: 'top' };
  return { t, card, field, label, th, td };
}

export type RbacTheme = ReturnType<typeof useRbacTheme>['t'];

export function PageHeader({ title, description, actions }: { title: string; description: string; actions?: ReactNode }) {
  const { t } = useRbacTheme();
  return (
    <div style={{ marginBottom: 24, display: 'flex', alignItems: 'flex-end', gap: 16 }}>
      <div style={{ flex: 1 }}>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: t.text, margin: 0, marginBottom: 8 }}>{title}</h1>
        <p style={{ fontSize: 13, color: t.textSec, margin: 0, lineHeight: 1.6 }}>{description}</p>
      </div>
      {actions}
    </div>
  );
}

type Tone = 'accent' | 'danger' | 'warn' | 'ok' | 'muted';

export function Pill({ tone = 'muted', children, style }: { tone?: Tone; children: ReactNode; style?: CSSProperties }) {
  const { t } = useRbacTheme();
  const colors: Record<Tone, [string, string]> = {
    accent: [t.accentBg, t.accent],
    danger: [t.dangerBg, t.danger],
    warn: [t.warnBg, t.warn],
    ok: [t.okBg, t.ok],
    muted: [t.surface2, t.textSec],
  };
  const [bg, fg] = colors[tone];
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '2px 8px', borderRadius: 999, fontSize: 11, fontWeight: 600, background: bg, color: fg, whiteSpace: 'nowrap', ...style }}>
      {children}
    </span>
  );
}

export function Btn({
  children, onClick, kind = 'primary', disabled, title, small, style,
}: {
  children: ReactNode; onClick?: () => void; kind?: 'primary' | 'secondary' | 'danger' | 'ghost';
  disabled?: boolean; title?: string; small?: boolean; style?: CSSProperties;
}) {
  const { t } = useRbacTheme();
  const look: Record<string, CSSProperties> = {
    primary: { background: t.accent, color: '#fff', border: 'none' },
    secondary: { background: t.surface, color: t.text, border: `1px solid ${t.border2}` },
    danger: { background: t.surface, color: t.danger, border: `1px solid ${t.dangerBg}` },
    ghost: { background: 'transparent', color: t.textSec, border: 'none' },
  };
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={title}
      style={{
        height: small ? 30 : 36, padding: small ? '0 10px' : '0 16px', borderRadius: 8, fontSize: small ? 12 : 13, fontWeight: 600,
        display: 'inline-flex', alignItems: 'center', gap: 6, whiteSpace: 'nowrap', fontFamily: "'Noto Sans KR',sans-serif",
        cursor: disabled ? 'not-allowed' : 'pointer', opacity: disabled ? 0.5 : 1, ...look[kind], ...style,
      }}
    >
      {children}
    </button>
  );
}

export function Modal({ title, width = 460, onClose, children, footer }: { title: string; width?: number; onClose: () => void; children: ReactNode; footer: ReactNode }) {
  const { t } = useRbacTheme();
  return (
    <div onClick={onClose} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 }}>
      <div onClick={(e) => e.stopPropagation()} style={{ width, maxWidth: 'calc(100vw - 40px)', maxHeight: 'calc(100vh - 60px)', display: 'flex', flexDirection: 'column', background: t.surface, borderRadius: 12, border: `1px solid ${t.border}`, fontFamily: "'Noto Sans KR',sans-serif" }}>
        <div style={{ padding: '20px 24px 0', fontSize: 15, fontWeight: 600, color: t.text }}>{title}</div>
        <div style={{ padding: '16px 24px', overflowY: 'auto' }}>{children}</div>
        <div style={{ padding: '0 24px 20px', display: 'flex', gap: 8, justifyContent: 'flex-end' }}>{footer}</div>
      </div>
    </div>
  );
}

/** 사유를 받아 실행하는 확인 창. 사유는 이력·감사 로그에 남는다. */
export function ReasonModal({
  title, children, confirmLabel, danger, busy, onClose, onConfirm,
}: {
  title: string; children?: ReactNode; confirmLabel: string; danger?: boolean; busy?: boolean;
  onClose: () => void; onConfirm: (reason: string) => void;
}) {
  const { t, field, label } = useRbacTheme();
  const [reason, setReason] = useState('');
  return (
    <Modal
      title={title}
      onClose={() => !busy && onClose()}
      footer={
        <>
          <Btn kind="secondary" onClick={onClose} disabled={busy}>취소</Btn>
          <Btn kind={danger ? 'danger' : 'primary'} onClick={() => onConfirm(reason.trim())} disabled={busy || !reason.trim()}
            style={danger ? { background: t.danger, color: '#fff', border: 'none' } : undefined}>
            {busy ? '처리 중' : confirmLabel}
          </Btn>
        </>
      }
    >
      {children && <div style={{ fontSize: 13, color: t.textSec, lineHeight: 1.7, marginBottom: 16 }}>{children}</div>}
      <div style={label}>사유 <span style={{ color: t.danger }}>*</span></div>
      <textarea autoFocus value={reason} onChange={(e) => setReason(e.target.value)} rows={3} maxLength={500} placeholder="변경 사유를 입력하세요 (이력·감사 로그에 남습니다)"
        style={{ ...field, height: 'auto', padding: '8px 12px', resize: 'vertical' }} />
    </Modal>
  );
}

export function Pager({ page, pages, total, onPage }: { page: number; pages: number; total: number; onPage: (p: number) => void }) {
  const { t } = useRbacTheme();
  const btn = (disabled: boolean): CSSProperties => ({
    width: 30, height: 30, borderRadius: 8, border: `1px solid ${t.border2}`, background: t.surface, color: t.textSec,
    display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: disabled ? 'not-allowed' : 'pointer', opacity: disabled ? 0.4 : 1,
  });
  return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', paddingTop: 14, fontSize: 12, color: t.textSec }}>
      <span>총 {total.toLocaleString()}건</span>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <button type="button" style={btn(page <= 1)} disabled={page <= 1} onClick={() => onPage(page - 1)}><ChevronLeft size={14} /></button>
        <span style={{ minWidth: 60, textAlign: 'center' }}>{pages ? `${page} / ${pages}` : '-'}</span>
        <button type="button" style={btn(page >= pages)} disabled={page >= pages} onClick={() => onPage(page + 1)}><ChevronRight size={14} /></button>
      </div>
    </div>
  );
}

export function personLabel(p: { email: string; name: string | null } | null | undefined) {
  if (!p) return '시스템';
  return p.name ? `${p.name} (${p.email})` : p.email;
}
