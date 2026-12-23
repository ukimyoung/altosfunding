import { useMemo, useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { AlertTriangle } from 'lucide-react';
import { getApiErrorMessage } from '@altosfunding/shared/api/errors';
import type { ChallengeOrderAccount, OrderCancelResult, OrderCancelWalletKind } from '@/api/order';
import { getPurchaseStatusConfig } from '../../constants/purchaseHistory';
import { useCancelOrderMutation, useChallengeOrderQuery, useOrderCancelPreviewQuery } from '../../queries/orders';
import { useCan } from '../../queries/permissions';
import { tok } from '../../theme/tokens';
import type { Tok } from '../../theme/tokens';
import { formatKstDateTime, formatUsdMoney } from '../../utils/utils';
import { ModalCloseBtn } from '../shared/ModalCloseButton';

// 재무/정산 > 전체구매/결제이력: 주문 상세와 대회 시작 전 주문 취소(환불).
// 계좌 단위로 골라 취소한다. 금액·회수 내용은 서버가 실제 취소와 같은 계산으로 미리 보여 준다.

const DANGER = '#DC2626';
const REASON_MAX = 500;

const ACCOUNT_STATUS_LABEL: Record<string, string> = {
  PENDING: '대회 시작 전',
  ACTIVE: '진행 중',
  IN_PROGRESS: '진행 중',
  PASSED: '통과',
  FAILED: '실패',
  CLOSED: '종료',
  INACTIVE: '비활성',
  BANNED: '영구정지',
};

const WALLET_LABEL: Record<OrderCancelWalletKind, string> = {
  REFUND: '구매 회원 환불',
  IB_COMMISSION: 'IB 커미션 회수',
  COUPON_COMMISSION: '쿠폰 커미션 회수',
  REFERRAL_REWARD: '추천인 리워드 회수',
};

const accountStatus = (account: ChallengeOrderAccount) => {
  if (account.provision_status === 'QUEUED') return { label: '발급 중', color: '#D97706' };
  if (account.provision_status === 'FAILED') return { label: '발급 실패 · 환불', color: '#6B7280' };
  if (account.status === 'CANCELLED') return { label: '취소 · 환불', color: DANGER };
  return { label: ACCOUNT_STATUS_LABEL[account.status] ?? account.status, color: undefined };
};

export function OrderDetailModal({
  orderId,
  dark,
  onClose,
  onCancelled,
}: {
  orderId: string;
  dark: boolean;
  onClose: () => void;
  onCancelled: (message: string) => void;
}) {
  const t = tok(dark);
  const { can } = useCan();
  const { data: order, error } = useChallengeOrderQuery(orderId);
  const [cancelling, setCancelling] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [reason, setReason] = useState('');
  const mutation = useCancelOrderMutation(orderId);

  const cancellable = useMemo(() => order?.accounts.filter((a) => a.cancellable) ?? [], [order]);
  const preview = useOrderCancelPreviewQuery(orderId, selected, cancelling && !mutation.isPending && !mutation.isSuccess);
  const previewReady = Boolean(preview.data) && !preview.isFetching && !preview.isError;
  const busy = mutation.isPending;
  const canSubmit = previewReady && reason.trim().length > 0 && !busy;

  const close = () => {
    if (!busy) onClose();
  };
  const startCancel = () => {
    mutation.reset();
    setSelected(cancellable.map((a) => a.account_id));
    setCancelling(true);
  };
  const toggle = (id: string) =>
    // 고른 순서와 상관없이 목록 순서로 둔다
    setSelected((prev) =>
      cancellable.map((a) => a.account_id).filter((x) => (x === id ? !prev.includes(id) : prev.includes(x))),
    );
  const submit = () => {
    if (!canSubmit) return;
    mutation.mutate(
      { accountIds: selected, reason: reason.trim() },
      {
        onSuccess: (res) => {
          onCancelled(`계좌 ${res.quantity}개를 취소하고 ${formatUsdMoney(res.refund_amount)}를 환불했습니다`);
          onClose();
        },
      },
    );
  };

  const status = order && getPurchaseStatusConfig(order.status);
  const cancelRecords = order?.accounts.filter((a) => a.cancel) ?? [];
  const th: CSSProperties = { padding: '9px 12px', fontSize: 11, fontWeight: 600, color: t.textHint, textAlign: 'left', whiteSpace: 'nowrap' };
  const td: CSSProperties = { padding: '10px 12px', fontSize: 13, color: t.text, borderTop: `1px solid ${t.border}` };

  return (
    <div
      onClick={close}
      style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={cancelling ? '주문 취소' : '주문 상세'}
        onClick={(e) => e.stopPropagation()}
        style={{ width: 'min(720px, calc(100vw - 48px))', maxHeight: '92vh', display: 'flex', flexDirection: 'column', background: t.surface, borderRadius: 14, border: `1px solid ${t.border}`, boxShadow: '0 20px 50px rgba(0,0,0,0.25)' }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '16px 22px', borderBottom: `1px solid ${t.border}` }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <span style={{ fontSize: 16, fontWeight: 600, color: cancelling ? DANGER : t.text }}>{cancelling ? '주문 취소' : '주문 상세'}</span>
            <span style={{ fontSize: 13, color: t.textSec, fontFamily: "'DM Mono', monospace" }}>{orderId}</span>
            {status && (
              <span style={{ padding: '3px 10px', borderRadius: 9999, fontSize: 11, fontWeight: 600, background: status.bg, color: status.color, border: `1px solid ${status.border}` }}>
                {status.label}
              </span>
            )}
          </div>
          <ModalCloseBtn onClick={close} t={t} />
        </div>

        <div style={{ padding: '18px 22px', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 18 }}>
          {!order && (
            <div style={{ padding: 32, textAlign: 'center', fontSize: 13, color: t.textHint }}>
              {error ? getApiErrorMessage(error, '주문을 불러오지 못했습니다.') : '주문을 불러오는 중입니다.'}
            </div>
          )}

          {order && !cancelling && (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '14px 24px' }}>
              <Info t={t} label="구매자" value={order.user_nickname || '-'} sub={`${order.user_email} · ${order.uid}`} />
              <Info t={t} label="상품" value={order.product_name} sub={`${formatUsdMoney(order.unit_price ?? 0)} × ${order.quantity}개`} />
              <Info
                t={t}
                label="결제 금액"
                value={formatUsdMoney(order.total_price)}
                sub={order.coupon_code ? `쿠폰 ${order.coupon_code} (-${formatUsdMoney(order.coupon_discount_amount ?? 0)})` : undefined}
              />
              <Info
                t={t}
                label="환불 금액"
                value={formatUsdMoney(order.refunded_amount)}
                sub={order.refunded_quantity > 0 ? `${order.refunded_quantity}개 환불` : undefined}
              />
              <Info t={t} label="결제일 (KST)" value={formatKstDateTime(order.created_at)} />
              <Info
                t={t}
                label="대회 기간 (KST)"
                value={order.challenge_start_at ? `${formatKstDateTime(order.challenge_start_at)} ~` : '-'}
                sub={order.challenge_end_at ? formatKstDateTime(order.challenge_end_at) : undefined}
              />
            </div>
          )}

          {order && (
            <div>
              <div style={{ fontSize: 13, fontWeight: 600, color: t.text, marginBottom: 8 }}>
                {cancelling ? '취소할 계좌' : `계좌 (${order.accounts.length})`}
              </div>
              <div style={{ border: `1px solid ${t.border}`, borderRadius: 10, overflow: 'hidden' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                  <thead style={{ background: t.surface2 }}>
                    <tr>
                      {cancelling && <th style={{ ...th, width: 24 }} />}
                      <th style={th}>MT4 계좌</th>
                      <th style={th}>상태</th>
                      <th style={{ ...th, textAlign: 'right' }}>결제 금액</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(cancelling ? cancellable : order.accounts).map((a) => {
                      const s = accountStatus(a);
                      return (
                        <tr key={a.account_id} onClick={cancelling && !busy ? () => toggle(a.account_id) : undefined} style={{ cursor: cancelling ? 'pointer' : 'default' }}>
                          {cancelling && (
                            <td style={td}>
                              <input
                                type="checkbox"
                                aria-label={`MT4 ${a.mt4_login} 선택`}
                                checked={selected.includes(a.account_id)}
                                disabled={busy}
                                onClick={(e) => e.stopPropagation()}
                                onChange={() => toggle(a.account_id)}
                                style={{ accentColor: DANGER, display: 'block' }}
                              />
                            </td>
                          )}
                          <td style={{ ...td, fontFamily: "'DM Mono', monospace" }}>{a.mt4_login ?? '-'}</td>
                          <td style={{ ...td, color: s.color ?? t.text }}>{s.label}</td>
                          <td style={{ ...td, textAlign: 'right', fontFamily: "'DM Mono', monospace" }}>{formatUsdMoney(a.paid_amount)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {order && !cancelling && cancelRecords.length > 0 && (
            <div>
              <div style={{ fontSize: 13, fontWeight: 600, color: t.text, marginBottom: 8 }}>취소 이력</div>
              {cancelRecords.map((a) => (
                <div key={a.account_id} style={{ fontSize: 12, color: t.textSec, lineHeight: 1.7, overflowWrap: 'anywhere' }}>
                  MT4 {a.mt4_login} · {formatKstDateTime(a.cancel!.cancelled_at)} · {a.cancel!.admin_name ?? '관리자'} · 사유: {a.cancel!.reason ?? '-'}
                </div>
              ))}
            </div>
          )}

          {order && cancelling && (
            <>
              <CancelPreview
                t={t}
                empty={selected.length === 0}
                data={previewReady ? preview.data : undefined}
                error={preview.isError ? getApiErrorMessage(preview.error, '취소 내용을 계산하지 못했습니다.') : null}
              />
              <label style={{ fontSize: 13, fontWeight: 600, color: t.text }}>
                취소 사유 <span style={{ color: DANGER }}>*</span>
                <span style={{ fontWeight: 400, fontSize: 12, color: t.textHint, marginLeft: 6 }}>이력에만 남고 회원에게는 보이지 않습니다</span>
                <textarea
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  maxLength={REASON_MAX}
                  disabled={busy}
                  rows={3}
                  placeholder="예: 회원 요청 (1:1 문의)"
                  style={{ display: 'block', width: '100%', marginTop: 8, padding: '10px 12px', borderRadius: 8, border: `1px solid ${t.border2}`, background: t.surface2, color: t.text, fontSize: 13, fontFamily: 'inherit', fontWeight: 400, boxSizing: 'border-box', resize: 'vertical', outline: 'none' }}
                />
              </label>
              {mutation.isError && (
                <div role="alert" style={{ fontSize: 12, color: DANGER }}>{getApiErrorMessage(mutation.error, '주문을 취소하지 못했습니다.')}</div>
              )}
            </>
          )}
        </div>

        {order && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '12px 22px', borderTop: `1px solid ${t.border}` }}>
            <div style={{ flex: 1, fontSize: 12, color: t.textHint }}>
              {!cancelling && order.status !== 'REFUNDED' && order.cancel_blocked}
            </div>
            {cancelling ? (
              <>
                <Button t={t} onClick={() => setCancelling(false)} disabled={busy}>돌아가기</Button>
                <Button t={t} danger onClick={submit} disabled={!canSubmit}>
                  {busy ? '처리 중' : `계좌 ${selected.length}개 취소하고 환불`}
                </Button>
              </>
            ) : (
              <>
                {can('order.execute') && cancellable.length > 0 && <Button t={t} danger onClick={startCancel}>주문 취소</Button>}
                <Button t={t} onClick={close}>닫기</Button>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function CancelPreview({ t, empty, data, error }: { t: Tok; empty: boolean; data?: OrderCancelResult; error: string | null }) {
  let body: ReactNode;
  if (empty) body = '취소할 계좌를 하나 이상 골라 주세요.';
  else if (error) body = <span style={{ color: DANGER }}>{error}</span>;
  else if (!data) body = '환불·회수 금액을 계산하는 중입니다.';
  else {
    body = (
      <>
        {data.wallets.map((w) => (
          <div key={`${w.uid}-${w.kind}`} style={{ display: 'grid', gridTemplateColumns: '130px 1fr auto', gap: 12, padding: '5px 0', alignItems: 'baseline' }}>
            <span style={{ color: t.textSec }}>{WALLET_LABEL[w.kind]}</span>
            <span style={{ color: t.text }}>{w.name || '-'} <span style={{ color: t.textHint, fontSize: 11 }}>{w.uid}</span></span>
            <span style={{ textAlign: 'right', fontFamily: "'DM Mono', monospace", color: w.kind === 'REFUND' ? '#16A34A' : DANGER }}>
              {w.kind === 'REFUND' ? '+' : '-'}{formatUsdMoney(w.amount)}
              <span style={{ display: 'block', fontSize: 11, color: w.balance_after < 0 ? DANGER : t.textHint }}>
                취소 뒤 잔액 {formatUsdMoney(w.balance_after)}
              </span>
            </span>
          </div>
        ))}
        {data.wallets.length === 0 && <div>결제 금액이 0이라 환불·회수할 금액이 없습니다.</div>}
        {data.referral_reward === 'REJECTED' && <div style={{ paddingTop: 5 }}>지급 대기 중인 추천인 리워드는 반려됩니다.</div>}
        {data.wallets.some((w) => w.balance_after < 0) && (
          <div style={{ display: 'flex', gap: 6, alignItems: 'center', paddingTop: 6, color: DANGER }}>
            <AlertTriangle size={13} /> 이미 쓴 커미션이 있어 잔액이 마이너스가 되는 회원이 있습니다. 채워질 때까지 출금이 막힙니다.
          </div>
        )}
      </>
    );
  }
  return (
    <div>
      <div style={{ fontSize: 13, fontWeight: 600, color: t.text, marginBottom: 8 }}>취소하면 바뀌는 금액</div>
      <div style={{ background: t.surface2, borderRadius: 10, padding: '12px 14px', fontSize: 13, color: t.textSec, minHeight: 44 }}>{body}</div>
      <div style={{ fontSize: 12, color: t.textHint, marginTop: 8, lineHeight: 1.6 }}>
        취소한 계좌는 되돌릴 수 없고 대회에 참가할 수 없습니다. 회원에게 취소·환불 안내 메일이 나갑니다.
      </div>
    </div>
  );
}

function Info({ t, label, value, sub }: { t: Tok; label: string; value: string; sub?: string }) {
  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ fontSize: 11, color: t.textHint, marginBottom: 4 }}>{label}</div>
      <div style={{ fontSize: 14, fontWeight: 500, color: t.text }}>{value}</div>
      {sub && <div style={{ fontSize: 12, color: t.textSec, marginTop: 2, overflowWrap: 'anywhere' }}>{sub}</div>}
    </div>
  );
}

function Button({ t, danger, disabled, onClick, children }: { t: Tok; danger?: boolean; disabled?: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      style={{ height: 36, padding: '0 16px', borderRadius: 8, border: 'none', background: danger ? DANGER : t.surface2, color: danger ? '#fff' : t.textSec, fontSize: 13, fontWeight: danger ? 600 : 500, cursor: disabled ? 'not-allowed' : 'pointer', opacity: disabled ? 0.5 : 1 }}
    >
      {children}
    </button>
  );
}
