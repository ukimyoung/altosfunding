// 운영 관리 > 긴급 점검 (2026-12-09 사용자 결정)
// 큰 장애 때 회원 웹의 '결제 진행하기'(챌린지 구매)·'입금'·'출금'을 각각 멈춘다.
// - 꺼진 기능은 웹 버튼이 비활성화되고, Core도 신청을 거절한다 (USDT·원화 모두).
// - 이미 접수된 신청의 승인·반려, 회원의 대기 신청 취소, 결제된 계좌 발급, 펀디드 수익 출금 신청은 그대로 동작한다.
// - 바꿀 때마다 사유가 필요하다. 차단은 사유만으로 바로, 재개(다시 켜기)는 Core가 재인증(OTP/비밀번호)을 요구한다.
import { useEffect, useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { AlertTriangle, ArrowDownToLine, ArrowUpFromLine, CreditCard, History, X } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { useAppShell } from '../../layouts/AppShell';
import { Toast } from '../../components/shared/Toast';
import { apiErrorMessage, formatKst } from '../../../api/affiliate';
import type { EmergencyChange, EmergencySettings, EmergencySwitchKey } from '../../../api/emergencyMaintenance';
import {
  useEmergencyHistoryQuery,
  useEmergencySettingsQuery,
  useUpdateEmergencySettingsMutation,
} from '../../queries/emergencyMaintenance';
import { useCan } from '../../queries/permissions';

type ToastType = 'success' | 'warning';

const HISTORY_SIZE = 10;
const MESSAGE_MAX = 300;

const theme = (dark: boolean) => ({
  surface: dark ? '#0F1829' : '#ffffff',
  surface2: dark ? '#1A2035' : '#F4F5F7',
  border: dark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.09)',
  border2: dark ? 'rgba(255,255,255,0.14)' : 'rgba(0,0,0,0.14)',
  text: dark ? '#E8EAF0' : '#1A1A1A',
  textSec: dark ? '#8B8FA8' : '#4A4A58',
  textHint: dark ? '#5A6080' : '#A0A0AA',
  pageBg: dark ? '#0A0F1E' : '#F4F5F7',
  accent: '#7C6AF7',
  warnBg: dark ? 'rgba(245,158,11,0.12)' : '#FFFBEB',
  warnText: dark ? '#FBBF24' : '#B45309',
  danger: '#DC2626',
  dangerBg: dark ? 'rgba(220,38,38,0.14)' : '#FEF2F2',
  dangerBorder: dark ? 'rgba(220,38,38,0.45)' : '#FECACA',
  ok: '#16A34A',
  okBg: dark ? 'rgba(22,163,74,0.14)' : '#F0FDF4',
});
type Theme = ReturnType<typeof theme>;

interface SwitchInfo {
  key: EmergencySwitchKey;
  label: string;
  icon: LucideIcon;
  where: string;
  blocks: string;
}

const SWITCHES: SwitchInfo[] = [
  {
    key: 'purchase_enabled',
    label: '결제 진행하기',
    icon: CreditCard,
    where: "My Page > 새 챌린지 시작 > '결제 진행하기' 버튼",
    blocks: '챌린지 티켓 구매',
  },
  {
    key: 'deposit_enabled',
    label: '입금',
    icon: ArrowDownToLine,
    where: "My Page > 내 프로필 > 내 자산 > '입금' 버튼",
    blocks: 'USDT 입금 신청, 원화(KRW) 입금 신청',
  },
  {
    key: 'withdraw_enabled',
    label: '출금',
    icon: ArrowUpFromLine,
    where: "My Page > 내 프로필 > 내 자산 > '출금' 버튼",
    blocks: 'USDT 출금 신청, 원화(KRW) 출금 신청',
  },
];

const fmtValue = (value: EmergencyChange['old']) => {
  if (typeof value === 'boolean') return value ? '정상' : '차단';
  return value ? `"${value}"` : '-';
};

const changeText = (c: EmergencyChange) => `${c.label}: ${fmtValue(c.old)} → ${fmtValue(c.new)}`;

function Modal({ t, title, width = 480, onClose, children, footer }: {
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
          <button
            type="button"
            onClick={onClose}
            style={{ background: 'none', border: 'none', cursor: 'pointer', color: t.textSec, padding: 4 }}
          >
            <X size={18} />
          </button>
        </div>
        {children}
        {footer && <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 24 }}>{footer}</div>}
      </div>
    </div>
  );
}

const buttonStyle = (
  t: Theme,
  kind: 'primary' | 'ghost' | 'outline' | 'danger' | 'ok',
  disabled = false,
): CSSProperties => ({
  height: 34,
  padding: '0 16px',
  borderRadius: 8,
  border: kind === 'outline' ? `1px solid ${t.border2}` : 'none',
  background:
    kind === 'primary' ? t.accent
      : kind === 'danger' ? t.danger
        : kind === 'ok' ? t.ok
          : kind === 'ghost' ? t.surface2 : 'transparent',
  color: kind === 'ghost' || kind === 'outline' ? t.textSec : '#fff',
  fontSize: 12,
  fontWeight: kind === 'ghost' || kind === 'outline' ? 500 : 600,
  cursor: disabled ? 'not-allowed' : 'pointer',
  opacity: disabled ? 0.6 : 1,
  display: 'inline-flex',
  alignItems: 'center',
  gap: 5,
  whiteSpace: 'nowrap',
});

interface PendingChange {
  kind: 'pause' | 'resume' | 'message';
  title: string;
  summary: string[];
  next: Pick<EmergencySettings, EmergencySwitchKey> & { message_ko: string | null; message_en: string | null };
}

function ConfirmModal({ t, change, saving, onClose, onConfirm }: {
  t: Theme;
  change: PendingChange;
  saving: boolean;
  onClose: () => void;
  onConfirm: (reason: string) => void;
}) {
  const [reason, setReason] = useState('');
  const disabled = saving || !reason.trim();
  const kindButton = change.kind === 'pause' ? 'danger' : change.kind === 'resume' ? 'ok' : 'primary';
  const confirmLabel = change.kind === 'pause' ? '차단하기' : change.kind === 'resume' ? '재개하기' : '저장';

  return (
    <Modal
      t={t}
      title={change.title}
      width={520}
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} style={buttonStyle(t, 'ghost')}>취소</button>
          <button
            type="button"
            disabled={disabled}
            onClick={() => onConfirm(reason.trim())}
            style={buttonStyle(t, kindButton, disabled)}
          >
            {saving ? '저장 중' : confirmLabel}
          </button>
        </>
      }
    >
      {change.kind !== 'message' && (
        <div
          style={{
            display: 'flex', gap: 8, padding: '10px 12px', borderRadius: 8, marginBottom: 16, fontSize: 12, lineHeight: 1.6,
            background: change.kind === 'pause' ? t.dangerBg : t.warnBg,
            color: change.kind === 'pause' ? t.danger : t.warnText,
          }}
        >
          <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <div>
            {change.kind === 'pause'
              ? '저장하는 즉시 서버가 새 신청을 거절합니다. 회원 화면의 버튼은 화면에 들어오거나 버튼을 누를 때 비활성화됩니다.'
              : '저장하는 즉시 회원이 다시 신청할 수 있습니다. 장애가 해결됐는지 확인한 뒤 재개해 주세요.'}
          </div>
        </div>
      )}
      <div style={{ fontSize: 13, color: t.text, lineHeight: 1.8, marginBottom: 16 }}>
        {change.summary.map((line) => (
          <div key={line}>{line}</div>
        ))}
      </div>
      <div style={{ fontSize: 12, fontWeight: 500, color: t.textSec, marginBottom: 6 }}>
        변경 사유 <span style={{ color: t.danger }}>*</span>
      </div>
      <textarea
        value={reason}
        onChange={(event) => setReason(event.target.value)}
        maxLength={500}
        rows={3}
        autoFocus
        placeholder={change.kind === 'pause' ? '예: MT4 서버 장애로 계좌 발급 불가' : change.kind === 'resume' ? '예: 장애 복구 확인' : '예: 재개 예정 시각 안내'}
        style={{
          width: '100%', padding: '8px 12px', borderRadius: 8, border: `1px solid ${t.border}`, background: t.surface2,
          color: t.text, fontSize: 13, resize: 'none', boxSizing: 'border-box',
        }}
      />
      {change.kind === 'resume' && (
        <div style={{ fontSize: 11, color: t.textHint, marginTop: 6 }}>
          재개할 때는 OTP(또는 비밀번호)를 한 번 더 확인합니다.
        </div>
      )}
    </Modal>
  );
}

function HistoryModal({ t, onClose }: { t: Theme; onClose: () => void }) {
  const [page, setPage] = useState(1);
  const query = useEmergencyHistoryQuery(page, HISTORY_SIZE);
  const items = query.data?.items ?? [];
  const pages = Math.max(1, query.data?.pages ?? 1);
  const cell: CSSProperties = {
    padding: '10px 10px', fontSize: 12, color: t.textSec, verticalAlign: 'top', borderBottom: `1px solid ${t.border}`,
  };

  return (
    <Modal t={t} title="긴급 점검 변경 이력" width={860} onClose={onClose}>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ background: t.surface2 }}>
            {['일시 (KST)', '처리자', '변경 내용', '사유'].map((h) => (
              <th key={h} style={{ textAlign: 'left', padding: '8px 10px', fontSize: 11, fontWeight: 600, color: t.textHint }}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td style={{ ...cell, whiteSpace: 'nowrap', fontFamily: "'DM Mono', monospace" }}>{formatKst(item.changed_at)}</td>
              <td style={{ ...cell, whiteSpace: 'nowrap' }}>{item.admin_email ?? '-'}</td>
              <td style={{ ...cell, color: t.text }}>
                {item.changes.map((c) => (
                  <div
                    key={c.field}
                    style={{
                      marginBottom: 3, wordBreak: 'break-all',
                      fontWeight: typeof c.new === 'boolean' ? 600 : 400,
                      color: c.new === false ? t.danger : c.new === true ? t.ok : t.text,
                    }}
                  >
                    {changeText(c)}
                  </div>
                ))}
              </td>
              <td style={cell}>{item.reason ?? '-'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {query.isLoading && <div style={{ padding: 24, textAlign: 'center', fontSize: 13, color: t.textHint }}>불러오는 중입니다.</div>}
      {query.isError && <div style={{ padding: 24, textAlign: 'center', fontSize: 13, color: t.textHint }}>변경 이력을 불러오지 못했습니다.</div>}
      {!query.isLoading && !query.isError && items.length === 0 && (
        <div style={{ padding: 24, textAlign: 'center', fontSize: 13, color: t.textHint }}>변경 이력이 없습니다.</div>
      )}
      {pages > 1 && (
        <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: 8, marginTop: 14 }}>
          <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)} style={buttonStyle(t, 'outline', page <= 1)}>이전</button>
          <span style={{ fontSize: 12, color: t.textSec }}>{page} / {pages}</span>
          <button type="button" disabled={page >= pages} onClick={() => setPage(page + 1)} style={buttonStyle(t, 'outline', page >= pages)}>다음</button>
        </div>
      )}
    </Modal>
  );
}

export function EmergencyMaintenancePage() {
  const { dark } = useAppShell();
  const t = theme(dark);
  const { can } = useCan();
  const canUpdate = can('emergency.update');
  const query = useEmergencySettingsQuery();
  const update = useUpdateEmergencySettingsMutation();
  const settings = query.data;
  const [messageKo, setMessageKo] = useState('');
  const [messageEn, setMessageEn] = useState('');
  const [pending, setPending] = useState<PendingChange | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [toast, setToast] = useState<{ message: string; type: ToastType } | null>(null);
  const showToast = (message: string, type: ToastType = 'success') => setToast({ message, type });

  // 저장된 문구가 기본 문구면 입력란은 비워 두고 placeholder로 기본 문구를 보여 준다
  useEffect(() => {
    if (!settings) return;
    setMessageKo(settings.message_ko === settings.default_message_ko ? '' : settings.message_ko);
    setMessageEn(settings.message_en === settings.default_message_en ? '' : settings.message_en);
  }, [settings]);

  const savedMessageKo = settings && settings.message_ko !== settings.default_message_ko ? settings.message_ko : '';
  const savedMessageEn = settings && settings.message_en !== settings.default_message_en ? settings.message_en : '';
  const messageDirty = Boolean(settings) && (messageKo.trim() !== savedMessageKo || messageEn.trim() !== savedMessageEn);
  const pausedLabels = settings ? SWITCHES.filter((s) => !settings[s.key]).map((s) => s.label) : [];

  const current = () => ({
    purchase_enabled: settings?.purchase_enabled ?? true,
    deposit_enabled: settings?.deposit_enabled ?? true,
    withdraw_enabled: settings?.withdraw_enabled ?? true,
    message_ko: settings?.message_ko ?? null,
    message_en: settings?.message_en ?? null,
  });

  const askToggle = (info: SwitchInfo) => {
    if (!settings) return;
    const pause = settings[info.key];
    setPending({
      kind: pause ? 'pause' : 'resume',
      title: pause ? `'${info.label}' 차단` : `'${info.label}' 재개`,
      summary: pause
        ? [`막히는 기능: ${info.blocks}`, `회원 화면: ${info.where} 비활성화`]
        : [`다시 열리는 기능: ${info.blocks}`],
      next: { ...current(), [info.key]: !pause },
    });
  };

  const askMessage = () => {
    setPending({
      kind: 'message',
      title: '회원 안내 문구 저장',
      summary: [
        `한국어: ${messageKo.trim() || '(기본 문구)'}`,
        `영어: ${messageEn.trim() || '(기본 문구)'}`,
      ],
      next: { ...current(), message_ko: messageKo.trim() || null, message_en: messageEn.trim() || null },
    });
  };

  const confirm = (reason: string) => {
    if (!pending) return;
    const kind = pending.kind;
    update.mutate(
      { ...pending.next, reason },
      {
        onSuccess: () => {
          setPending(null);
          showToast(
            kind === 'pause' ? '차단했습니다. 회원은 지금부터 신청할 수 없습니다.'
              : kind === 'resume' ? '재개했습니다. 회원이 다시 신청할 수 있습니다.'
                : '안내 문구를 저장했습니다.',
          );
        },
        onError: (error) => showToast(apiErrorMessage(error, '저장에 실패했습니다.'), 'warning'),
      },
    );
  };

  const card: CSSProperties = { background: t.surface, borderRadius: 14, border: `1px solid ${t.border}`, padding: '20px 24px' };
  const field: CSSProperties = {
    width: '100%', padding: '8px 12px', borderRadius: 8, border: `1px solid ${t.border}`, background: t.surface2,
    color: t.text, fontSize: 13, resize: 'none', boxSizing: 'border-box', lineHeight: 1.5,
  };

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: 'calc(100vh - 52px)' }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 16, marginBottom: 24 }}>
        <div>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: t.text, margin: 0, marginBottom: 8 }}>긴급 점검</h1>
          <p style={{ fontSize: 13, color: t.textSec, margin: 0 }}>
            큰 장애가 생겼을 때 회원의 챌린지 구매·입금·출금을 각각 멈춥니다. 차단하면 웹 버튼이 비활성화되고 서버도 새 신청을 거절합니다.
          </p>
        </div>
        <button type="button" onClick={() => setShowHistory(true)} style={buttonStyle(t, 'outline')}>
          <History size={14} /> 변경 이력
        </button>
      </div>

      {pausedLabels.length > 0 && (
        <div
          style={{
            display: 'flex', alignItems: 'center', gap: 10, padding: '12px 16px', borderRadius: 10, marginBottom: 16,
            background: t.dangerBg, border: `1px solid ${t.dangerBorder}`, color: t.danger, fontSize: 13, fontWeight: 600,
          }}
        >
          <AlertTriangle size={18} style={{ flexShrink: 0 }} />
          현재 차단 중: {pausedLabels.join(', ')}
        </div>
      )}

      <div style={{ ...card, marginBottom: 16 }}>
        <div style={{ fontSize: 14, fontWeight: 600, color: t.text, marginBottom: 6 }}>기능별 차단</div>
        <div style={{ fontSize: 12, color: t.textSec, marginBottom: 18, lineHeight: 1.6 }}>
          차단은 사유만 입력하면 바로 적용됩니다. 재개할 때는 사유와 OTP(또는 비밀번호) 확인이 필요합니다.
          이미 접수된 신청의 승인·반려, 회원의 대기 신청 취소, 결제된 계좌 발급, 펀디드 수익 출금 신청은 막히지 않습니다.
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {SWITCHES.map((info) => {
            const enabled = settings ? settings[info.key] : true;
            const Icon = info.icon;
            return (
              <div
                key={info.key}
                style={{
                  display: 'grid', gridTemplateColumns: '40px minmax(0, 1fr) 96px 104px', gap: '0 16px', alignItems: 'center',
                  padding: '14px 16px', borderRadius: 10,
                  border: `1px solid ${enabled ? t.border : t.dangerBorder}`,
                  background: enabled ? t.surface2 : t.dangerBg,
                }}
              >
                <div
                  style={{
                    width: 36, height: 36, borderRadius: 8, display: 'flex', alignItems: 'center', justifyContent: 'center',
                    background: t.surface, color: enabled ? t.textSec : t.danger,
                  }}
                >
                  <Icon size={18} />
                </div>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: 14, fontWeight: 600, color: t.text, marginBottom: 3 }}>{info.label}</div>
                  <div style={{ fontSize: 12, color: t.textSec, lineHeight: 1.5 }}>{info.where}</div>
                  <div style={{ fontSize: 12, color: t.textHint, lineHeight: 1.5 }}>막는 기능: {info.blocks}</div>
                </div>
                <div>
                  <span
                    style={{
                      display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, fontWeight: 600,
                      padding: '3px 10px', borderRadius: 9999,
                      background: enabled ? t.okBg : t.danger, color: enabled ? t.ok : '#fff',
                    }}
                  >
                    <span style={{ width: 6, height: 6, borderRadius: 9999, background: enabled ? t.ok : '#fff' }} />
                    {enabled ? '정상' : '차단 중'}
                  </span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                  {canUpdate && settings && (
                    <button
                      type="button"
                      onClick={() => askToggle(info)}
                      disabled={update.isPending}
                      style={buttonStyle(t, enabled ? 'danger' : 'ok', update.isPending)}
                    >
                      {enabled ? '차단하기' : '재개하기'}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
        {query.isLoading && <div style={{ textAlign: 'center', padding: '16px 0', fontSize: 13, color: t.textHint }}>불러오는 중입니다.</div>}
        {query.isError && (
          <div style={{ textAlign: 'center', padding: '16px 0', fontSize: 13, color: t.danger }}>
            설정을 불러오지 못했습니다. 새로고침해 주세요.
          </div>
        )}
        {settings?.updated_at && (
          <div style={{ fontSize: 12, color: t.textHint, marginTop: 14 }}>
            마지막 변경: {formatKst(settings.updated_at)} · {settings.updated_by_email ?? '-'}
            {settings.last_reason ? ` · 사유: ${settings.last_reason}` : ''}
          </div>
        )}
      </div>

      <div style={card}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginBottom: 6 }}>
          <div style={{ fontSize: 14, fontWeight: 600, color: t.text }}>회원 안내 문구</div>
          {canUpdate && (
            <button
              type="button"
              disabled={!messageDirty || update.isPending}
              onClick={askMessage}
              style={buttonStyle(t, 'primary', !messageDirty || update.isPending)}
            >
              문구 저장
            </button>
          )}
        </div>
        <div style={{ fontSize: 12, color: t.textSec, marginBottom: 16, lineHeight: 1.6 }}>
          차단된 버튼 근처와 신청이 거절될 때 회원에게 보여 주는 문구입니다. 회원 사이트 언어에 맞춰 표시되고, 비워 두면 기본 문구를 씁니다.
          세 기능 모두 같은 문구를 씁니다.
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
          {([
            ['한국어', messageKo, setMessageKo, settings?.default_message_ko],
            ['영어', messageEn, setMessageEn, settings?.default_message_en],
          ] as const).map(([label, value, setValue, placeholder]) => (
            <div key={label}>
              <div style={{ fontSize: 12, fontWeight: 500, color: t.textSec, marginBottom: 6 }}>{label}</div>
              <textarea
                value={value}
                onChange={(event) => setValue(event.target.value)}
                maxLength={MESSAGE_MAX}
                rows={3}
                disabled={!canUpdate}
                placeholder={placeholder ?? ''}
                style={field}
              />
              <div style={{ fontSize: 11, color: t.textHint, marginTop: 4, textAlign: 'right' }}>
                {value.length} / {MESSAGE_MAX}
              </div>
            </div>
          ))}
        </div>
      </div>

      {pending && (
        <ConfirmModal
          t={t}
          change={pending}
          saving={update.isPending}
          onClose={() => setPending(null)}
          onConfirm={confirm}
        />
      )}
      {showHistory && <HistoryModal t={t} onClose={() => setShowHistory(false)} />}
      {toast && <Toast message={toast.message} type={toast.type} dark={dark} onDone={() => setToast(null)} />}
    </div>
  );
}
