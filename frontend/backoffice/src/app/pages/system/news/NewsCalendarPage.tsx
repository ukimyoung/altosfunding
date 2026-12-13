// 운영 관리 > 뉴스 발표 일정 (펀디드 뉴스 거래 점검, 2026-12-14 사용자 결정)
// - 관리자가 매주 Forex Factory 주간 내보내기 파일(JSON·XML)을 올리고 그 주 일정을 확인한다 (유료 API·자동 수집 없음).
// - 대상 지표의 발표 시각 전후(기본 5분)에 관련 종목을 체결하면 펀디드 출금 점검에 걸린다 (점검은 3단계).
// - 회원 웹에는 보이지 않는다.
import { useState } from 'react';
import { Settings2 } from 'lucide-react';
import { useAppShell } from '../../../layouts/AppShell';
import { Toast } from '../../../components/shared/Toast';
import { apiErrorMessage, formatKst } from '../../../../api/affiliate';
import { useNewsSettingsHistoryQuery, useNewsSettingsQuery, useUpdateNewsSettingsMutation } from '../../../queries/newsCalendar';
import { useCan } from '../../../queries/permissions';
import { WeeksTab } from './WeeksTab';
import { EventTypesTab, ImportsTab, SymbolsTab } from './SetupTabs';
import { EmptyRow, Label, Modal, Pager, ReasonField, buttonStyle, inputStyle, minutes, tdStyle, theme, thStyle } from './shared';
import type { Theme, ToastState } from './shared';

type Tab = 'weeks' | 'types' | 'symbols' | 'imports';
const TABS: { id: Tab; label: string }[] = [
  { id: 'weeks', label: '주간 일정' },
  { id: 'types', label: '대상 지표' },
  { id: 'symbols', label: '종목 매핑' },
  { id: 'imports', label: '올리기 기록' },
];

function SettingsModal({ t, canUpdate, onClose, onToast }: { t: Theme; canUpdate: boolean; onClose: () => void; onToast: (toast: ToastState) => void }) {
  const settings = useNewsSettingsQuery();
  const update = useUpdateNewsSettingsMutation();
  const [page, setPage] = useState(1);
  const history = useNewsSettingsHistoryQuery(page, true);
  const [before, setBefore] = useState(String((settings.data?.before_seconds ?? 300) / 60));
  const [after, setAfter] = useState(String((settings.data?.after_seconds ?? 300) / 60));
  const [reason, setReason] = useState('');
  const toSeconds = (v: string) => Math.round(Number(v) * 60);
  const valid = (v: string) => v.trim() !== '' && Number.isFinite(Number(v)) && toSeconds(v) >= 0 && toSeconds(v) <= 3600;
  const changed = settings.data && (toSeconds(before) !== settings.data.before_seconds || toSeconds(after) !== settings.data.after_seconds);
  const disabled = update.isPending || !valid(before) || !valid(after) || !changed || !reason.trim();
  const td = tdStyle(t);

  const save = () =>
    update.mutate(
      { before_seconds: toSeconds(before), after_seconds: toSeconds(after), reason: reason.trim() },
      {
        onSuccess: () => {
          setReason('');
          onToast({ message: '제한 시간을 저장했습니다.', type: 'success' });
        },
        onError: (error) => onToast({ message: apiErrorMessage(error, '저장에 실패했습니다.'), type: 'warning' }),
      },
    );

  return (
    <Modal t={t} width={640} title="제한 시간 설정" onClose={onClose}>
      <div style={{ fontSize: 12, color: t.textSec, lineHeight: 1.7, marginBottom: 16 }}>
        발표 시각 전후 이 시간 안에 관련 종목 체결(진입·청산·손절·익절·대기 주문 체결 모두)이 있으면 출금 점검에 걸립니다.
        경계(정확히 5분)도 포함합니다. 바꾼 값은 앞으로 하는 점검부터 적용됩니다.
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 14 }}>
        <div>
          <Label t={t} required>발표 전 (분)</Label>
          <input type="number" min={0} max={60} step={0.5} value={before} disabled={!canUpdate} onChange={(e) => setBefore(e.target.value)} style={inputStyle(t)} />
        </div>
        <div>
          <Label t={t} required>발표 후 (분)</Label>
          <input type="number" min={0} max={60} step={0.5} value={after} disabled={!canUpdate} onChange={(e) => setAfter(e.target.value)} style={inputStyle(t)} />
        </div>
      </div>
      {canUpdate && (
        <>
          <ReasonField t={t} value={reason} onChange={setReason} />
          <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 12 }}>
            <button type="button" disabled={disabled} onClick={save} style={buttonStyle(t, 'primary', disabled)}>{update.isPending ? '저장 중' : '저장'}</button>
          </div>
        </>
      )}
      <div style={{ fontSize: 13, fontWeight: 600, color: t.text, margin: '20px 0 8px' }}>변경 이력</div>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ background: t.surface2 }}>
            {['일시 (KST)', '변경', '처리자', '사유'].map((h) => <th key={h} style={thStyle(t)}>{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {(history.data?.items ?? []).map((h) => (
            <tr key={h.id}>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>{formatKst(h.changed_at)}</td>
              <td style={td}>
                {h.old_value ? `전 ${minutes(h.old_value.before_seconds)}·후 ${minutes(h.old_value.after_seconds)} → ` : ''}
                전 {minutes(h.new_value.before_seconds)}·후 {minutes(h.new_value.after_seconds)}
              </td>
              <td style={td}>{h.admin_email ?? '-'}</td>
              <td style={td}>{h.reason ?? '-'}</td>
            </tr>
          ))}
          {!history.isLoading && !history.data?.items.length && <EmptyRow t={t} colSpan={4}>변경 이력이 없습니다.</EmptyRow>}
        </tbody>
      </table>
      <Pager t={t} page={page} pages={history.data?.pages ?? 1} onChange={setPage} />
    </Modal>
  );
}

export function NewsCalendarPage() {
  const { dark } = useAppShell();
  const t = theme(dark);
  const { can } = useCan();
  const canUpdate = can('news_calendar.update');
  const settings = useNewsSettingsQuery();
  const [tab, setTab] = useState<Tab>('weeks');
  const [showSettings, setShowSettings] = useState(false);
  const [toast, setToast] = useState<ToastState>(null);

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: '100%' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 16, marginBottom: 20 }}>
        <div>
          <h1 style={{ fontSize: 24, fontWeight: 700, color: t.text, margin: 0 }}>뉴스 발표 일정</h1>
          <div style={{ fontSize: 13, color: t.textSec, marginTop: 6, lineHeight: 1.6 }}>
            펀디드 계좌 출금 때 주요 지표 발표 전후 거래를 점검하는 데 쓰는 일정입니다. 챌린지 계좌는 점검하지 않고, 회원 화면에는 보이지 않습니다.
          </div>
        </div>
        <button type="button" onClick={() => setShowSettings(true)} style={buttonStyle(t, 'outline')}>
          <Settings2 size={14} />
          제한 시간: 발표 전 {minutes(settings.data?.before_seconds ?? 300)} · 후 {minutes(settings.data?.after_seconds ?? 300)}
        </button>
      </div>
      <div style={{ display: 'flex', gap: 4, borderBottom: `1px solid ${t.border}`, marginBottom: 16 }}>
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            style={{
              background: 'none', border: 'none', cursor: 'pointer', padding: '10px 16px', fontSize: 13,
              fontWeight: tab === item.id ? 600 : 500, color: tab === item.id ? t.accent : t.textSec,
              borderBottom: `2px solid ${tab === item.id ? t.accent : 'transparent'}`, marginBottom: -1,
            }}
          >
            {item.label}
          </button>
        ))}
      </div>
      {tab === 'weeks' && <WeeksTab t={t} canUpdate={canUpdate} onToast={setToast} />}
      {tab === 'types' && <EventTypesTab t={t} canUpdate={canUpdate} onToast={setToast} />}
      {tab === 'symbols' && <SymbolsTab t={t} canUpdate={canUpdate} onToast={setToast} />}
      {tab === 'imports' && <ImportsTab t={t} />}
      {showSettings && <SettingsModal t={t} canUpdate={canUpdate} onClose={() => setShowSettings(false)} onToast={setToast} />}
      {toast && <Toast message={toast.message} type={toast.type} dark={dark} onDone={() => setToast(null)} />}
    </div>
  );
}
