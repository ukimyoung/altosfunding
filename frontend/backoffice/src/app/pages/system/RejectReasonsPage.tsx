// 운영 관리 > 입출금 반려 사유 관리 (2026-12-09 사용자 요청)
// 입출금 상세 팝업의 '반려 사유 선택' 목록을 한국어·영어로 함께 편집한다.
// - 반려하면 고른 사유의 한국어·영어가 신청 건에 함께 저장되고, 회원 메일·웹 거래 내역에는 회원 언어로 보인다.
// - 목록을 고쳐도 이미 반려된 건의 사유는 바뀌지 않는다.
// - '직접 입력'은 목록과 상관없이 팝업 맨 끝에 항상 붙는다.
// - 저장할 때마다 변경 사유가 필요하고 변경 이력이 남는다.
import { useEffect, useMemo, useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { ArrowDown, ArrowUp, History, Plus, RotateCcw, Trash2, X } from 'lucide-react';
import { useAppShell } from '../../layouts/AppShell';
import { Toast } from '../../components/shared/Toast';
import { apiErrorMessage, formatKst } from '../../../api/affiliate';
import type { RejectReasonAppliesTo, RejectReasonItem } from '../../../api/rejectReasons';
import {
  useRejectReasonHistoryQuery,
  useRejectReasonsQuery,
  useUpdateRejectReasonsMutation,
} from '../../queries/rejectReasons';
import { useCan } from '../../queries/permissions';

type ToastType = 'success' | 'warning';
type Row = Omit<RejectReasonItem, 'id'> & { id?: string; key: string };

const HISTORY_SIZE = 10;
const TEXT_MAX = 200;
const ITEMS_MAX = 30;

const APPLIES_TO: { value: RejectReasonAppliesTo; label: string }[] = [
  { value: 'ALL', label: '입금·출금' },
  { value: 'DEPOSIT', label: '입금만' },
  { value: 'WITHDRAWAL', label: '출금만' },
];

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
  danger: '#DC2626',
  warnBg: dark ? 'rgba(245,158,11,0.12)' : '#FFFBEB',
  warnText: dark ? '#FBBF24' : '#B45309',
});
type Theme = ReturnType<typeof theme>;

let rowSeq = 0;
const toRows = (items: RejectReasonItem[]): Row[] => items.map((i) => ({ ...i, key: `r${++rowSeq}` }));
const toPayload = (rows: Row[]) =>
  rows.map(({ id, ko, en, applies_to, enabled }) => ({
    ...(id ? { id } : {}),
    ko: ko.trim(),
    en: en.trim(),
    applies_to,
    enabled,
  }));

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

const iconButton = (t: Theme, disabled: boolean, color?: string): CSSProperties => ({
  width: 28, height: 28, borderRadius: 6, border: `1px solid ${t.border}`, background: 'transparent',
  color: color ?? t.textSec, cursor: disabled ? 'not-allowed' : 'pointer', opacity: disabled ? 0.35 : 1,
  display: 'inline-flex', alignItems: 'center', justifyContent: 'center', padding: 0,
});

function ConfirmModal({ t, saving, onClose, onConfirm }: {
  t: Theme;
  saving: boolean;
  onClose: () => void;
  onConfirm: (reason: string) => void;
}) {
  const [reason, setReason] = useState('');
  const disabled = saving || !reason.trim();
  return (
    <Modal
      t={t}
      title="반려 사유 목록 저장"
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} style={buttonStyle(t, 'ghost')}>취소</button>
          <button type="button" disabled={disabled} onClick={() => onConfirm(reason.trim())} style={buttonStyle(t, 'primary', disabled)}>
            {saving ? '저장 중' : '저장'}
          </button>
        </>
      }
    >
      <div style={{ fontSize: 13, color: t.textSec, lineHeight: 1.7, marginBottom: 16 }}>
        저장하면 입출금 상세 팝업의 반려 사유 목록이 바로 바뀝니다. 이미 반려된 건의 사유는 바뀌지 않습니다.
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
        placeholder="예: 원화 입금용 사유 추가"
        style={{
          width: '100%', padding: '8px 12px', borderRadius: 8, border: `1px solid ${t.border}`, background: t.surface2,
          color: t.text, fontSize: 13, resize: 'none', boxSizing: 'border-box',
        }}
      />
    </Modal>
  );
}

function HistoryModal({ t, onClose }: { t: Theme; onClose: () => void }) {
  const [page, setPage] = useState(1);
  const query = useRejectReasonHistoryQuery(page, HISTORY_SIZE);
  const items = query.data?.items ?? [];
  const pages = Math.max(1, query.data?.pages ?? 1);
  const cell: CSSProperties = {
    padding: '10px 10px', fontSize: 12, color: t.textSec, verticalAlign: 'top', borderBottom: `1px solid ${t.border}`,
  };
  return (
    <Modal t={t} title="반려 사유 변경 이력" width={860} onClose={onClose}>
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
                  <div key={c} style={{ marginBottom: 3, wordBreak: 'break-all' }}>{c}</div>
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

export function RejectReasonsPage() {
  const { dark } = useAppShell();
  const t = theme(dark);
  const { can } = useCan();
  const canUpdate = can('reject_reason.update');
  const query = useRejectReasonsQuery();
  const update = useUpdateRejectReasonsMutation();
  const settings = query.data;
  const [rows, setRows] = useState<Row[]>([]);
  const [confirming, setConfirming] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [toast, setToast] = useState<{ message: string; type: ToastType } | null>(null);

  useEffect(() => {
    if (settings) setRows(toRows(settings.items));
  }, [settings]);

  const dirty = useMemo(
    () => Boolean(settings) && JSON.stringify(toPayload(rows)) !== JSON.stringify(toPayload(toRows(settings?.items ?? []))),
    [rows, settings],
  );

  // 저장 전 화면에서 바로 알려 줄 문제
  const problem = useMemo(() => {
    const seen = new Set<string>();
    for (const [index, row] of rows.entries()) {
      const ko = row.ko.trim();
      if (!ko || !row.en.trim()) return `${index + 1}번째 사유의 한국어와 영어를 모두 입력해 주세요.`;
      if (ko === '직접 입력') return "'직접 입력'은 팝업에 항상 붙는 항목이라 등록할 수 없습니다.";
      if (seen.has(ko)) return `같은 사유가 두 번 있습니다: ${ko}`;
      seen.add(ko);
    }
    return null;
  }, [rows]);

  const patch = (key: string, change: Partial<Row>) =>
    setRows((prev) => prev.map((r) => (r.key === key ? { ...r, ...change } : r)));
  const move = (index: number, delta: number) =>
    setRows((prev) => {
      const next = [...prev];
      const [row] = next.splice(index, 1);
      next.splice(index + delta, 0, row);
      return next;
    });
  const remove = (key: string) => setRows((prev) => prev.filter((r) => r.key !== key));
  const add = () =>
    setRows((prev) => [...prev, { key: `r${++rowSeq}`, ko: '', en: '', applies_to: 'ALL', enabled: true }]);

  const save = (reason: string) => {
    update.mutate(
      { items: toPayload(rows), reason },
      {
        onSuccess: () => {
          setConfirming(false);
          setToast({ message: '반려 사유 목록을 저장했습니다.', type: 'success' });
        },
        onError: (error) => setToast({ message: apiErrorMessage(error, '저장에 실패했습니다.'), type: 'warning' }),
      },
    );
  };

  const card: CSSProperties = { background: t.surface, borderRadius: 14, border: `1px solid ${t.border}`, padding: '20px 24px' };
  const input: CSSProperties = {
    width: '100%', height: 34, padding: '0 10px', borderRadius: 8, border: `1px solid ${t.border}`, background: t.surface2,
    color: t.text, fontSize: 13, boxSizing: 'border-box',
  };
  const th: CSSProperties = { textAlign: 'left', padding: '8px 8px', fontSize: 11, fontWeight: 600, color: t.textHint, whiteSpace: 'nowrap' };
  const td: CSSProperties = { padding: '8px 8px', borderBottom: `1px solid ${t.border}`, verticalAlign: 'middle' };

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: 'calc(100vh - 52px)' }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 16, marginBottom: 24 }}>
        <div>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: t.text, margin: 0, marginBottom: 8 }}>입출금 반려 사유 관리</h1>
          <p style={{ fontSize: 13, color: t.textSec, margin: 0, lineHeight: 1.6 }}>
            재무/정산 &gt; 입출금 승인관리의 '입출금 상세' 팝업에서 반려할 때 고르는 사유입니다.
            회원에게는 메일과 거래 내역에 회원 언어(한국어·영어)로 보입니다.
          </p>
        </div>
        <button type="button" onClick={() => setShowHistory(true)} style={buttonStyle(t, 'outline')}>
          <History size={14} /> 변경 이력
        </button>
      </div>

      <div style={card}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginBottom: 6 }}>
          <div style={{ fontSize: 14, fontWeight: 600, color: t.text }}>반려 사유 목록</div>
          {canUpdate && (
            <div style={{ display: 'flex', gap: 8 }}>
              <button
                type="button"
                disabled={!dirty || update.isPending}
                onClick={() => settings && setRows(toRows(settings.items))}
                style={buttonStyle(t, 'outline', !dirty || update.isPending)}
              >
                <RotateCcw size={13} /> 되돌리기
              </button>
              <button
                type="button"
                disabled={!dirty || Boolean(problem) || update.isPending}
                onClick={() => setConfirming(true)}
                style={buttonStyle(t, 'primary', !dirty || Boolean(problem) || update.isPending)}
              >
                저장
              </button>
            </div>
          )}
        </div>
        <div style={{ fontSize: 12, color: t.textSec, marginBottom: 16, lineHeight: 1.6 }}>
          위에서부터 팝업에 보이는 순서입니다. '직접 입력'은 목록과 상관없이 팝업 맨 끝에 항상 붙습니다.
          적용 대상이 '입금만'이면 입금 건에서만, '출금만'이면 출금·펀디드 수익 출금 건에서만 보입니다.
          목록을 고쳐도 이미 반려된 건의 사유는 바뀌지 않습니다.
        </div>

        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr style={{ background: t.surface2 }}>
              <th style={{ ...th, width: 40 }}>#</th>
              <th style={th}>한국어 <span style={{ color: t.danger }}>*</span></th>
              <th style={th}>영어 <span style={{ color: t.danger }}>*</span></th>
              <th style={{ ...th, width: 120 }}>적용 대상</th>
              <th style={{ ...th, width: 64, textAlign: 'center' }}>사용</th>
              {canUpdate && <th style={{ ...th, width: 112, textAlign: 'right' }}>순서 · 삭제</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={row.key} style={{ opacity: row.enabled ? 1 : 0.55 }}>
                <td style={{ ...td, fontSize: 12, color: t.textHint, fontFamily: "'DM Mono', monospace" }}>{index + 1}</td>
                <td style={td}>
                  <input
                    value={row.ko}
                    onChange={(e) => patch(row.key, { ko: e.target.value })}
                    maxLength={TEXT_MAX}
                    disabled={!canUpdate}
                    placeholder="예: TXID 불일치"
                    style={input}
                  />
                </td>
                <td style={td}>
                  <input
                    value={row.en}
                    onChange={(e) => patch(row.key, { en: e.target.value })}
                    maxLength={TEXT_MAX}
                    disabled={!canUpdate}
                    placeholder="e.g. TXID mismatch"
                    style={input}
                  />
                </td>
                <td style={td}>
                  <select
                    value={row.applies_to}
                    onChange={(e) => patch(row.key, { applies_to: e.target.value as RejectReasonAppliesTo })}
                    disabled={!canUpdate}
                    style={input}
                  >
                    {APPLIES_TO.map((a) => (
                      <option key={a.value} value={a.value}>{a.label}</option>
                    ))}
                  </select>
                </td>
                <td style={{ ...td, textAlign: 'center' }}>
                  <input
                    type="checkbox"
                    checked={row.enabled}
                    onChange={(e) => patch(row.key, { enabled: e.target.checked })}
                    disabled={!canUpdate}
                    aria-label="사용"
                    style={{ width: 16, height: 16, accentColor: t.accent, cursor: canUpdate ? 'pointer' : 'default' }}
                  />
                </td>
                {canUpdate && (
                  <td style={{ ...td, textAlign: 'right', whiteSpace: 'nowrap' }}>
                    <span style={{ display: 'inline-flex', gap: 4 }}>
                      <button type="button" title="위로" disabled={index === 0} onClick={() => move(index, -1)} style={iconButton(t, index === 0)}>
                        <ArrowUp size={14} />
                      </button>
                      <button
                        type="button"
                        title="아래로"
                        disabled={index === rows.length - 1}
                        onClick={() => move(index, 1)}
                        style={iconButton(t, index === rows.length - 1)}
                      >
                        <ArrowDown size={14} />
                      </button>
                      <button type="button" title="삭제" onClick={() => remove(row.key)} style={iconButton(t, false, t.danger)}>
                        <Trash2 size={14} />
                      </button>
                    </span>
                  </td>
                )}
              </tr>
            ))}
            <tr>
              <td style={{ ...td, fontSize: 12, color: t.textHint }}>-</td>
              <td style={{ ...td, fontSize: 13, color: t.textHint }} colSpan={canUpdate ? 5 : 4}>
                직접 입력 <span style={{ fontSize: 11 }}>(항상 맨 끝에 표시, 관리자가 한국어와 선택 영어를 직접 씀)</span>
              </td>
            </tr>
          </tbody>
        </table>

        {query.isLoading && <div style={{ textAlign: 'center', padding: '16px 0', fontSize: 13, color: t.textHint }}>불러오는 중입니다.</div>}
        {query.isError && (
          <div style={{ textAlign: 'center', padding: '16px 0', fontSize: 13, color: t.danger }}>
            목록을 불러오지 못했습니다. 새로고침해 주세요.
          </div>
        )}

        {canUpdate && settings && (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginTop: 14 }}>
            <button
              type="button"
              onClick={add}
              disabled={rows.length >= ITEMS_MAX}
              style={buttonStyle(t, 'ghost', rows.length >= ITEMS_MAX)}
            >
              <Plus size={14} /> 사유 추가
            </button>
            {dirty && problem && <div style={{ fontSize: 12, color: t.danger }}>{problem}</div>}
          </div>
        )}

        {settings?.updated_at && (
          <div style={{ fontSize: 12, color: t.textHint, marginTop: 14 }}>
            마지막 변경: {formatKst(settings.updated_at)} · {settings.updated_by_email ?? '-'}
            {settings.last_reason ? ` · 사유: ${settings.last_reason}` : ''}
          </div>
        )}
      </div>

      {confirming && (
        <ConfirmModal t={t} saving={update.isPending} onClose={() => setConfirming(false)} onConfirm={save} />
      )}
      {showHistory && <HistoryModal t={t} onClose={() => setShowHistory(false)} />}
      {toast && <Toast message={toast.message} type={toast.type} dark={dark} onDone={() => setToast(null)} />}
    </div>
  );
}
