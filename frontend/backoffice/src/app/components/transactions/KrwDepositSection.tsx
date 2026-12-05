// 입출금 상세 창의 원화(KRW) 입금 정보·승인 입력.
// 승인 대기면 실제 받은 원화와 입금 시각을 넣고, Core 미리 계산으로 적립할 USDT를 확인한 뒤 승인한다.
// (기한 안 = 신청 때 환율, 기한 뒤 = 승인 시점 환율, 금액이 다르면 받은 원화로 다시 계산)
import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import axios from 'axios';
import type { WalletTransaction } from '../../../api/wallet';
import { previewKrwSettlement, type KrwSettlementPreview } from '../../../api/krwDeposit';
import { formatKstDateTime, formatUsdMoney } from '../../utils/utils';
import { formatKrw, isKrwOverdue } from '../../utils/walletDisplay';

export interface KrwApprovalState {
  received_krw: number;
  received_at: string; // ISO (+09:00)
  preview: KrwSettlementPreview | null;
}

type Theme = { surface2: string; border: string; text: string; textSec: string; textHint: string };

const pad = (n: number) => String(n).padStart(2, '0');

// 지금 시각을 KST datetime-local 값으로
const nowKstLocal = () => {
  const kst = new Date(Date.now() + 9 * 3600 * 1000);
  return `${kst.getUTCFullYear()}-${pad(kst.getUTCMonth() + 1)}-${pad(kst.getUTCDate())}T${pad(kst.getUTCHours())}:${pad(kst.getUTCMinutes())}`;
};

const kstLocalToIso = (value: string) => (value ? `${value}:00+09:00` : '');

function useDebounced<T>(value: T, ms: number) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return debounced;
}

const PREVIEW_ERRORS: Record<string, string> = {
  fx_rate_unavailable: '기한이 지난 입금은 지금 환율로 계산하는데, 현재 환율을 쓸 수 없습니다. 원화 입출금 설정에서 환율을 확인해 주세요.',
  invalid_received_at: '입금 시각이 현재보다 늦을 수 없습니다.',
  amount_too_small: '입금 금액이 너무 적어 적립할 USDT가 없습니다.',
};

export function KrwDepositSection({
  transfer,
  t,
  editable,
  onChange,
}: {
  transfer: WalletTransaction;
  t: Theme;
  editable: boolean;
  onChange: (state: KrwApprovalState | null) => void;
}) {
  const [krwText, setKrwText] = useState(String(transfer.krw_amount ?? ''));
  const [receivedAt, setReceivedAt] = useState(nowKstLocal);
  const overdue = isKrwOverdue(transfer);

  const krw = Number(krwText.replace(/[^0-9]/g, ''));
  const valid = editable && Number.isInteger(krw) && krw > 0 && Boolean(receivedAt);
  const params = useDebounced({ krw, at: kstLocalToIso(receivedAt) }, 300);
  const previewQuery = useQuery({
    queryKey: ['admin', 'krwPreview', transfer.id, params.krw, params.at],
    queryFn: () => previewKrwSettlement(transfer.id, { received_krw: params.krw, received_at: params.at }),
    enabled: valid && params.krw > 0,
    retry: false,
  });
  const preview = valid && previewQuery.data && previewQuery.data.received_krw === krw ? previewQuery.data : null;

  useEffect(() => {
    onChange(valid && preview ? { received_krw: krw, received_at: kstLocalToIso(receivedAt), preview } : null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [valid, krw, receivedAt, preview]);

  const previewError = (() => {
    if (!previewQuery.isError) return '';
    const code = axios.isAxiosError<{ error_code?: string; message?: string }>(previewQuery.error)
      ? previewQuery.error.response?.data?.error_code
      : undefined;
    return (code && PREVIEW_ERRORS[code]) || '미리 계산에 실패했습니다.';
  })();

  const box = { padding: 12, borderRadius: 8, background: t.surface2 } as const;
  const label = { fontSize: 11, color: t.textSec, marginBottom: 4 } as const;
  const value = { fontSize: 13, color: t.text, fontWeight: 500 } as const;
  const mono = { fontFamily: "'DM Mono', monospace" } as const;

  return (
    <div style={{ marginBottom: 16 }}>
      <div style={{ fontSize: 13, fontWeight: 600, color: t.text, marginBottom: 8 }}>원화 입금 신청</div>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginBottom: 12 }}>
        <div style={box}>
          <div style={label}>송금인 명</div>
          <div style={value}>{transfer.sender_name || '—'}</div>
        </div>
        <div style={box}>
          <div style={label}>입금 안내 금액</div>
          <div style={{ ...value, ...mono }}>{formatKrw(transfer.krw_amount)}</div>
        </div>
        <div style={box}>
          <div style={label}>신청 금액</div>
          <div style={{ ...value, ...mono }}>{formatUsdMoney(transfer.requested_usdt ?? transfer.amount)}</div>
        </div>
        <div style={box}>
          <div style={{ ...label, display: 'flex', alignItems: 'center', gap: 6 }}>
            <span>송금 기한</span>
            {overdue && (
              <span
                style={{
                  padding: '1px 6px',
                  borderRadius: 9999,
                  fontSize: 10,
                  fontWeight: 600,
                  background: 'rgba(220,38,38,0.1)',
                  color: '#DC2626',
                  border: '1px solid rgba(220,38,38,0.2)',
                }}
              >
                기한 지남
              </span>
            )}
          </div>
          <div style={{ ...value, ...mono }}>
            {transfer.quote_expires_at ? formatKstDateTime(transfer.quote_expires_at) : '—'}
          </div>
        </div>
        {transfer.received_krw != null && (
          <div style={box}>
            <div style={label}>실제 받은 금액</div>
            <div style={{ ...value, ...mono }}>{formatKrw(transfer.received_krw)}</div>
          </div>
        )}
      </div>

      {editable && (
        <div
          style={{
            padding: 12,
            borderRadius: 8,
            border: `1px solid ${t.border}`,
          }}
        >
          <div style={{ fontSize: 12, fontWeight: 600, color: t.text, marginBottom: 10 }}>
            통장 입금 확인 <span style={{ color: '#DC2626' }}>*</span>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            <label style={{ display: 'block' }}>
              <div style={label}>실제 입금 금액 (원)</div>
              <input
                type="text"
                inputMode="numeric"
                value={krwText ? Number(krwText.replace(/[^0-9]/g, '') || 0).toLocaleString('ko-KR') : ''}
                onChange={(e) => setKrwText(e.target.value.replace(/[^0-9]/g, ''))}
                style={{
                  width: '100%',
                  boxSizing: 'border-box',
                  height: 36,
                  padding: '0 10px',
                  borderRadius: 8,
                  border: `1px solid ${t.border}`,
                  background: t.surface2,
                  color: t.text,
                  fontSize: 13,
                  ...mono,
                }}
              />
            </label>
            <label style={{ display: 'block' }}>
              <div style={label}>통장 입금 시각 (KST)</div>
              <input
                type="datetime-local"
                value={receivedAt}
                onChange={(e) => setReceivedAt(e.target.value)}
                style={{
                  width: '100%',
                  boxSizing: 'border-box',
                  height: 36,
                  padding: '0 10px',
                  borderRadius: 8,
                  border: `1px solid ${t.border}`,
                  background: t.surface2,
                  color: t.text,
                  fontSize: 13,
                  colorScheme: 'light dark',
                }}
              />
            </label>
          </div>

          <div style={{ marginTop: 12, fontSize: 12 }}>
            {previewError ? (
              <div style={{ color: '#DC2626' }}>{previewError}</div>
            ) : !preview ? (
              <div style={{ color: t.textHint }}>
                {valid ? '계산 중...' : '실제 입금 금액과 시각을 입력하면 적립할 USDT가 계산됩니다.'}
              </div>
            ) : (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 8 }}>
                <div>
                  <div style={label}>정산 환율</div>
                  <div style={{ ...value, ...mono }}>₩{preview.rate.toLocaleString('ko-KR', { minimumFractionDigits: 2 })}</div>
                  <div style={{ fontSize: 10, color: preview.rate_basis === 'QUOTE' ? t.textHint : '#D97706' }}>
                    {preview.rate_basis === 'QUOTE' ? '신청 때 환율' : '기한 지남 → 승인 시점 환율'}
                  </div>
                </div>
                <div>
                  <div style={label}>수수료</div>
                  <div style={{ ...value, ...mono }}>{formatUsdMoney(preview.fee_usdt)}</div>
                </div>
                <div>
                  <div style={label}>적립할 금액</div>
                  <div style={{ ...value, ...mono, color: '#16A34A', fontWeight: 700 }}>
                    {formatUsdMoney(preview.credited_usdt)}
                  </div>
                </div>
                {preview.difference_krw !== 0 && (
                  <div style={{ gridColumn: '1 / -1', color: '#D97706' }}>
                    안내 금액과 {preview.difference_krw > 0 ? '+' : '−'}
                    {formatKrw(Math.abs(preview.difference_krw))} 차이가 있어 받은 금액으로 다시 계산했습니다 (신청{' '}
                    {formatUsdMoney(preview.requested_usdt)}).
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
