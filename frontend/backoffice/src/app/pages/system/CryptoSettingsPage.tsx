// 운영 관리 > 암호화폐 입출금 설정: 네트워크별 USDT 입금 주소(QR)와 출금 수수료.
// 웹 입금 팝업은 여기 등록된 주소로 텍스트·QR을 보여 준다 (QR은 주소에서 바로 만든다, 이미지 저장 없음).
// 입금 주소를 추가·수정·삭제하면 확인 창에서 사유를 받고, Core가 재인증(OTP/비밀번호)을 요구한다.
import { useEffect, useMemo, useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { AlertTriangle, Copy, History, Pencil, Plus, X } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { useAppShell } from '../../layouts/AppShell';
import { Toast } from '../../components/shared/Toast';
import { apiErrorMessage, formatKst } from '../../../api/affiliate';
import type { CryptoNetwork, CryptoNetworkChange } from '../../../api/cryptoSettings';
import {
  useCryptoNetworksHistoryQuery,
  useCryptoNetworksQuery,
  useUpdateCryptoNetworksMutation,
} from '../../queries/cryptoSettings';
import { useCan } from '../../queries/permissions';
import { copyTextToClipboard } from '../../utils/utils';
import { hasAtMostDecimals } from '../../utils/decimal';

type ToastType = 'success' | 'warning';

const HISTORY_SIZE = 10;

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
  accentBg: dark ? 'rgba(124,106,247,0.12)' : 'rgba(124,106,247,0.08)',
  warnBg: dark ? 'rgba(245,158,11,0.12)' : '#FFFBEB',
  warnText: dark ? '#FBBF24' : '#B45309',
  danger: '#DC2626',
});
type Theme = ReturnType<typeof theme>;

const normalizeNetwork = (name: string) => name.replace(/[\s-]/g, '').toUpperCase();

// Core wallet.validate_address와 같은 규칙
const EVM = /^0x[0-9a-fA-F]{40}$/;
const TRON = /^T[1-9A-HJ-NP-Za-km-z]{33}$/;
const SOL = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;
const APT = /^0x[0-9a-fA-F]{1,64}$/;
const ADDRESS_PATTERNS: Record<string, RegExp> = {
  ETH: EVM, ERC20: EVM, BSC: EVM, BEP20: EVM, POL: EVM, POLYGON: EVM,
  TRC20: TRON, TRON: TRON, SOL: SOL, APT: APT,
};

const addressError = (network: string, address: string) => {
  if (!address) return '';
  const pattern = ADDRESS_PATTERNS[normalizeNetwork(network)];
  if (/\s/.test(address) || address.length > 200 || (pattern && !pattern.test(address))) {
    return `${network || '이 네트워크'} 입금 주소 형식이 올바르지 않습니다.`;
  }
  return '';
};

const sameAddress = (a: string | null, b: string | null) => (a ?? '') === (b ?? '');

/** 저장된 목록과 화면 목록의 차이 (Core crypto_settings.diff와 같은 규칙) */
const diffNetworks = (saved: CryptoNetwork[], draft: CryptoNetwork[]): CryptoNetworkChange[] => {
  const savedMap = new Map(saved.map((n) => [normalizeNetwork(n.name), n]));
  const draftMap = new Map(draft.map((n) => [normalizeNetwork(n.name), n]));
  const changes: CryptoNetworkChange[] = [];
  draftMap.forEach((n, key) => {
    const o = savedMap.get(key);
    if (!o) {
      changes.push({ network: n.name, field: 'ADDED', old: null, new: null });
      if (n.deposit_address) changes.push({ network: n.name, field: 'DEPOSIT_ADDRESS', old: null, new: n.deposit_address });
      return;
    }
    if (!sameAddress(o.deposit_address, n.deposit_address)) {
      changes.push({ network: n.name, field: 'DEPOSIT_ADDRESS', old: o.deposit_address, new: n.deposit_address });
    }
    if (o.fee !== n.fee) changes.push({ network: n.name, field: 'FEE', old: o.fee, new: n.fee });
    if (o.desc !== n.desc) changes.push({ network: n.name, field: 'DESC', old: o.desc, new: n.desc });
  });
  savedMap.forEach((o, key) => {
    if (draftMap.has(key)) return;
    changes.push({ network: o.name, field: 'REMOVED', old: null, new: null });
    if (o.deposit_address) changes.push({ network: o.name, field: 'DEPOSIT_ADDRESS', old: o.deposit_address, new: null });
  });
  return changes;
};

const fmtFee = (value: unknown) =>
  typeof value === 'number' ? `${value.toLocaleString('en-US', { maximumFractionDigits: 2 })} USDT` : '-';

const changeText = (c: CryptoNetworkChange) => {
  switch (c.field) {
    case 'ADDED':
      return `${c.network} 네트워크 추가`;
    case 'REMOVED':
      return `${c.network} 네트워크 삭제`;
    case 'DEPOSIT_ADDRESS':
      return `${c.network} 입금 주소: ${c.old ?? '없음'} → ${c.new ?? '없음'}`;
    case 'FEE':
      return `${c.network} 출금 수수료: ${fmtFee(c.old)} → ${fmtFee(c.new)}`;
    case 'DESC':
      return `${c.network} 설명: ${c.old || '-'} → ${c.new || '-'}`;
    case 'ACTIVE':
      return `${c.network} 사용 여부: ${c.old ? '사용' : '중지'} → ${c.new ? '사용' : '중지'}`;
    default:
      return c.network;
  }
};

/** 주소 앞뒤 6자리를 굵게 (바뀐 주소를 눈으로 대조하기 쉽게) */
function EmphasizedAddress({ value, color }: { value: string | null; color: string }) {
  if (!value) return <span style={{ color }}>없음</span>;
  if (value.length <= 14) return <strong style={{ color }}>{value}</strong>;
  return (
    <span style={{ color, wordBreak: 'break-all' }}>
      <strong>{value.slice(0, 6)}</strong>
      {value.slice(6, -6)}
      <strong>{value.slice(-6)}</strong>
    </span>
  );
}

function Modal({ t, title, width = 460, onClose, children, footer }: {
  t: Theme;
  title: string;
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

const buttonStyle = (t: Theme, kind: 'primary' | 'ghost' | 'outline', disabled = false): CSSProperties => ({
  height: 34,
  padding: '0 16px',
  borderRadius: 8,
  border: kind === 'outline' ? `1px solid ${t.border2}` : 'none',
  background: kind === 'primary' ? t.accent : kind === 'ghost' ? t.surface2 : 'transparent',
  color: kind === 'primary' ? '#fff' : t.textSec,
  fontSize: 12,
  fontWeight: kind === 'primary' ? 600 : 500,
  cursor: disabled ? 'not-allowed' : 'pointer',
  opacity: disabled ? 0.6 : 1,
  display: 'inline-flex',
  alignItems: 'center',
  gap: 5,
  whiteSpace: 'nowrap',
});

interface NetworkModalProps {
  t: Theme;
  mode: 'add' | 'edit';
  initial?: CryptoNetwork;
  existingNames: string[];
  onClose: () => void;
  onSubmit: (network: CryptoNetwork) => void;
}

function NetworkModal({ t, mode, initial, existingNames, onClose, onSubmit }: NetworkModalProps) {
  const [name, setName] = useState(initial?.name ?? '');
  const [desc, setDesc] = useState(initial?.desc ?? '');
  const [fee, setFee] = useState(initial ? String(initial.fee) : '');
  const [address, setAddress] = useState(initial?.deposit_address ?? '');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const trimmedAddress = address.trim();
  const liveAddressError = addressError(name.trim(), trimmedAddress);

  const field: CSSProperties = {
    width: '100%', height: 36, padding: '0 12px', borderRadius: 8, border: `1px solid ${t.border}`,
    background: t.surface2, color: t.text, fontSize: 13, boxSizing: 'border-box',
  };
  const label = (text: string, required = false) => (
    <div style={{ fontSize: 12, fontWeight: 500, color: t.textSec, marginBottom: 6 }}>
      {text} {required && <span style={{ color: t.danger }}>*</span>}
    </div>
  );
  const err = (key: string) =>
    errors[key] ? <div style={{ fontSize: 11, color: t.danger, marginTop: 4 }}>{errors[key]}</div> : null;

  const submit = () => {
    const next: Record<string, string> = {};
    const trimmedName = name.trim();
    if (!trimmedName) next.name = '네트워크 이름을 입력하세요.';
    else if (mode === 'add' && existingNames.includes(normalizeNetwork(trimmedName))) {
      next.name = '이미 있는 네트워크입니다.';
    }
    if (!desc.trim()) next.desc = '설명을 입력하세요.';
    const feeValue = Number(fee);
    if (fee.trim() === '' || !Number.isFinite(feeValue) || feeValue < 0 || !hasAtMostDecimals(feeValue, 2)) {
      next.fee = '0 이상, 소수점 둘째 자리까지 입력하세요.';
    }
    if (liveAddressError) next.address = liveAddressError;
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    onSubmit({
      name: trimmedName,
      desc: desc.trim(),
      fee: feeValue,
      is_active: initial?.is_active ?? true,
      deposit_address: trimmedAddress || null,
    });
  };

  return (
    <Modal
      t={t}
      title={mode === 'add' ? '네트워크 추가' : `네트워크 수정 · ${initial?.name ?? ''}`}
      width={520}
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} style={buttonStyle(t, 'ghost')}>취소</button>
          <button type="button" onClick={submit} style={buttonStyle(t, 'primary')}>
            {mode === 'add' ? '추가' : '적용'}
          </button>
        </>
      }
    >
      <div style={{ marginBottom: 14 }}>
        {label('네트워크 이름', true)}
        <input
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder="예: TRC20"
          disabled={mode === 'edit'}
          style={{ ...field, opacity: mode === 'edit' ? 0.7 : 1 }}
        />
        {mode === 'edit' && (
          <div style={{ fontSize: 11, color: t.textHint, marginTop: 4 }}>
            네트워크 이름은 입금·출금 기록과 이어져 있어 바꿀 수 없습니다.
          </div>
        )}
        {err('name')}
      </div>
      <div style={{ marginBottom: 14 }}>
        {label('설명', true)}
        <input value={desc} onChange={(event) => setDesc(event.target.value)} placeholder="예: Tron (TRC20)" style={field} />
        {err('desc')}
      </div>
      <div style={{ marginBottom: 14 }}>
        {label('출금 수수료', true)}
        <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
          <input
            type="number"
            value={fee}
            onChange={(event) => setFee(event.target.value)}
            placeholder="0"
            min={0}
            step={0.1}
            style={{ ...field, paddingRight: 52 }}
          />
          <span style={{ position: 'absolute', right: 12, fontSize: 12, color: t.textHint, pointerEvents: 'none' }}>USDT</span>
        </div>
        {err('fee')}
      </div>
      <div>
        {label('입금 주소')}
        <div style={{ display: 'flex', gap: 14, alignItems: 'flex-start' }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <textarea
              value={address}
              onChange={(event) => setAddress(event.target.value)}
              placeholder="회원이 USDT를 보낼 지갑 주소"
              rows={3}
              spellCheck={false}
              style={{
                ...field, height: 'auto', padding: '8px 12px', resize: 'none',
                fontFamily: "'DM Mono', monospace", fontSize: 12, lineHeight: 1.5, wordBreak: 'break-all',
              }}
            />
            {errors.address ? err('address') : liveAddressError ? (
              <div style={{ fontSize: 11, color: t.danger, marginTop: 4 }}>{liveAddressError}</div>
            ) : (
              <div style={{ fontSize: 11, color: t.textHint, marginTop: 4, lineHeight: 1.5 }}>
                비워 두면 웹 입금 화면의 네트워크 목록에서 빠집니다 (출금에는 그대로 보임).
                QR 코드는 이 주소로 자동으로 만들어집니다.
              </div>
            )}
          </div>
          <div
            style={{
              width: 112, height: 112, flexShrink: 0, borderRadius: 8, border: `1px solid ${t.border}`,
              background: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}
          >
            {trimmedAddress && !liveAddressError ? (
              <QRCodeSVG value={trimmedAddress} size={96} level="M" />
            ) : (
              <span style={{ fontSize: 11, color: '#A0A0AA', textAlign: 'center', padding: 8 }}>QR 미리보기</span>
            )}
          </div>
        </div>
      </div>
    </Modal>
  );
}

function ConfirmSaveModal({ t, changes, saving, onClose, onConfirm }: {
  t: Theme;
  changes: CryptoNetworkChange[];
  saving: boolean;
  onClose: () => void;
  onConfirm: (reason: string) => void;
}) {
  const [reason, setReason] = useState('');
  const addressChanges = changes.filter((c) => c.field === 'DEPOSIT_ADDRESS');
  const otherChanges = changes.filter((c) => c.field !== 'DEPOSIT_ADDRESS');
  const disabled = saving || !reason.trim();

  return (
    <Modal
      t={t}
      title="입금 주소 변경 확인"
      width={560}
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} style={buttonStyle(t, 'ghost')}>취소</button>
          <button type="button" disabled={disabled} onClick={() => onConfirm(reason.trim())} style={buttonStyle(t, 'primary', disabled)}>
            {saving ? '저장 중' : '확인 후 저장'}
          </button>
        </>
      }
    >
      <div
        style={{
          display: 'flex', gap: 8, padding: '10px 12px', borderRadius: 8, background: t.warnBg,
          color: t.warnText, fontSize: 12, lineHeight: 1.6, marginBottom: 16,
        }}
      >
        <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
        <div>
          저장하면 웹 입금 화면의 주소와 QR이 바로 바뀝니다. 새 주소가 맞는지 앞뒤 6자리를 지갑과 꼭 대조해 주세요.
          이미 이전 주소를 본 회원이 송금할 수 있으니, 이전 주소 지갑도 한동안 계속 확인해 주세요.
        </div>
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 16 }}>
        {addressChanges.map((c) => (
          <div key={`${c.network}-${String(c.old)}`} style={{ border: `1px solid ${t.border}`, borderRadius: 8, padding: '10px 12px' }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: t.text, marginBottom: 6 }}>{c.network}</div>
            <div style={{ display: 'grid', gridTemplateColumns: '52px 1fr', gap: '4px 8px', fontSize: 12, fontFamily: "'DM Mono', monospace" }}>
              <span style={{ color: t.textHint, fontFamily: 'inherit' }}>이전</span>
              <EmphasizedAddress value={c.old as string | null} color={t.textSec} />
              <span style={{ color: t.textHint }}>새 주소</span>
              <EmphasizedAddress value={c.new as string | null} color={t.text} />
            </div>
          </div>
        ))}
      </div>
      {otherChanges.length > 0 && (
        <div style={{ fontSize: 12, color: t.textSec, marginBottom: 16, lineHeight: 1.7 }}>
          함께 저장되는 변경: {otherChanges.map(changeText).join(', ')}
        </div>
      )}
      <div style={{ fontSize: 12, fontWeight: 500, color: t.textSec, marginBottom: 6 }}>
        변경 사유 <span style={{ color: t.danger }}>*</span>
      </div>
      <textarea
        value={reason}
        onChange={(event) => setReason(event.target.value)}
        maxLength={500}
        rows={3}
        placeholder="예: 거래소 입금 지갑 교체"
        style={{
          width: '100%', padding: '8px 12px', borderRadius: 8, border: `1px solid ${t.border}`, background: t.surface2,
          color: t.text, fontSize: 13, resize: 'none', boxSizing: 'border-box',
        }}
      />
      <div style={{ fontSize: 11, color: t.textHint, marginTop: 6 }}>
        저장할 때 OTP(또는 비밀번호)를 한 번 더 확인합니다.
      </div>
    </Modal>
  );
}

function HistoryModal({ t, onClose }: { t: Theme; onClose: () => void }) {
  const [page, setPage] = useState(1);
  const query = useCryptoNetworksHistoryQuery(page, HISTORY_SIZE);
  const items = query.data?.items ?? [];
  const pages = Math.max(1, query.data?.pages ?? 1);
  const cell: CSSProperties = { padding: '10px 10px', fontSize: 12, color: t.textSec, verticalAlign: 'top', borderBottom: `1px solid ${t.border}` };

  return (
    <Modal t={t} title="입금 주소·출금 수수료 변경 이력" width={860} onClose={onClose}>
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
                {item.changes.map((c, index) => (
                  <div
                    key={index}
                    style={{
                      marginBottom: 3, wordBreak: 'break-all',
                      fontWeight: c.field === 'DEPOSIT_ADDRESS' ? 600 : 400,
                      fontFamily: c.field === 'DEPOSIT_ADDRESS' ? "'DM Mono', monospace" : undefined,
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

export function CryptoSettingsPage() {
  const { dark } = useAppShell();
  const t = theme(dark);
  const { can } = useCan();
  const canUpdate = can('crypto_setting.update');
  const networksQuery = useCryptoNetworksQuery();
  const updateNetworks = useUpdateCryptoNetworksMutation();
  const saved = useMemo(() => networksQuery.data ?? [], [networksQuery.data]);
  const [draft, setDraft] = useState<CryptoNetwork[]>([]);
  const [dirty, setDirty] = useState(false);
  const [modal, setModal] = useState<{ mode: 'add' } | { mode: 'edit'; index: number } | null>(null);
  const [confirmChanges, setConfirmChanges] = useState<CryptoNetworkChange[] | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [qrPreview, setQrPreview] = useState<CryptoNetwork | null>(null);
  const [toast, setToast] = useState<{ message: string; type: ToastType } | null>(null);
  const showToast = (message: string, type: ToastType = 'success') => setToast({ message, type });

  useEffect(() => {
    if (!dirty) setDraft(saved);
  }, [dirty, saved]);

  const changes = useMemo(() => diffNetworks(saved, draft), [saved, draft]);
  const changedNames = useMemo(() => new Set(changes.map((c) => normalizeNetwork(c.network))), [changes]);
  const removedNames = changes.filter((c) => c.field === 'REMOVED').map((c) => c.network);

  const updateDraft = (next: CryptoNetwork[]) => {
    setDirty(true);
    setDraft(next);
  };

  const save = (reason?: string) => {
    updateNetworks.mutate(
      { networks: draft, reason: reason ?? null },
      {
        onSuccess: () => {
          setDirty(false);
          setConfirmChanges(null);
          showToast('네트워크별 입금 주소·출금 수수료가 저장되었습니다.');
        },
        onError: (error) => showToast(apiErrorMessage(error, '저장에 실패했습니다.'), 'warning'),
      },
    );
  };

  const handleSave = () => {
    if (changes.length === 0) return;
    if (changes.some((c) => c.field === 'DEPOSIT_ADDRESS')) {
      setConfirmChanges(changes);
      return;
    }
    save();
  };

  const handleCopy = async (address: string) => {
    const ok = await copyTextToClipboard(address);
    showToast(ok ? '입금 주소를 복사했습니다.' : '복사하지 못했습니다.', ok ? 'success' : 'warning');
  };

  const card: CSSProperties = { background: t.surface, borderRadius: 14, border: `1px solid ${t.border}`, padding: '20px 24px' };
  const saveDisabled = !dirty || changes.length === 0 || updateNetworks.isPending;

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: 'calc(100vh - 52px)' }}>
      <div style={{ marginBottom: 28 }}>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: t.text, margin: 0, marginBottom: 8 }}>암호화폐 입출금 설정</h1>
        <p style={{ fontSize: 13, color: t.textSec, margin: 0 }}>
          회원 웹 &apos;내 자산 &gt; 입금 &gt; USDT 입금&apos;에 보이는 네트워크별 입금 주소·QR과, 외부 지갑 출금 수수료를 관리합니다.
        </p>
      </div>

      <div style={card}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginBottom: 6 }}>
          <div style={{ fontSize: 14, fontWeight: 600, color: t.text }}>네트워크별 입금주소 및 출금 수수료 설정</div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" onClick={() => setShowHistory(true)} style={buttonStyle(t, 'outline')}>
              <History size={14} /> 변경 이력
            </button>
            {canUpdate && (
              <>
                <button type="button" onClick={() => setModal({ mode: 'add' })} style={buttonStyle(t, 'outline')}>
                  <Plus size={14} /> 네트워크 추가
                </button>
                <button type="button" disabled={saveDisabled} onClick={handleSave} style={buttonStyle(t, 'primary', saveDisabled)}>
                  {updateNetworks.isPending ? '저장 중' : '저장'}
                </button>
              </>
            )}
          </div>
        </div>
        <div style={{ fontSize: 12, color: t.textSec, marginBottom: 20, lineHeight: 1.6 }}>
          입금 주소가 있는 네트워크만 웹 입금 화면에 보입니다. QR 코드는 입금 주소로 자동으로 만들어집니다.
          입금 주소를 바꾸면 사유와 재인증이 필요합니다.
          {dirty && changes.length > 0 && (
            <span style={{ color: t.warnText, fontWeight: 600 }}> 저장하지 않은 변경 {changes.length}건이 있습니다.</span>
          )}
        </div>

        <div
          style={{
            display: 'grid', gridTemplateColumns: '84px minmax(140px, 1fr) minmax(260px, 2fr) 110px 84px', gap: '0 16px',
            padding: '8px 16px', background: t.surface2, borderRadius: 8, marginBottom: 8,
            fontSize: 11, fontWeight: 600, color: t.textHint,
          }}
        >
          <div>QR</div>
          <div>네트워크</div>
          <div>입금 주소</div>
          <div style={{ textAlign: 'right' }}>출금 수수료</div>
          <div />
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {draft.map((network, index) => {
            const changed = changedNames.has(normalizeNetwork(network.name));
            return (
              <div
                key={network.name}
                style={{
                  display: 'grid', gridTemplateColumns: '84px minmax(140px, 1fr) minmax(260px, 2fr) 110px 84px', gap: '0 16px',
                  alignItems: 'center', padding: '12px 16px', borderRadius: 10,
                  border: `1px solid ${changed ? t.accent : t.border}`, background: t.surface2,
                }}
              >
                <button
                  type="button"
                  onClick={() => network.deposit_address && setQrPreview(network)}
                  title={network.deposit_address ? 'QR 크게 보기' : undefined}
                  style={{
                    width: 72, height: 72, borderRadius: 8, border: `1px solid ${t.border}`, background: '#fff', padding: 0,
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    cursor: network.deposit_address ? 'zoom-in' : 'default',
                  }}
                >
                  {network.deposit_address ? (
                    <QRCodeSVG value={network.deposit_address} size={60} level="M" />
                  ) : (
                    <span style={{ fontSize: 10, color: '#A0A0AA' }}>없음</span>
                  )}
                </button>
                <div style={{ minWidth: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 2 }}>
                    <span style={{ fontSize: 13, fontWeight: 600, color: t.text }}>{network.name}</span>
                    {!network.is_active && (
                      <span style={{ fontSize: 10, padding: '1px 6px', borderRadius: 9999, background: t.border, color: t.textSec }}>사용 중지</span>
                    )}
                    {changed && (
                      <span style={{ fontSize: 10, padding: '1px 6px', borderRadius: 9999, background: t.accentBg, color: t.accent }}>변경됨</span>
                    )}
                  </div>
                  <div style={{ fontSize: 12, color: t.textHint }}>{network.desc}</div>
                </div>
                <div style={{ minWidth: 0 }}>
                  {network.deposit_address ? (
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <span style={{ fontSize: 12, color: t.text, fontFamily: "'DM Mono', monospace", wordBreak: 'break-all' }}>
                        {network.deposit_address}
                      </span>
                      <button
                        type="button"
                        onClick={() => void handleCopy(network.deposit_address as string)}
                        title="복사"
                        style={{ flexShrink: 0, background: 'none', border: 'none', cursor: 'pointer', color: t.textHint, padding: 4 }}
                      >
                        <Copy size={14} />
                      </button>
                    </div>
                  ) : (
                    <span style={{ fontSize: 12, color: t.warnText }}>입금 주소 없음 (웹 입금 목록에 안 보임)</span>
                  )}
                </div>
                <div style={{ textAlign: 'right', fontSize: 13, fontWeight: 600, color: t.text, fontFamily: "'DM Mono', monospace" }}>
                  {fmtFee(network.fee)}
                </div>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 2 }}>
                  {canUpdate && (
                    <>
                      <button
                        type="button"
                        onClick={() => setModal({ mode: 'edit', index })}
                        title="수정"
                        style={{ width: 30, height: 30, borderRadius: 6, border: 'none', background: 'transparent', cursor: 'pointer', color: t.textSec, display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                      >
                        <Pencil size={15} />
                      </button>
                      <button
                        type="button"
                        onClick={() => updateDraft(draft.filter((_, i) => i !== index))}
                        title="삭제"
                        style={{ width: 30, height: 30, borderRadius: 6, border: 'none', background: 'transparent', cursor: 'pointer', color: t.textHint, display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                        onMouseEnter={(event) => { event.currentTarget.style.color = t.danger; }}
                        onMouseLeave={(event) => { event.currentTarget.style.color = t.textHint; }}
                      >
                        <X size={15} />
                      </button>
                    </>
                  )}
                </div>
              </div>
            );
          })}
          {removedNames.length > 0 && (
            <div style={{ fontSize: 12, color: t.danger, padding: '4px 4px' }}>
              저장하면 삭제됨: {removedNames.join(', ')}
            </div>
          )}
          {networksQuery.isLoading && (
            <div style={{ textAlign: 'center', padding: '24px 0', fontSize: 13, color: t.textHint }}>불러오는 중입니다.</div>
          )}
          {networksQuery.isError && (
            <div style={{ textAlign: 'center', padding: '24px 0', fontSize: 13, color: t.textHint }}>네트워크 목록을 불러오지 못했습니다.</div>
          )}
          {!networksQuery.isLoading && !networksQuery.isError && draft.length === 0 && (
            <div style={{ textAlign: 'center', padding: '24px 0', fontSize: 13, color: t.textHint }}>등록된 네트워크가 없습니다.</div>
          )}
        </div>
      </div>

      {modal && (
        <NetworkModal
          t={t}
          mode={modal.mode}
          initial={modal.mode === 'edit' ? draft[modal.index] : undefined}
          existingNames={draft.map((n) => normalizeNetwork(n.name))}
          onClose={() => setModal(null)}
          onSubmit={(network) => {
            if (modal.mode === 'edit') {
              updateDraft(draft.map((n, i) => (i === modal.index ? network : n)));
            } else {
              updateDraft([...draft, network]);
            }
            setModal(null);
          }}
        />
      )}
      {confirmChanges && (
        <ConfirmSaveModal
          t={t}
          changes={confirmChanges}
          saving={updateNetworks.isPending}
          onClose={() => setConfirmChanges(null)}
          onConfirm={(reason) => save(reason)}
        />
      )}
      {showHistory && <HistoryModal t={t} onClose={() => setShowHistory(false)} />}
      {qrPreview?.deposit_address && (
        <Modal t={t} title={`${qrPreview.name} 입금 QR`} width={380} onClose={() => setQrPreview(null)}>
          <div style={{ display: 'flex', justifyContent: 'center', padding: 16, background: '#fff', borderRadius: 10, marginBottom: 14 }}>
            <QRCodeSVG value={qrPreview.deposit_address} size={240} level="M" />
          </div>
          <div style={{ fontSize: 12, color: t.text, fontFamily: "'DM Mono', monospace", wordBreak: 'break-all', textAlign: 'center' }}>
            {qrPreview.deposit_address}
          </div>
        </Modal>
      )}
      {toast && <Toast message={toast.message} type={toast.type} dark={dark} onDone={() => setToast(null)} />}
    </div>
  );
}
