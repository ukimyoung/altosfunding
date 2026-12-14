// 펀디드 수익 출금: 양방(헤지) 거래 점검 결과 (2026-12-14 사용자 결정)
// 출금 신청 때 '지난 지급 완료(첫 출금은 발급) ~ 신청 시각' 거래를 다른 펀디드 계좌 거래와 비교한다.
// 짝 기준: 같은 심볼('.' 뒤 무시) · 반대 방향 · 진입 5초 이내 · 같은 수량. 챌린지 계좌는 비교하지 않는다.
// 걸려도 승인을 막지 않는다. 관리자가 승인(전액)·거절(계좌 정지)·'걸린 거래 수익 빼고 지급'(뉴스·양방 합산) 중에서 고르고,
// 필요하면 회원에게 '소명 요청' 메일을 보낸다 (답은 1:1 문의).
import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock, Mail, RefreshCw } from 'lucide-react';
import { apiErrorMessage } from '../../../api/affiliate';
import type { PayoutHedgeCheck, PayoutHedgePair } from '../../../api/payout';
import { usePayoutHedgeCheckQuery, useRecheckPayoutHedgeMutation, useRequestPayoutHedgeInfoMutation } from '../../queries/payout';
import { formatKstDateTime, formatUsdMoney } from '../../utils/utils';
import { ExcludePreview } from './PayoutNewsCheckSection';

type Theme = { surface: string; surface2: string; border: string; text: string; textSec: string; textHint: string; accent: string };

const RED = '#DC2626';
const GREEN = '#16A34A';
const AMBER = '#D97706';
const PURPLE = '#7C6AF7';

const ACCOUNT_STATUS_LABEL: Record<string, string> = {
  ACTIVE: '활성',
  PENDING_PAYOUT: '출금 대기',
  INACTIVE: '비활성',
  FAILED: '실패',
  CLOSED: '종료',
  SUSPENDED: '정지',
};

export function hedgeCheckBadge(check: { status: string; paired_trades_count: number; complete: boolean | null } | null | undefined) {
  if (!check) return null;
  if (check.status === 'WAITING') return { label: '양방 점검 중', color: AMBER, bg: 'rgba(217,119,6,0.1)' };
  if (check.status === 'HITS') return { label: `양방 의심 ${check.paired_trades_count}건`, color: RED, bg: 'rgba(220,38,38,0.1)' };
  if (check.complete === false) return { label: '양방 점검 불완전', color: AMBER, bg: 'rgba(217,119,6,0.1)' };
  return null;
}

/** 짝 거래는 초 단위가 중요해서 'MM.DD HH:mm:ss' (KST)로 짧게 보인다. */
const kstShort = (iso: string | null) => {
  if (!iso) return '—';
  const d = new Date(new Date(iso).getTime() + 9 * 3600_000);
  const p = (n: number) => String(n).padStart(2, '0');
  return `${p(d.getUTCMonth() + 1)}.${p(d.getUTCDate())} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())}:${p(d.getUTCSeconds())}`;
};

const secondsText = (v: number | null) => (v == null ? '—' : `${Number.isInteger(v) ? v : v.toFixed(1)}초`);
const actionLabel = (a: string) => (a === 'BUY' ? '매수' : a === 'SELL' ? '매도' : a);
const profitColor = (v: number | null | undefined, fallback: string) => (v == null || v === 0 ? fallback : v > 0 ? GREEN : RED);

/** 신청 계좌 거래별로 묶기 (한 거래가 여러 상대 거래와 짝일 수 있음) */
function groupByTrade(pairs: PayoutHedgePair[]) {
  const map = new Map<number, PayoutHedgePair[]>();
  for (const p of pairs) map.set(p.mt4_order, [...(map.get(p.mt4_order) ?? []), p]);
  return [...map.entries()].map(([order, rows]) => ({ order, rows }));
}

function Summary({ t, check }: { t: Theme; check: PayoutHedgeCheck }) {
  const cells: [string, string][] = [
    ['점검 기간 (KST)', `${formatKstDateTime(check.period_from)} ~ ${formatKstDateTime(check.period_to)}`],
    ['짝 기준', `같은 심볼 · 반대 방향 · 진입 ${secondsText(check.open_window_seconds)} 이내 · 같은 수량`],
    ['기간 안 거래', `${check.trades_count}건`],
    [
      '짝 있는 거래',
      check.status === 'HITS'
        ? `${check.paired_trades_count}건 (상대 계좌 ${check.counter_accounts_count}개, 짝 ${check.pairs_count}개) · 순손익 ${formatUsdMoney(check.paired_profit)}`
        : '없음',
    ],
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

function Tag({ label, color }: { label: string; color: string }) {
  return (
    <span style={{ display: 'inline-block', fontSize: 10, fontWeight: 600, color, background: `${color}1A`, padding: '1px 6px', borderRadius: 8, marginRight: 4, marginBottom: 2, whiteSpace: 'nowrap' }}>
      {label}
    </span>
  );
}

function PairsTable({ t, pairs }: { t: Theme; pairs: PayoutHedgePair[] }) {
  const th = { textAlign: 'left' as const, padding: '6px 8px', fontSize: 10, fontWeight: 600, color: t.textHint, whiteSpace: 'nowrap' as const };
  const td = { padding: '7px 8px', fontSize: 11, color: t.textSec, borderTop: `1px solid ${t.border}`, verticalAlign: 'top' as const };
  const mono = { fontFamily: "'DM Mono', monospace" };
  return (
    <div style={{ overflowX: 'auto', border: `1px solid ${t.border}`, borderRadius: 8, marginBottom: 12 }}>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ background: t.surface2 }}>
            {['신청 계좌 거래', '진입 · 청산 (KST)', '손익', '상대 펀디드 계좌', '상대 거래 (KST)', '차이 · 연관 근거'].map((h) => (
              <th key={h} style={th}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {groupByTrade(pairs).map(({ order, rows }) =>
            rows.map((p, i) => (
              <tr key={`${order}-${p.counter_account_id}-${p.counter_mt4_order}`}>
                {i === 0 && (
                  <>
                    <td style={td} rowSpan={rows.length}>
                      <div style={{ ...mono, color: t.text }}>#{order}</div>
                      {p.symbol ?? '—'}
                      <div style={{ color: t.textHint }}>{actionLabel(p.action)} {p.volume ?? ''}</div>
                    </td>
                    <td style={{ ...td, ...mono, whiteSpace: 'nowrap' }} rowSpan={rows.length}>
                      {kstShort(p.open_time)}
                      <div style={{ color: t.textHint }}>{p.is_open ? '보유 중' : kstShort(p.close_time)}</div>
                    </td>
                    <td style={{ ...td, whiteSpace: 'nowrap', fontWeight: 600, color: profitColor(p.trade_profit, t.textSec) }} rowSpan={rows.length}>
                      {formatUsdMoney(p.trade_profit)}
                    </td>
                  </>
                )}
                <td style={td}>
                  <div style={{ ...mono, color: t.text }}>{p.counter_mt4_login ?? '—'}</div>
                  <div style={{ color: t.textHint }}>
                    {p.counter_user_uid ?? ''}
                    {p.counter_account_status ? ` · ${ACCOUNT_STATUS_LABEL[p.counter_account_status] ?? p.counter_account_status}` : ''}
                  </div>
                  {p.counter_user_email && <div style={{ color: t.textHint }}>{p.counter_user_email}</div>}
                </td>
                <td style={{ ...td, whiteSpace: 'nowrap' }}>
                  <span style={{ ...mono, color: t.text }}>#{p.counter_mt4_order}</span> {actionLabel(p.counter_action)}
                  <div style={{ ...mono, color: t.textHint }}>{kstShort(p.counter_open_time)}</div>
                  <div style={{ ...mono, color: t.textHint }}>{p.counter_close_time ? kstShort(p.counter_close_time) : '보유 중'}</div>
                  <div style={{ fontWeight: 600, color: profitColor(p.counter_profit, t.textSec) }}>
                    {p.counter_profit == null ? '—' : formatUsdMoney(p.counter_profit)}
                    {!p.counter_close_time && p.counter_profit != null && <span style={{ fontWeight: 400, color: t.textHint }}> (평가)</span>}
                  </div>
                </td>
                <td style={{ ...td, minWidth: 130 }}>
                  진입 {secondsText(p.open_diff_seconds)}
                  <div style={{ color: t.textHint }}>청산 {p.close_diff_seconds == null ? '—' : secondsText(p.close_diff_seconds)}</div>
                  <div style={{ marginTop: 4 }}>
                    {p.close_match && <Tag label="청산 일치" color={AMBER} />}
                    {p.pnl_match && <Tag label="손익 비슷" color={AMBER} />}
                  {p.same_user && <Tag label="같은 회원" color={RED} />}
                  {p.same_ips.length > 0 && <Tag label="같은 IP" color={RED} />}
                  {p.referral && <Tag label={p.referral === 'SPONSOR' ? '상대가 추천인' : '상대가 피추천인'} color={PURPLE} />}
                  </div>
                  {p.same_ips.length > 0 && <div style={{ ...mono, color: t.textHint }}>IP {p.same_ips.join(', ')}</div>}
                  {!p.same_user && p.same_ips.length === 0 && !p.referral && <div style={{ color: t.textHint }}>연관 근거 없음</div>}
                </td>
              </tr>
            )),
          )}
        </tbody>
      </table>
    </div>
  );
}

const DEFAULT_INFO_MESSAGE =
  '출금 신청하신 펀디드 계좌의 일부 거래가 다른 펀디드 계좌의 거래와 같은 시각·같은 종목·같은 수량으로 반대 방향에 체결되었습니다. ' +
  '해당 거래의 경위를 1:1 문의로 알려 주시기 바랍니다.';

export function PayoutHedgeCheckSection({
  payoutId,
  t,
  dark,
  canAct,
}: {
  payoutId: number;
  t: Theme;
  dark: boolean;
  /** 다시 점검·소명 요청 가능 (관리자 권한 + 처리 전 신청) */
  canAct: boolean;
}) {
  const query = usePayoutHedgeCheckQuery(payoutId);
  const recheck = useRecheckPayoutHedgeMutation();
  const requestInfo = useRequestPayoutHedgeInfoMutation();
  const [panel, setPanel] = useState<'recheck' | 'info' | null>(null);
  const [reason, setReason] = useState('');
  const [message, setMessage] = useState(DEFAULT_INFO_MESSAGE);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const warnBg = dark ? 'rgba(245,158,11,0.12)' : '#FFFBEB';
  const warnText = dark ? '#FBBF24' : '#B45309';

  const box = { padding: 16, borderRadius: 8, border: `1px solid ${t.border}`, marginBottom: 16 };
  if (query.isLoading) return <div style={{ ...box, fontSize: 12, color: t.textHint }}>양방 거래 점검 결과를 불러오는 중입니다.</div>;
  if (query.isError || !query.data) {
    return <div style={{ ...box, fontSize: 12, color: t.textHint }}>{apiErrorMessage(query.error, '양방 거래 점검 결과를 불러오지 못했습니다.')}</div>;
  }
  const data = query.data;
  const check = data.current;

  const header = (() => {
    if (!check) return { icon: <Clock size={14} />, label: '점검 기록 없음', color: t.textHint };
    if (check.status === 'WAITING') return { icon: <Clock size={14} />, label: '점검 대기 (거래 수집을 기다리는 중)', color: AMBER };
    if (check.status === 'HITS') return { icon: <AlertTriangle size={14} />, label: `양방 의심 거래 ${check.paired_trades_count}건`, color: RED };
    return { icon: <CheckCircle2 size={14} />, label: '짝 거래 없음', color: GREEN };
  })();

  const close = () => {
    setPanel(null);
    setError('');
  };

  const submitRecheck = () => {
    setError('');
    setNotice('');
    recheck.mutate(
      { payoutId, reason: reason.trim() || null },
      {
        onSuccess: () => {
          setPanel(null);
          setReason('');
        },
        onError: (e) => setError(apiErrorMessage(e, '다시 점검하지 못했습니다.')),
      },
    );
  };

  const submitInfo = () => {
    setError('');
    setNotice('');
    requestInfo.mutate(
      { payoutId, message: message.trim() },
      {
        onSuccess: () => {
          setPanel(null);
          setNotice('소명 요청 메일을 보냈습니다. 회원 답은 1:1 문의로 들어옵니다.');
        },
        onError: (e) => setError(apiErrorMessage(e, '소명 요청을 보내지 못했습니다.')),
      },
    );
  };

  const smallBtn = {
    display: 'inline-flex', alignItems: 'center', gap: 4, height: 28, padding: '0 10px', borderRadius: 8,
    border: `1px solid ${t.border}`, background: 'transparent', color: t.textSec, fontSize: 12, cursor: 'pointer',
  } as const;
  const busy = recheck.isPending || requestInfo.isPending;

  return (
    <div style={box}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12, gap: 8 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span style={{ fontSize: 13, fontWeight: 600, color: t.text }}>양방(헤지) 거래 점검</span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, fontWeight: 600, color: header.color }}>
            {header.icon}
            {header.label}
          </span>
          {check?.complete === false && (
            <span style={{ fontSize: 11, fontWeight: 600, color: warnText, background: warnBg, padding: '2px 8px', borderRadius: 10 }}>불완전</span>
          )}
        </div>
        {canAct && check && !panel && (
          <div style={{ display: 'flex', gap: 6 }}>
            {check.status === 'HITS' && (
              <button type="button" onClick={() => setPanel('info')} style={{ ...smallBtn, borderColor: AMBER, color: AMBER }}>
                <Mail size={12} /> 소명 요청
              </button>
            )}
            <button type="button" onClick={() => setPanel('recheck')} style={smallBtn}>
              <RefreshCw size={12} /> 다시 점검
            </button>
          </div>
        )}
      </div>

      {panel === 'recheck' && (
        <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
          <input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            maxLength={500}
            placeholder="사유 (선택) 예: 상대 포지션 청산 후 손익 확인"
            style={{ flex: 1, height: 32, padding: '0 10px', borderRadius: 8, border: `1px solid ${t.border}`, background: t.surface2, color: t.text, fontSize: 12 }}
          />
          <button type="button" onClick={close} style={{ height: 32, padding: '0 12px', borderRadius: 8, border: 'none', background: t.surface2, color: t.textSec, fontSize: 12, cursor: 'pointer' }}>
            취소
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={submitRecheck}
            style={{ height: 32, padding: '0 12px', borderRadius: 8, border: 'none', background: t.accent, color: '#fff', fontSize: 12, fontWeight: 600, cursor: busy ? 'not-allowed' : 'pointer', opacity: busy ? 0.6 : 1 }}
          >
            {recheck.isPending ? '점검 중' : '다시 점검'}
          </button>
        </div>
      )}

      {panel === 'info' && (
        <div style={{ marginBottom: 12 }}>
          <div style={{ fontSize: 12, color: t.textSec, marginBottom: 6 }}>
            회원에게 보낼 요청 내용 (메일 본문에 들어갑니다. 회원 답은 1:1 문의로 받습니다.)
          </div>
          <textarea
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            maxLength={2000}
            rows={4}
            style={{ width: '100%', boxSizing: 'border-box', padding: '8px 10px', borderRadius: 8, border: `1px solid ${t.border}`, background: t.surface2, color: t.text, fontSize: 12, resize: 'vertical', marginBottom: 8 }}
          />
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <button type="button" onClick={close} style={{ height: 32, padding: '0 12px', borderRadius: 8, border: 'none', background: t.surface2, color: t.textSec, fontSize: 12, cursor: 'pointer' }}>
              취소
            </button>
            <button
              type="button"
              disabled={busy || !message.trim()}
              onClick={submitInfo}
              style={{ height: 32, padding: '0 12px', borderRadius: 8, border: 'none', background: AMBER, color: '#fff', fontSize: 12, fontWeight: 600, cursor: busy || !message.trim() ? 'not-allowed' : 'pointer', opacity: busy || !message.trim() ? 0.6 : 1 }}
            >
              {requestInfo.isPending ? '보내는 중' : '메일 보내기'}
            </button>
          </div>
        </div>
      )}
      {error && <div style={{ fontSize: 12, color: RED, marginBottom: 12 }}>{error}</div>}
      {notice && <div style={{ fontSize: 12, color: GREEN, marginBottom: 12 }}>{notice}</div>}

      {data.info_requested_at && (
        <div style={{ padding: '10px 12px', borderRadius: 8, background: t.surface2, fontSize: 12, color: t.textSec, lineHeight: 1.6, marginBottom: 12 }}>
          <div style={{ fontWeight: 600, color: t.text }}>
            소명 요청 보냄 · {formatKstDateTime(data.info_requested_at)}
            {data.info_requested_by_email ? ` · ${data.info_requested_by_email}` : ''}
          </div>
          {data.info_request_message && <div style={{ whiteSpace: 'pre-wrap' }}>{data.info_request_message}</div>}
        </div>
      )}

      {!check && (
        <div style={{ fontSize: 12, color: t.textHint }}>
          이 출금 신청은 양방 거래 점검 기능이 생기기 전에 들어와 점검 기록이 없습니다. '다시 점검'으로 지금 점검할 수 있습니다.
        </div>
      )}

      {check && check.status === 'WAITING' && (
        <div style={{ fontSize: 12, color: t.textHint }}>
          신청 계좌와 다른 펀디드 계좌들의 거래 수집이 신청 시각까지 끝나면 점검합니다 (최대 10분).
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
                  {r.mt4_logins?.length ? ` (${r.mt4_logins.join(', ')}${(r.count ?? 0) > r.mt4_logins.length ? ` 외 ${(r.count ?? 0) - r.mt4_logins.length}개` : ''})` : ''}
                </div>
              ))}
            </div>
          )}
          {check.pairs.length > 0 && <PairsTable t={t} pairs={check.pairs} />}
          {check.pairs.some((p) => p.is_open || !p.counter_close_time) && (
            <div style={{ fontSize: 11, color: t.textHint, marginBottom: 8 }}>
              보유 중인 거래는 청산 일치·손익 비슷을 판단하지 않습니다. 청산 뒤 결과를 보려면 '다시 점검'을 누르세요.
            </div>
          )}
          <div style={{ fontSize: 11, color: t.textHint }}>
            점검 {check.checked_at ? formatKstDateTime(check.checked_at) : '-'}
            {check.requested_by_email ? ` · 다시 점검: ${check.requested_by_email}${check.request_reason ? ` (${check.request_reason})` : ''}` : ' · 신청 때 자동'}
            {data.previous.length > 0 && ` · 이전 점검 ${data.previous.length}건`}
            {' · 비교 상대: 다른 펀디드 계좌 (챌린지 제외)'}
          </div>
        </>
      )}

      {data.exclude_preview && (
        <div style={{ marginTop: 12 }}>
          <ExcludePreview t={t} preview={data.exclude_preview} />
        </div>
      )}
    </div>
  );
}
