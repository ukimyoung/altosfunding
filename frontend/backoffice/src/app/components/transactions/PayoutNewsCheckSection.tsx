// 펀디드 수익 출금: 뉴스 거래 점검 결과 (2026-12-14 사용자 결정)
// 출금 신청 때 '지난 지급 완료(첫 출금은 발급) ~ 신청 시각' 거래를 발표 일정과 대조한 결과를 보여 준다.
// 걸려도 승인을 막지 않는다. 관리자가 승인(전액)·거절(계좌 정지)·'걸린 거래 수익 빼고 지급' 중에서 고른다.
import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock, RefreshCw } from 'lucide-react';
import { apiErrorMessage } from '../../../api/affiliate';
import type { PayoutExcludePreview, PayoutNewsCheck, PayoutNewsHit } from '../../../api/payout';
import { usePayoutNewsCheckQuery, useRecheckPayoutNewsMutation } from '../../queries/payout';
import { formatKstDateTime, formatUsdMoney } from '../../utils/utils';

type Theme = { surface: string; surface2: string; border: string; text: string; textSec: string; textHint: string; accent: string };

const RED = '#DC2626';
const GREEN = '#16A34A';
const AMBER = '#D97706';

const minutesText = (seconds: number) => (seconds % 60 === 0 ? `${seconds / 60}분` : `${seconds}초`);

/** 체결 − 발표 (초) → '발표 2분 30초 전' */
const offsetText = (seconds: number) => {
  if (seconds === 0) return '발표 시각';
  const abs = Math.abs(seconds);
  const m = Math.floor(abs / 60);
  const s = abs % 60;
  const text = m ? (s ? `${m}분 ${s}초` : `${m}분`) : `${s}초`;
  return `발표 ${text} ${seconds < 0 ? '전' : '후'}`;
};

export function newsCheckBadge(check: { status: string; hit_trades_count: number; complete: boolean | null } | null | undefined) {
  if (!check) return null;
  if (check.status === 'WAITING') return { label: '뉴스 점검 중', color: AMBER, bg: 'rgba(217,119,6,0.1)' };
  if (check.status === 'HITS') return { label: `뉴스 거래 ${check.hit_trades_count}건`, color: RED, bg: 'rgba(220,38,38,0.1)' };
  if (check.complete === false) return { label: '뉴스 점검 불완전', color: AMBER, bg: 'rgba(217,119,6,0.1)' };
  return null;
}

/** 거래별로 묶기 (한 거래가 진입·청산 또는 여러 발표에 걸릴 수 있음) */
function groupByTrade(hits: PayoutNewsHit[]) {
  const map = new Map<number, PayoutNewsHit[]>();
  for (const h of hits) map.set(h.mt4_order, [...(map.get(h.mt4_order) ?? []), h]);
  return [...map.entries()].map(([order, rows]) => ({ order, rows }));
}

function Summary({ t, check }: { t: Theme; check: PayoutNewsCheck }) {
  const cells: [string, string][] = [
    ['점검 기간 (KST)', `${formatKstDateTime(check.period_from)} ~ ${formatKstDateTime(check.period_to)}`],
    ['제한 시간', `발표 전 ${minutesText(check.before_seconds)} · 후 ${minutesText(check.after_seconds)}`],
    ['기간 안 대상 발표', `${check.events_count}건`],
    ['기간 안 거래', `${check.trades_count}건`],
  ];
  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginBottom: 12 }}>
      {cells.map(([label, value]) => (
        <div key={label} style={{ padding: '8px 10px', borderRadius: 8, background: t.surface2 }}>
          <div style={{ fontSize: 10, color: t.textHint, marginBottom: 2 }}>{label}</div>
          <div style={{ fontSize: 12, color: t.text }}>{value}</div>
        </div>
      ))}
    </div>
  );
}

function HitsTable({ t, hits }: { t: Theme; hits: PayoutNewsHit[] }) {
  const th = { textAlign: 'left' as const, padding: '6px 8px', fontSize: 10, fontWeight: 600, color: t.textHint, whiteSpace: 'nowrap' as const };
  const td = { padding: '7px 8px', fontSize: 11, color: t.textSec, borderTop: `1px solid ${t.border}`, verticalAlign: 'top' as const };
  return (
    <div style={{ overflowX: 'auto', border: `1px solid ${t.border}`, borderRadius: 8, marginBottom: 12 }}>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ background: t.surface2 }}>
            {['주문', '종목', '체결', '체결 시각 (KST)', '발표 지표 · 시각 (KST)', '손익'].map((h) => <th key={h} style={th}>{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {groupByTrade(hits).map(({ order, rows }) =>
            rows.map((h, i) => (
              <tr key={`${order}-${i}`}>
                {i === 0 && (
                  <>
                    <td style={{ ...td, fontFamily: "'DM Mono', monospace", color: t.text }} rowSpan={rows.length}>#{order}</td>
                    <td style={td} rowSpan={rows.length}>
                      {h.symbol ?? h.symbol_base}
                      <div style={{ color: t.textHint }}>{h.trade_type ?? ''} {h.volume ?? ''}</div>
                    </td>
                  </>
                )}
                <td style={{ ...td, whiteSpace: 'nowrap' }}>
                  {h.leg === 'OPEN' ? '진입' : '청산'}
                  {h.close_reason && <span style={{ color: t.textHint }}> ({h.close_reason})</span>}
                </td>
                <td style={{ ...td, whiteSpace: 'nowrap', fontFamily: "'DM Mono', monospace" }}>
                  {formatKstDateTime(h.exec_time)}
                  <div style={{ color: RED, fontFamily: 'inherit' }}>{offsetText(h.offset_seconds)}</div>
                </td>
                <td style={td}>
                  <span style={{ color: t.text }}>[{h.scope_code}] {h.event_name ?? h.event_type_code}</span>
                  <div style={{ color: t.textHint, fontFamily: "'DM Mono', monospace" }}>{formatKstDateTime(h.scheduled_at)}</div>
                </td>
                {i === 0 && (
                  <td
                    style={{ ...td, whiteSpace: 'nowrap', fontWeight: 600, color: h.trade_profit > 0 ? GREEN : h.trade_profit < 0 ? RED : t.textSec }}
                    rowSpan={rows.length}
                  >
                    {formatUsdMoney(h.trade_profit)}
                  </td>
                )}
              </tr>
            )),
          )}
        </tbody>
      </table>
    </div>
  );
}

/** '걸린 거래 수익 빼고 지급' 미리 계산 (뉴스·양방 합산). 두 점검 영역 아래(양방 점검 영역 끝)에 한 번 보인다. */
export function ExcludePreview({ t, preview }: { t: Theme; preview: PayoutExcludePreview | null }) {
  const p = preview;
  if (!p) return null;
  return (
    <div style={{ padding: '10px 12px', borderRadius: 8, border: `1px solid ${t.border}`, fontSize: 12, color: t.textSec, lineHeight: 1.7, marginBottom: 12 }}>
      <div style={{ fontWeight: 600, color: t.text, marginBottom: 4 }}>'걸린 거래 수익 빼고 지급' 하면 (뉴스 거래 + 양방 의심 거래)</div>
      수익 {formatUsdMoney(p.gross_profit)} − 걸린 거래 이익 {formatUsdMoney(p.excluded_profit)} = {formatUsdMoney(p.payable_profit)} × {p.profit_split_pct}%
      {' '}→ <b style={{ color: p.available ? GREEN : RED }}>{formatUsdMoney(p.amount)}</b> 지급 (전액 승인이면 {formatUsdMoney(p.full_amount)})
      <div style={{ color: t.textHint }}>
        뺄 금액은 뉴스 거래 점검과 양방 거래 점검에 걸린 거래(같은 거래는 한 번) 중 이익 난 거래의 순손익(수수료·스왑 포함) 합계이고, 손실 거래로 상계하지 않습니다. MT4에서는 수익 전액을 차감합니다.
      </div>
    </div>
  );
}

export function PayoutNewsCheckSection({ payoutId, t, dark, canRecheck }: { payoutId: number; t: Theme; dark: boolean; canRecheck: boolean }) {
  const query = usePayoutNewsCheckQuery(payoutId);
  const recheck = useRecheckPayoutNewsMutation();
  const [showRecheck, setShowRecheck] = useState(false);
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');
  const warnBg = dark ? 'rgba(245,158,11,0.12)' : '#FFFBEB';
  const warnText = dark ? '#FBBF24' : '#B45309';

  const box = { padding: 16, borderRadius: 8, border: `1px solid ${t.border}`, marginBottom: 16 };
  if (query.isLoading) return <div style={{ ...box, fontSize: 12, color: t.textHint }}>뉴스 거래 점검 결과를 불러오는 중입니다.</div>;
  if (query.isError || !query.data) {
    return <div style={{ ...box, fontSize: 12, color: t.textHint }}>{apiErrorMessage(query.error, '뉴스 거래 점검 결과를 불러오지 못했습니다.')}</div>;
  }
  const data = query.data;
  const check = data.current;

  const header = (() => {
    if (!check) return { icon: <Clock size={14} />, label: '점검 기록 없음', color: t.textHint };
    if (check.status === 'WAITING') return { icon: <Clock size={14} />, label: '점검 대기 (거래 수집을 기다리는 중)', color: AMBER };
    if (check.status === 'HITS') return { icon: <AlertTriangle size={14} />, label: `걸린 거래 ${check.hit_trades_count}건`, color: RED };
    return { icon: <CheckCircle2 size={14} />, label: '걸린 거래 없음', color: GREEN };
  })();

  const submit = () => {
    setError('');
    recheck.mutate(
      { payoutId, reason: reason.trim() || null },
      {
        onSuccess: () => {
          setShowRecheck(false);
          setReason('');
        },
        onError: (e) => setError(apiErrorMessage(e, '다시 점검하지 못했습니다.')),
      },
    );
  };

  return (
    <div style={box}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12, gap: 8 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 13, fontWeight: 600, color: t.text }}>뉴스 거래 점검</span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, fontWeight: 600, color: header.color }}>
            {header.icon}
            {header.label}
          </span>
          {check?.complete === false && (
            <span style={{ fontSize: 11, fontWeight: 600, color: warnText, background: warnBg, padding: '2px 8px', borderRadius: 10 }}>불완전</span>
          )}
        </div>
        {canRecheck && check && !showRecheck && (
          <button
            type="button"
            onClick={() => setShowRecheck(true)}
            style={{ display: 'inline-flex', alignItems: 'center', gap: 4, height: 28, padding: '0 10px', borderRadius: 8, border: `1px solid ${t.border}`, background: 'transparent', color: t.textSec, fontSize: 12, cursor: 'pointer' }}
          >
            <RefreshCw size={12} /> 다시 점검
          </button>
        )}
      </div>

      {showRecheck && (
        <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
          <input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            maxLength={500}
            placeholder="사유 (선택) 예: 종목 매핑 추가"
            style={{ flex: 1, height: 32, padding: '0 10px', borderRadius: 8, border: `1px solid ${t.border}`, background: t.surface2, color: t.text, fontSize: 12 }}
          />
          <button type="button" onClick={() => setShowRecheck(false)} style={{ height: 32, padding: '0 12px', borderRadius: 8, border: 'none', background: t.surface2, color: t.textSec, fontSize: 12, cursor: 'pointer' }}>
            취소
          </button>
          <button
            type="button"
            disabled={recheck.isPending}
            onClick={submit}
            style={{ height: 32, padding: '0 12px', borderRadius: 8, border: 'none', background: t.accent, color: '#fff', fontSize: 12, fontWeight: 600, cursor: recheck.isPending ? 'not-allowed' : 'pointer', opacity: recheck.isPending ? 0.6 : 1 }}
          >
            {recheck.isPending ? '점검 중' : '다시 점검'}
          </button>
        </div>
      )}
      {error && <div style={{ fontSize: 12, color: RED, marginBottom: 12 }}>{error}</div>}

      {!check && (
        <div style={{ fontSize: 12, color: t.textHint }}>
          이 출금 신청은 뉴스 거래 점검 기능이 생기기 전에 들어와 점검 기록이 없습니다. '다시 점검'으로 지금 점검할 수 있습니다.
        </div>
      )}

      {check && check.status !== 'WAITING' && (
        <>
          <Summary t={t} check={check} />
          {check.incomplete_reasons.length > 0 && (
            <div style={{ padding: '10px 12px', borderRadius: 8, background: warnBg, color: warnText, fontSize: 12, lineHeight: 1.7, marginBottom: 12 }}>
              {check.incomplete_reasons.map((r) => (
                <div key={r.code}>
                  · {r.message}
                  {r.symbols?.length ? ` (${r.symbols.join(', ')})` : ''}
                  {r.weeks?.length ? ` (${r.weeks.join(', ')} 주)` : ''}
                  {r.events?.length ? ` (${r.events.map((e) => e.name).join(', ')})` : ''}
                </div>
              ))}
            </div>
          )}
          {check.unconfirmed_weeks.length > 0 && (
            <div style={{ fontSize: 11, color: t.textHint, marginBottom: 12 }}>
              관리자 확인을 하지 않은 주: {check.unconfirmed_weeks.join(', ')} (운영 관리 &gt; 뉴스 발표 일정에서 확인)
            </div>
          )}
          {check.hits.length > 0 && <HitsTable t={t} hits={check.hits} />}
          <div style={{ fontSize: 11, color: t.textHint }}>
            점검 {check.checked_at ? formatKstDateTime(check.checked_at) : '-'}
            {check.requested_by_email ? ` · 다시 점검: ${check.requested_by_email}${check.request_reason ? ` (${check.request_reason})` : ''}` : ' · 신청 때 자동'}
            {data.previous.length > 0 && ` · 이전 점검 ${data.previous.length}건`}
          </div>
        </>
      )}

      {data.payout_mode === 'EXCLUDE_NEWS' && (
        <div style={{ marginTop: 10, fontSize: 12, color: t.text }}>
          승인 방식: 걸린 거래 수익 빼고 지급 (뺀 수익 {formatUsdMoney(data.excluded_profit)})
          {data.approve_note && <span style={{ color: t.textHint }}> · {data.approve_note}</span>}
        </div>
      )}
    </div>
  );
}
