// 입출금 상세 창의 원화(KRW) 출금 정보·송금 처리 입력.
// 받는 계좌(복사 버튼)·예금주와 회원 이름 비교·계산 내역을 보여 주고,
// 승인 대기면 회원 계좌로 받을 원화를 송금한 뒤 송금 시각·메모를 넣어 승인한다.
import { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Copy } from 'lucide-react';
import type { KrwWithdrawalApproval, WalletTransaction } from '../../../api/wallet';
import { copyTextToClipboard, formatKstDateTime, formatUsdMoney } from '../../utils/utils';
import { formatKrw } from '../../utils/walletDisplay';

type Theme = { surface2: string; border: string; text: string; textSec: string; textHint: string };

const pad = (n: number) => String(n).padStart(2, '0');

// 지금 시각을 KST datetime-local 값으로
const nowKstLocal = () => {
  const kst = new Date(Date.now() + 9 * 3600 * 1000);
  return `${kst.getUTCFullYear()}-${pad(kst.getUTCMonth() + 1)}-${pad(kst.getUTCDate())}T${pad(kst.getUTCHours())}:${pad(kst.getUTCMinutes())}`;
};

const kstLocalToIso = (value: string) => (value ? `${value}:00+09:00` : '');

const rateText = (value: number | null | undefined) =>
  typeof value === 'number'
    ? `₩${value.toLocaleString('ko-KR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : '—';

export function KrwWithdrawalSection({
  transfer,
  t,
  editable,
  onChange,
  onCopied,
}: {
  transfer: WalletTransaction;
  t: Theme;
  editable: boolean;
  onChange: (state: KrwWithdrawalApproval | null) => void;
  onCopied: (ok: boolean) => void;
}) {
  const detail = transfer.krw_withdrawal;
  const [sentAt, setSentAt] = useState(nowKstLocal);
  const [memo, setMemo] = useState('');

  useEffect(() => {
    onChange(editable && sentAt ? { sent_at: kstLocalToIso(sentAt), memo: memo.trim() } : null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editable, sentAt, memo]);

  const box = { padding: 12, borderRadius: 8, background: t.surface2 } as const;
  const label = { fontSize: 11, color: t.textSec, marginBottom: 4 } as const;
  const value = { fontSize: 13, color: t.text, fontWeight: 500 } as const;
  const mono = { fontFamily: "'DM Mono', monospace" } as const;
  const input = {
    width: '100%',
    boxSizing: 'border-box',
    padding: '9px 12px',
    borderRadius: 8,
    border: `1px solid ${t.border}`,
    background: t.surface2,
    color: t.text,
    fontSize: 13,
  } as const;

  const copy = async (text: string) => onCopied(await copyTextToClipboard(text));

  const CopyIcon = ({ text }: { text: string | null | undefined }) =>
    text ? (
      <button
        type="button"
        title="복사"
        onClick={() => void copy(text)}
        style={{
          padding: 4,
          borderRadius: 6,
          border: 'none',
          background: 'transparent',
          cursor: 'pointer',
          color: t.textHint,
          display: 'inline-flex',
          alignItems: 'center',
        }}
      >
        <Copy size={13} />
      </button>
    ) : null;

  const payout = detail?.payout_krw ?? transfer.krw_amount ?? null;
  const matches = detail?.holder_matches;

  return (
    <div style={{ marginBottom: 16 }}>
      <div style={{ fontSize: 13, fontWeight: 600, color: t.text, marginBottom: 8 }}>원화 출금 신청</div>

      {/* 송금할 금액 */}
      <div
        style={{
          ...box,
          background: 'rgba(37,99,235,0.08)',
          border: '1px solid rgba(37,99,235,0.2)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          marginBottom: 8,
        }}
      >
        <div>
          <div style={{ ...label, color: '#2563EB' }}>송금할 금액 (회원이 받을 원화)</div>
          <div style={{ fontSize: 20, fontWeight: 700, color: '#2563EB', ...mono }} data-testid="krw-payout">
            {formatKrw(payout)}
          </div>
        </div>
        <CopyIcon text={payout != null ? String(payout) : null} />
      </div>

      {/* 받는 계좌 */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.4fr', gap: 8, marginBottom: 8 }}>
        <div style={box}>
          <div style={label}>은행</div>
          <div style={{ ...value, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>{transfer.bank_name || '—'}</span>
            <CopyIcon text={transfer.bank_name} />
          </div>
        </div>
        <div style={box}>
          <div style={label}>계좌번호</div>
          <div style={{ ...value, ...mono, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>{transfer.account_number || '—'}</span>
            <CopyIcon text={transfer.account_number} />
          </div>
        </div>
      </div>
      <div
        style={{
          ...box,
          marginBottom: 12,
          border: matches === false ? '1px solid rgba(220,38,38,0.35)' : `1px solid transparent`,
          background: matches === false ? 'rgba(220,38,38,0.06)' : t.surface2,
        }}
      >
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
          <div>
            <div style={label}>예금주</div>
            <div style={{ ...value, display: 'flex', alignItems: 'center', gap: 4 }}>
              <span>{transfer.account_holder || '—'}</span>
              <CopyIcon text={transfer.account_holder} />
            </div>
          </div>
          <div>
            <div style={label}>회원 이름</div>
            <div style={value}>{detail?.member_name || transfer.user_nickname || '—'}</div>
          </div>
        </div>
        {matches !== undefined && (
          <div
            style={{
              marginTop: 8,
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              fontSize: 12,
              fontWeight: 500,
              color: matches ? '#16A34A' : '#DC2626',
            }}
          >
            {matches ? <CheckCircle2 size={14} /> : <AlertTriangle size={14} />}
            {matches
              ? '예금주와 회원 이름이 같습니다.'
              : '예금주가 회원 이름과 다릅니다. 본인 명의 계좌인지 확인하고, 아니면 반려해 주세요.'}
          </div>
        )}
      </div>

      {/* 계산 내역 */}
      {detail && (
        <div style={{ ...box, marginBottom: 12 }}>
          <Row label="출금 신청 (지갑에서 차감)" value={formatUsdMoney(detail.usdt)} t={t} />
          <Row
            label="적용 환율"
            value={`1 USDT = ${rateText(detail.applied_rate)}`}
            hint={
              detail.base_rate != null
                ? `기준 ${rateText(detail.base_rate)} − 차감율 ${detail.markdown_pct ?? 0}%`
                : undefined
            }
            t={t}
          />
          <Row label="환산 금액" value={formatKrw(detail.converted_krw)} t={t} />
          <Row label={`수수료 (${detail.fee_pct}%)`} value={`-${formatKrw(detail.fee_krw)}`} t={t} />
          {detail.rounding_krw > 0 && (
            <Row label="단수 조정" value={`-${formatKrw(detail.rounding_krw)}`} t={t} />
          )}
          <div style={{ height: 1, background: t.border, margin: '6px 0' }} />
          <Row label="송금할 금액" value={formatKrw(detail.payout_krw)} strong t={t} />
        </div>
      )}

      {/* 송금 처리 */}
      {editable ? (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.4fr', gap: 8 }}>
          <div>
            <div style={label}>
              송금 시각 (KST) <span style={{ color: '#DC2626' }}>*</span>
            </div>
            <input
              type="datetime-local"
              value={sentAt}
              onChange={(e) => setSentAt(e.target.value)}
              style={input}
            />
          </div>
          <div>
            <div style={label}>메모 (선택, 회원에게 보이지 않음)</div>
            <input
              type="text"
              value={memo}
              maxLength={500}
              onChange={(e) => setMemo(e.target.value)}
              placeholder="예: 국민 이체 #A1"
              style={input}
            />
          </div>
        </div>
      ) : (
        (detail?.sent_at || detail?.admin_memo || detail?.cancelled_at) && (
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            {detail?.cancelled_at ? (
              <div style={box}>
                <div style={label}>회원 취소</div>
                <div style={{ ...value, ...mono }}>{formatKstDateTime(detail.cancelled_at)}</div>
              </div>
            ) : (
              <div style={box}>
                <div style={label}>송금 시각</div>
                <div style={{ ...value, ...mono }}>
                  {detail?.sent_at ? formatKstDateTime(detail.sent_at) : '—'}
                </div>
              </div>
            )}
            <div style={box}>
              <div style={label}>메모</div>
              <div style={value}>{detail?.admin_memo || '—'}</div>
            </div>
          </div>
        )
      )}
    </div>
  );
}

function Row({
  label,
  value,
  hint,
  strong,
  t,
}: {
  label: string;
  value: string;
  hint?: string;
  strong?: boolean;
  t: Theme;
}) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', padding: '3px 0' }}>
      <span style={{ fontSize: 12, color: t.textSec }}>
        {label}
        {hint && <span style={{ marginLeft: 6, fontSize: 11, color: t.textHint }}>{hint}</span>}
      </span>
      <span
        style={{
          fontSize: strong ? 14 : 13,
          fontWeight: strong ? 700 : 500,
          color: strong ? '#2563EB' : t.text,
          fontFamily: "'DM Mono', monospace",
        }}
      >
        {value}
      </span>
    </div>
  );
}
