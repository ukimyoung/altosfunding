// 운영 관리 > 원화 입출금 설정 > 출금 탭 — 원화(KRW) 출금 사용 여부, 이용 대상, 차감율·수수료, 한도, 변경 이력.
// Core: GET/PUT /api/v1/admin/krw-withdrawal/settings, GET .../settings/history
// 기준 환율(자동 업비트·수동)은 입금 탭 설정(KRW_DEPOSIT)을 같이 쓴다. 이 탭에서 바꿔도 입금 설정에 저장된다.
import { useCallback, useEffect, useMemo, useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { Banknote, Check, History, RefreshCw, Settings2, TrendingDown } from 'lucide-react';
import { useAppShell } from '../../layouts/AppShell';
import { Toast } from '../../components/shared/Toast';
import { apiErrorMessage, formatKst } from '../../../api/affiliate';
import {
  getKrwWithdrawalSettings,
  listKrwWithdrawalSettingsHistory,
  updateKrwWithdrawalSettings,
} from '../../../api/krwWithdrawal';
import { getKrwDepositSettings, refreshKrwRate, updateKrwDepositSettings } from '../../../api/krwDeposit';
import type { KrwDepositSettings, KrwRateMode } from '../../../api/krwDeposit';
import type {
  KrwWithdrawalHistoryItem,
  KrwWithdrawalOverview,
  KrwWithdrawalSettings,
} from '../../../api/krwWithdrawal';

type ToastType = 'success' | 'warning';

type Draft = {
  rate_mode: KrwRateMode;
  manual_rate: string;
  enabled: boolean;
  eligibility: KrwWithdrawalSettings['eligibility'];
  markdown_pct: string;
  fee_pct: string;
  min_usdt: string;
  max_usdt: string;
  daily_max_usdt: string;
  round_unit: string;
  notice: string;
};

const numText = (value: number | null | undefined) => (value === null || value === undefined ? '' : String(value));

const toDraft = (s: KrwWithdrawalSettings, base: KrwDepositSettings | null): Draft => ({
  rate_mode: base?.rate_mode ?? 'AUTO',
  manual_rate: numText(base?.manual_rate),
  enabled: s.enabled,
  eligibility: s.eligibility,
  markdown_pct: numText(s.markdown_pct),
  fee_pct: numText(s.fee_pct),
  min_usdt: numText(s.min_usdt),
  max_usdt: numText(s.max_usdt),
  daily_max_usdt: numText(s.daily_max_usdt),
  round_unit: numText(s.round_unit),
  notice: s.notice,
});

const optionalNumber = (value: string) => (value.trim() === '' ? null : Number(value));

const fromDraft = (d: Draft): KrwWithdrawalSettings => ({
  enabled: d.enabled,
  eligibility: d.eligibility,
  markdown_pct: Number(d.markdown_pct || 0),
  fee_pct: Number(d.fee_pct || 0),
  min_usdt: Number(d.min_usdt),
  max_usdt: optionalNumber(d.max_usdt),
  daily_max_usdt: optionalNumber(d.daily_max_usdt),
  round_unit: Number(d.round_unit) as KrwWithdrawalSettings['round_unit'],
  notice: d.notice.trim(),
});

const LABELS: Record<keyof KrwWithdrawalSettings, string> = {
  enabled: '사용 여부',
  eligibility: '이용 대상',
  markdown_pct: '차감율',
  fee_pct: '수수료율',
  min_usdt: '1회 최소',
  max_usdt: '1회 최대',
  daily_max_usdt: '하루 최대',
  round_unit: '내림 단위',
  notice: '안내 문구',
};

const changedLabels = (a: KrwWithdrawalSettings, b: KrwWithdrawalSettings) =>
  (Object.keys(LABELS) as (keyof KrwWithdrawalSettings)[])
    .filter((key) => JSON.stringify(a[key]) !== JSON.stringify(b[key]))
    .map((key) => LABELS[key]);

// 기준 환율 설정(입금 설정에 저장)
type RateSettings = { rate_mode: KrwRateMode; manual_rate: number | null };
const rateFromDraft = (d: Draft): RateSettings => ({ rate_mode: d.rate_mode, manual_rate: optionalNumber(d.manual_rate) });
const rateChangedLabels = (base: KrwDepositSettings, next: RateSettings) => [
  ...(base.rate_mode !== next.rate_mode ? ['환율 방식'] : []),
  ...(base.manual_rate !== next.manual_rate ? ['수동 환율'] : []),
];

const won = (value: number | null | undefined) =>
  value === null || value === undefined ? '-' : `${value.toLocaleString('ko-KR', { maximumFractionDigits: 2 })}원`;
const usdt = (value: number | null | undefined) =>
  value === null || value === undefined ? '제한 없음' : `${value.toLocaleString('en-US', { maximumFractionDigits: 2 })} USDT`;

export function KrwWithdrawalSettingsPanel() {
  const { dark } = useAppShell();
  const [overview, setOverview] = useState<KrwWithdrawalOverview | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [depositBase, setDepositBase] = useState<KrwDepositSettings | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [reason, setReason] = useState('');
  const [history, setHistory] = useState<KrwWithdrawalHistoryItem[]>([]);
  const [saving, setSaving] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [toast, setToast] = useState<{ message: string; type: ToastType } | null>(null);
  const showToast = useCallback((message: string, type: ToastType = 'success') => setToast({ message, type }), []);

  const loadHistory = useCallback(() => {
    listKrwWithdrawalSettingsHistory(1, 50)
      .then((res) => setHistory(res.items))
      .catch((error) => showToast(apiErrorMessage(error, '변경 이력을 불러오지 못했습니다.'), 'warning'));
  }, [showToast]);

  useEffect(() => {
    Promise.all([getKrwWithdrawalSettings(), getKrwDepositSettings()])
      .then(([res, dep]) => {
        setOverview(res);
        setDepositBase(dep.settings);
        setDraft(toDraft(res.settings, dep.settings));
      })
      .catch((error) => showToast(apiErrorMessage(error, '원화 출금 설정을 불러오지 못했습니다.'), 'warning'));
    loadHistory();
  }, [loadHistory, showToast]);

  const t = {
    surface: dark ? '#0F1829' : '#ffffff',
    surface2: dark ? '#1A2035' : '#F4F5F7',
    border: dark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.09)',
    border2: dark ? 'rgba(255,255,255,0.14)' : 'rgba(0,0,0,0.14)',
    text: dark ? '#E8EAF0' : '#1A1A1A',
    textSec: dark ? '#8B8FA8' : '#4A4A58',
    textHint: dark ? '#5A6080' : '#A0A0AA',
    accent: '#7C6AF7',
    accentBg: dark ? 'rgba(124,106,247,0.12)' : 'rgba(124,106,247,0.08)',
    green: '#16A34A',
    amber: '#D97706',
    red: '#DC2626',
  };
  const card: CSSProperties = { background: t.surface, borderRadius: 14, border: `1px solid ${t.border}`, padding: '20px 24px' };
  const field: CSSProperties = {
    width: '100%', height: 38, padding: '0 12px', borderRadius: 8, border: `1px solid ${t.border2}`,
    background: t.surface2, color: t.text, fontSize: 13, boxSizing: 'border-box', outline: 'none',
  };
  const labelStyle: CSSProperties = { fontSize: 12, fontWeight: 500, color: t.textSec, marginBottom: 6 };
  const hint: CSSProperties = { fontSize: 11, color: t.textHint, marginTop: 4, lineHeight: 1.5 };

  const pending = useMemo(() => (draft ? fromDraft(draft) : null), [draft]);
  const pendingRate = useMemo(() => (draft ? rateFromDraft(draft) : null), [draft]);
  const rateChanges = useMemo(
    () => (depositBase && pendingRate ? rateChangedLabels(depositBase, pendingRate) : []),
    [depositBase, pendingRate],
  );
  const withdrawalChanges = useMemo(
    () => (overview && pending ? changedLabels(overview.settings, pending) : []),
    [overview, pending],
  );
  const changes = useMemo(() => [...rateChanges, ...withdrawalChanges], [rateChanges, withdrawalChanges]);

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((prev) => (prev ? { ...prev, [key]: value } : prev));

  const sectionTitle = (icon: ReactNode, title: string) => (
    <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 16 }}>
      <div style={{ width: 30, height: 30, borderRadius: 8, background: t.accentBg, color: t.accent, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>{icon}</div>
      <div style={{ fontSize: 14, fontWeight: 600, color: t.text }}>{title}</div>
    </div>
  );

  const segmented = <V extends string>(value: V, options: { value: V; label: string }[], onChange: (v: V) => void) => (
    <div style={{ display: 'flex', gap: 6 }}>
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            type="button"
            onClick={() => onChange(opt.value)}
            style={{
              flex: 1, height: 36, borderRadius: 8, fontSize: 13, fontWeight: active ? 600 : 500, cursor: 'pointer',
              border: `1px solid ${active ? t.accent : t.border2}`, background: active ? t.accentBg : t.surface2,
              color: active ? t.accent : t.textSec,
            }}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );

  const unitInput = (key: keyof Draft, unit: string, placeholder?: string) => (
    <div style={{ position: 'relative' }}>
      <input
        type="number"
        min={0}
        step="any"
        value={draft ? String(draft[key]) : ''}
        placeholder={placeholder}
        onChange={(e) => set(key, e.target.value as never)}
        style={{ ...field, paddingRight: 52 }}
      />
      <span style={{ position: 'absolute', right: 12, top: 11, fontSize: 12, color: t.textHint }}>{unit}</span>
    </div>
  );

  const validate = (): string | null => {
    if (!draft) return '설정을 불러오는 중입니다.';
    if (changes.length === 0) return '바뀐 항목이 없습니다.';
    if (draft.rate_mode === 'MANUAL' && !(Number(draft.manual_rate) > 0)) return '수동 환율을 입력하세요.';
    if (draft.min_usdt.trim() === '' || !(Number(draft.min_usdt) > 0)) return '1회 최소 금액을 입력하세요.';
    if (!reason.trim()) return '변경 사유를 입력하세요.';
    return null;
  };

  const handleSubmit = () => {
    const error = validate();
    if (error) {
      showToast(error, 'warning');
      return;
    }
    setConfirmOpen(true);
  };

  const handleConfirm = async () => {
    if (!pending || !pendingRate || !depositBase) return;
    setSaving(true);
    const why = reason.trim();
    let base = depositBase;
    try {
      // 기준 환율은 입금 설정에 저장(입금·출금 같이 씀)
      if (rateChanges.length) {
        base = (await updateKrwDepositSettings({ ...depositBase, ...pendingRate }, why)).settings;
        setDepositBase(base);
      }
    } catch (error) {
      showToast(apiErrorMessage(error, '기준 환율 저장에 실패했습니다.'), 'warning');
      setSaving(false);
      setConfirmOpen(false);
      return;
    }
    (withdrawalChanges.length ? updateKrwWithdrawalSettings(pending, why) : getKrwWithdrawalSettings())
      .then((res) => {
        setOverview(res);
        setDraft(toDraft(res.settings, base));
        setReason('');
        loadHistory();
        showToast(withdrawalChanges.length ? '원화 출금 설정을 저장했습니다.' : '기준 환율을 저장했습니다. 원화 입금에도 같이 적용됩니다.', 'success');
      })
      .catch((error) =>
        showToast(
          apiErrorMessage(error, rateChanges.length ? '기준 환율은 저장했지만 출금 설정 저장에 실패했습니다.' : '원화 출금 설정 저장에 실패했습니다.'),
          'warning',
        ),
      )
      .finally(() => {
        setSaving(false);
        setConfirmOpen(false);
      });
  };

  const handleRefresh = () => {
    setRefreshing(true);
    refreshKrwRate()
      .then(() => getKrwWithdrawalSettings())
      .then((res) => {
        setOverview(res);
        showToast('기준 환율을 새로 받았습니다.');
      })
      .catch((error) => showToast(apiErrorMessage(error, '기준 환율을 받지 못했습니다.'), 'warning'))
      .finally(() => setRefreshing(false));
  };

  const rate = overview?.rate;
  const example = overview?.example;
  const saved = overview?.settings;
  const statusBadge = (ok: boolean, okText: string, badText: string) => (
    <span style={{ display: 'inline-flex', padding: '3px 9px', borderRadius: 999, fontSize: 11, fontWeight: 600, background: ok ? 'rgba(22,163,74,.1)' : 'rgba(217,119,6,.1)', color: ok ? t.green : t.amber }}>
      {ok ? okText : badText}
    </span>
  );
  const th: CSSProperties = { padding: '10px 12px', textAlign: 'left', fontSize: 11, fontWeight: 600, color: t.textSec, borderBottom: `1px solid ${t.border}`, whiteSpace: 'nowrap' };
  const td: CSSProperties = { padding: '11px 12px', fontSize: 12, color: t.text, borderBottom: `1px solid ${t.border}`, verticalAlign: 'top' };
  const grid2: CSSProperties = { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 };
  const row = (label: string, value: ReactNode, strong = false) => (
    <div style={{ display: 'flex', justifyContent: 'space-between', color: t.textSec, ...(strong ? { borderTop: `1px solid ${t.border}`, marginTop: 6, paddingTop: 6, fontWeight: 700 } : {}) }}>
      <span style={strong ? { color: t.text } : undefined}>{label}</span>
      <span style={{ color: strong ? t.accent : t.text }}>{value}</span>
    </div>
  );

  return (
    <div>
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 380px', gap: 20, alignItems: 'start' }}>
        {/* 설정 폼 */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={card}>
            {sectionTitle(<Settings2 size={16} />, '사용 여부·이용 대상')}
            <div style={grid2}>
              <div>
                <div style={labelStyle}>원화 출금</div>
                {segmented(draft?.enabled ? 'on' : 'off', [{ value: 'on', label: '사용' }, { value: 'off', label: '사용 안 함' }], (v) => set('enabled', v === 'on'))}
                <div style={hint}>사용 안 함이면 회원 출금 화면에 원화 출금이 보이지 않습니다. 원화 입금과 따로 켜고 끕니다.</div>
              </div>
              <div>
                <div style={labelStyle}>이용 대상</div>
                {segmented(draft?.eligibility ?? 'ALL', [{ value: 'ALL', label: '전체 회원' }, { value: 'KYC_APPROVED', label: 'KYC 완료 회원만' }], (v) => set('eligibility', v))}
                <div style={hint}>USDT 출금에도 같은 이용 대상이 적용됩니다 (원화 출금을 사용 안 함으로 해도 적용).</div>
              </div>
            </div>
          </div>

          <div style={card}>
            {sectionTitle(<TrendingDown size={16} />, '환율·수수료')}
            <div style={{ ...grid2, marginBottom: 14 }}>
              <div>
                <div style={labelStyle}>환율 방식</div>
                {segmented(draft?.rate_mode ?? 'AUTO', [{ value: 'AUTO', label: '자동 (업비트 USDT/KRW)' }, { value: 'MANUAL', label: '수동 입력' }], (v) => set('rate_mode', v))}
                <div style={hint}>자동은 30분마다 업비트 현재가를 받습니다(실패하면 1분 뒤 다시 시도). 40분 넘게 못 받으면 원화 입금·출금 신청을 막습니다. 오른쪽 버튼으로 바로 받을 수도 있습니다.</div>
              </div>
              <div>
                <div style={labelStyle}>수동 환율 (1 USDT당){draft?.rate_mode === 'MANUAL' && <span style={{ color: t.red }}> *</span>}</div>
                {unitInput('manual_rate', '원', draft?.rate_mode === 'MANUAL' ? '예: 1470' : '수동 방식에서만 사용')}
                <div style={hint}>수동 방식일 때 기준 환율로 씁니다. 바뀌지 않으면 시세와 벌어질 수 있습니다.</div>
              </div>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 14 }}>
              <div>
                <div style={labelStyle}>차감율</div>
                {unitInput('markdown_pct', '%', '0.5')}
                <div style={hint}>적용 환율 = 기준 환율 × (1 − 차감율)</div>
              </div>
              <div>
                <div style={labelStyle}>수수료율</div>
                {unitInput('fee_pct', '%', '0')}
                <div style={hint}>환산 원화에서 빼고 보냅니다.</div>
              </div>
              <div>
                <div style={labelStyle}>원화 내림 단위</div>
                <select value={draft?.round_unit ?? '1'} onChange={(e) => set('round_unit', e.target.value)} style={field}>
                  <option value="1">1원</option>
                  <option value="10">10원</option>
                  <option value="100">100원</option>
                </select>
              </div>
            </div>
            <div style={{ ...hint, marginTop: 10, color: rateChanges.length ? t.amber : t.textHint }}>
              환율 방식·수동 환율은 입금 탭과 같은 설정입니다. 여기서 바꾸면 원화 입금 환율도 같이 바뀌고, 입금 탭 변경 이력에도 남습니다. 받을 원화는 신청하는 순간 고정됩니다.
            </div>
          </div>

          <div style={card}>
            {sectionTitle(<Banknote size={16} />, '금액 한도')}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 14 }}>
              <div>
                <div style={labelStyle}>1회 최소 <span style={{ color: t.red }}>*</span></div>
                {unitInput('min_usdt', 'USDT', '10')}
                <div style={hint}>USDT 출금에도 같은 최소 금액이 적용됩니다 (원화 출금을 사용 안 함으로 해도 적용).</div>
              </div>
              <div>
                <div style={labelStyle}>1회 최대</div>
                {unitInput('max_usdt', 'USDT', '제한 없음')}
              </div>
              <div>
                <div style={labelStyle}>회원당 하루 최대</div>
                {unitInput('daily_max_usdt', 'USDT', '제한 없음')}
              </div>
            </div>
            <div style={hint}>최대·하루 최대는 비우면 제한이 없습니다. 하루는 한국 시간 0시~24시입니다.</div>
          </div>

          <div style={card}>
            {sectionTitle(<Settings2 size={16} />, '출금 안내 문구')}
            <textarea
              value={draft?.notice ?? ''}
              onChange={(e) => set('notice', e.target.value)}
              rows={4}
              placeholder={'예: 회원 본인 명의 계좌로만 보내 드립니다.\n평일 09:00~18:00에 처리하며, 그 외 시간 신청은 다음 영업일에 처리됩니다.'}
              style={{ ...field, height: 'auto', padding: '8px 12px', resize: 'vertical', fontFamily: 'inherit', lineHeight: 1.6 }}
            />
            <div style={hint}>회원의 원화 출금 화면 유의사항에 한 줄씩 표시됩니다.</div>
          </div>

          <div style={card}>
            <div style={labelStyle}>변경 사유 <span style={{ color: t.red }}>*</span></div>
            <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={2} placeholder="변경 사유를 입력하세요" style={{ ...field, height: 'auto', padding: '8px 12px', resize: 'vertical', fontFamily: 'inherit' }} />
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginTop: 14 }}>
              <div style={{ fontSize: 12, color: changes.length ? t.accent : t.textHint }}>
                {changes.length ? `바뀐 항목: ${changes.join(', ')}` : '바뀐 항목이 없습니다.'}
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  type="button"
                  disabled={saving || changes.length === 0}
                  onClick={() => saved && setDraft(toDraft(saved, depositBase))}
                  style={{ height: 38, padding: '0 16px', borderRadius: 8, border: `1px solid ${t.border2}`, background: t.surface2, color: t.textSec, fontSize: 13, cursor: changes.length ? 'pointer' : 'not-allowed', opacity: changes.length ? 1 : 0.6 }}
                >
                  되돌리기
                </button>
                <button
                  type="button"
                  onClick={handleSubmit}
                  disabled={saving}
                  style={{ height: 38, padding: '0 22px', borderRadius: 8, border: 'none', background: t.accent, color: '#fff', fontSize: 13, fontWeight: 600, cursor: saving ? 'not-allowed' : 'pointer', opacity: saving ? 0.65 : 1 }}
                >
                  {saving ? '저장 중' : '설정 저장'}
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* 현재 상태·환율 */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16, position: 'sticky', top: 20 }}>
          <div style={card}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }}>
              <div style={{ fontSize: 14, fontWeight: 600, color: t.text }}>현재 적용 상태</div>
              {saved && statusBadge(saved.enabled, '사용 중', '사용 안 함')}
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '96px 1fr', rowGap: 8, fontSize: 12 }}>
              <div style={{ color: t.textHint }}>이용 대상</div>
              <div style={{ color: t.text }}>{saved ? (saved.eligibility === 'ALL' ? '전체 회원' : 'KYC 완료 회원만') : '-'}</div>
              <div style={{ color: t.textHint }}>금액 한도</div>
              <div style={{ color: t.text }}>{saved ? `${usdt(saved.min_usdt)} ~ ${usdt(saved.max_usdt)}` : '-'}</div>
              <div style={{ color: t.textHint }}>하루 최대</div>
              <div style={{ color: t.text }}>{saved ? usdt(saved.daily_max_usdt) : '-'}</div>
              <div style={{ color: t.textHint }}>수수료율</div>
              <div style={{ color: t.text }}>{saved ? `${saved.fee_pct}%` : '-'}</div>
            </div>
          </div>

          <div style={card}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }}>
              <div style={{ fontSize: 14, fontWeight: 600, color: t.text }}>출금 환율</div>
              {rate && statusBadge(rate.available, '견적 가능', rate.mode === 'AUTO' ? '자동 환율 없음·오래됨' : '수동 환율 없음')}
            </div>
            <div style={{ fontSize: 12, color: t.textHint, marginBottom: 4 }}>출금 적용 환율 (1 USDT)</div>
            <div style={{ fontSize: 30, fontWeight: 700, color: t.accent, fontFamily: "'DM Mono',monospace" }}>{won(rate?.applied_rate)}</div>
            <div style={{ display: 'grid', gridTemplateColumns: '96px 1fr', rowGap: 8, fontSize: 12, marginTop: 14 }}>
              <div style={{ color: t.textHint }}>기준 환율</div>
              <div style={{ color: t.text }}>{won(rate?.base_rate)} {rate?.mode === 'MANUAL' ? '(수동)' : '(업비트)'}</div>
              <div style={{ color: t.textHint }}>차감율</div>
              <div style={{ color: t.text }}>{saved ? `${saved.markdown_pct}%` : '-'}</div>
              <div style={{ color: t.textHint }}>업비트 현재가</div>
              <div style={{ color: t.text }}>
                {won(rate?.auto.rate)}
                <div style={{ color: rate?.auto.stale ? t.amber : t.textHint, marginTop: 2 }}>
                  {rate?.auto.fetched_at ? `${formatKst(rate.auto.fetched_at, true)} (GMT+9) 받음` : '아직 받은 값이 없습니다'}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={handleRefresh}
              disabled={refreshing}
              style={{ marginTop: 14, width: '100%', height: 34, borderRadius: 8, border: `1px solid ${t.border2}`, background: t.surface2, color: t.textSec, fontSize: 12, cursor: refreshing ? 'not-allowed' : 'pointer', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 6 }}
            >
              <RefreshCw size={13} /> {refreshing ? '받는 중' : '업비트 환율 지금 받기'}
            </button>
          </div>

          <div style={card}>
            <div style={{ fontSize: 14, fontWeight: 600, color: t.text, marginBottom: 12 }}>계산 예시 (저장된 설정)</div>
            {example ? (
              <div style={{ fontSize: 12, lineHeight: 1.9 }}>
                {row('출금 금액', `${example.usdt.toLocaleString('en-US')} USDT`)}
                {row('환산 원화', won(example.converted_krw))}
                {row(`수수료 (${saved?.fee_pct ?? 0}%)`, `− ${won(example.fee_krw)}`)}
                {example.rounding_krw > 0 && row(`끝전 (${saved?.round_unit ?? 1}원 미만 내림)`, `− ${won(example.rounding_krw)}`)}
                {row('회원이 받을 원화', won(example.payout_krw), true)}
              </div>
            ) : (
              <div style={{ fontSize: 12, color: t.textHint }}>환율이 없어 계산할 수 없습니다.</div>
            )}
          </div>
        </div>
      </div>

      <div style={{ ...card, marginTop: 20 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14 }}>
          <History size={16} color={t.accent} />
          <div style={{ fontSize: 14, fontWeight: 600, color: t.text }}>변경 이력</div>
        </div>
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 720 }}>
            <thead>
              <tr>{['변경 시각 (GMT+9)', '바뀐 항목', '사유', '변경자'].map((h) => <th key={h} style={th}>{h}</th>)}</tr>
            </thead>
            <tbody>
              {history.map((item) => (
                <tr key={item.id}>
                  <td style={{ ...td, whiteSpace: 'nowrap', color: t.textSec }}>{formatKst(item.changed_at)}</td>
                  <td style={td}>{item.changes.join(', ') || '-'}</td>
                  <td style={{ ...td, color: t.textSec, maxWidth: 360 }}>{item.reason ?? '-'}</td>
                  <td style={{ ...td, color: t.textSec, whiteSpace: 'nowrap' }}>{item.admin_email ?? '-'}</td>
                </tr>
              ))}
              {history.length === 0 && (
                <tr><td colSpan={4} style={{ ...td, textAlign: 'center', color: t.textHint, padding: 32 }}>변경 이력이 없습니다.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {confirmOpen && (
        <div onClick={() => !saving && setConfirmOpen(false)} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 }}>
          <div onClick={(e) => e.stopPropagation()} style={{ width: 440, background: t.surface, borderRadius: 12, border: `1px solid ${t.border}`, padding: 24 }}>
            <div style={{ fontSize: 15, fontWeight: 600, color: t.text, marginBottom: 8 }}>원화 출금 설정 저장</div>
            <div style={{ fontSize: 13, color: t.textSec, lineHeight: 1.7, marginBottom: 12 }}>
              바뀐 항목: <b style={{ color: t.text }}>{changes.join(', ')}</b>
            </div>
            {rateChanges.length > 0 && (
              <div style={{ fontSize: 12, color: t.amber, background: 'rgba(217,119,6,.08)', borderRadius: 8, padding: '10px 12px', lineHeight: 1.6, marginBottom: 12 }}>
                환율 방식·수동 환율은 원화 입금에도 같이 적용됩니다.
              </div>
            )}
            {pending?.enabled && !saved?.enabled && (
              <div style={{ fontSize: 12, color: t.amber, background: 'rgba(217,119,6,.08)', borderRadius: 8, padding: '10px 12px', lineHeight: 1.6, marginBottom: 12 }}>
                저장하면 회원 출금 화면에 원화 출금이 열립니다. 법률·은행 확인이 끝났는지 확인하세요.
              </div>
            )}
            <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 8 }}>
              <button type="button" onClick={() => setConfirmOpen(false)} disabled={saving} style={{ height: 36, padding: '0 16px', borderRadius: 8, border: 'none', background: t.surface2, color: t.textSec, fontSize: 13, cursor: 'pointer' }}>취소</button>
              <button type="button" onClick={() => void handleConfirm()} disabled={saving} style={{ height: 36, padding: '0 18px', borderRadius: 8, border: 'none', background: t.accent, color: '#fff', fontSize: 13, fontWeight: 600, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 6 }}><Check size={14} /> 저장</button>
            </div>
          </div>
        </div>
      )}

      {toast && <Toast message={toast.message} type={toast.type} dark={dark} onDone={() => setToast(null)} />}
    </div>
  );
}
