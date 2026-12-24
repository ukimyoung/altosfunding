import { useState } from 'react';
import { X, Copy } from 'lucide-react';
import type { KrwApproval, KrwWithdrawalApproval, WalletTransaction } from '../../../api/wallet';
import { useWalletRejectReasonOptionsQuery } from '../../queries/rejectReasons';
import { Toast } from '../shared/Toast';
import { copyTextToClipboard, formatKstDateTime, formatUsdMoney } from '../../utils/utils';
import { getWalletStatusBadge, getWalletTypeLabel, isKrwDeposit, isKrwWithdrawal } from '../../utils/walletDisplay';
import { KrwDepositSection, type KrwApprovalState } from './KrwDepositSection';
import { KrwWithdrawalSection } from './KrwWithdrawalSection';
import { useCan } from '../../queries/permissions';
import type { PayoutApproveMode } from '../../../api/wallet';
import { usePayoutHedgeCheckQuery, usePayoutNewsCheckQuery } from '../../queries/payout';
import { PayoutNewsCheckSection } from './PayoutNewsCheckSection';
import { PayoutHedgeCheckSection } from './PayoutHedgeCheckSection';

const CUSTOM_REASON = '__custom__';

interface TransactionDetailModalProps {
  transfer: WalletTransaction;
  dark: boolean;
  mode: 'readonly' | 'approval';
  onClose: () => void;
  onApprove?: (
    requestId: string | number,
    txHash?: string,
    krw?: KrwApproval,
    krwWithdrawal?: KrwWithdrawalApproval,
    payout?: { mode: PayoutApproveMode; note: string | null },
  ) => void | Promise<void>;
  /** reason=한국어, reasonEn=영어(비면 회원에게 한국어가 보인다) */
  onReject?: (requestId: string | number, reason: string, reasonEn: string | null) => void | Promise<void>;
}

export function TransactionDetailModal({
  transfer,
  dark,
  mode,
  onClose,
  onApprove,
  onReject,
}: TransactionDetailModalProps) {
  const { can } = useCan();
  const [showRejectSection, setShowRejectSection] = useState(false);
  // 고른 사유 id. CUSTOM_REASON이면 직접 입력 (한국어 필수, 영어 선택)
  const [rejectReason, setRejectReason] = useState('');
  const [customReason, setCustomReason] = useState('');
  const [customReasonEn, setCustomReasonEn] = useState('');
  // 반려 사유 목록은 운영 관리 > 입출금 반려 사유 관리에서 관리 (입금/출금별)
  const reasonOptions = useWalletRejectReasonOptionsQuery(transfer.direction === 'IN' ? 'IN' : 'OUT', showRejectSection);
  const selectedReason = reasonOptions.data?.find((r) => r.id === rejectReason);
  const [showApproveConfirm, setShowApproveConfirm] = useState(false);
  const [showRejectConfirm, setShowRejectConfirm] = useState(false);
  const [txHashInput, setTxHashInput] = useState(transfer.tx_hash ?? '');
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'warning' } | null>(null);
  // 원화 입금: 받은 원화·입금 시각·미리 계산 결과
  const isKrwIn = isKrwDeposit(transfer);
  // 원화 출금: 송금 시각·메모 (TXID 대신)
  const isKrwOut = isKrwWithdrawal(transfer);
  const isKrw = isKrwIn || isKrwOut;
  const [krwApproval, setKrwApproval] = useState<KrwApprovalState | null>(null);
  const krwEditable =
    mode === 'approval' && isKrwIn && (transfer.status === 'PENDING' || transfer.status === 'EXPIRED');
  const [krwWithdrawalApproval, setKrwWithdrawalApproval] = useState<KrwWithdrawalApproval | null>(null);
  const krwWithdrawalEditable = mode === 'approval' && isKrwOut && transfer.status === 'REQUESTED';
  // 펀디드 수익 출금: 뉴스 거래 점검 결과와 승인 방식 (승인(전액) · 거절(계좌 정지) · 걸린 거래 수익 빼고 지급)
  const isPayout = transfer.source === 'PAYOUT_REQ';
  const payoutId = isPayout ? Number(transfer.ref_id ?? transfer.id) : null;
  const newsCheck = usePayoutNewsCheckQuery(payoutId);
  // 양방(헤지) 거래 점검: 다른 펀디드 계좌와의 짝. '빼고 지급' 금액은 뉴스·양방 합산 (두 API 모두 같은 값)
  const hedgeCheck = usePayoutHedgeCheckQuery(payoutId);
  const excludePreview = hedgeCheck.data?.exclude_preview ?? newsCheck.data?.exclude_preview ?? null;
  const newsStatus = newsCheck.data?.current?.status;
  const hedgeStatus = hedgeCheck.data?.current?.status;
  // 점검 결과가 나오기 전(대기 중) 승인은 막지 않고 경고만 (2026-12-14 사용자 결정)
  const checksWaiting = [newsStatus === 'WAITING' && '뉴스 거래 점검', hedgeStatus === 'WAITING' && '양방 거래 점검'].filter(Boolean) as string[];
  const canExclude = Boolean(excludePreview?.available);
  const [payoutMode, setPayoutMode] = useState<PayoutApproveMode>('FULL');
  const [approveNote, setApproveNote] = useState('');

  const t = {
    surface: dark ? '#0F1829' : '#ffffff',
    surface2: dark ? '#1A2035' : '#F4F5F7',
    border: dark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.09)',
    text: dark ? '#E8EAF0' : '#1A1A1A',
    textSec: dark ? '#8B8FA8' : '#4A4A58',
    textHint: dark ? '#5A6080' : '#A0A0AA',
    accent: '#7C6AF7',
  };

  const typeBadge = {
    Reward: { bg: 'rgba(22,163,74,0.1)', color: '#16A34A', border: 'rgba(22,163,74,0.2)' },
    'External Wallet': {
      bg: 'rgba(217,119,6,0.1)',
      color: '#D97706',
      border: 'rgba(217,119,6,0.2)',
    },
    Payout: { bg: 'rgba(37,99,235,0.1)', color: '#2563EB', border: 'rgba(37,99,235,0.2)' },
    'Live Trading Account': {
      bg: 'rgba(220,38,38,0.1)',
      color: '#DC2626',
      border: 'rgba(220,38,38,0.2)',
    },
    KRW: { bg: 'rgba(37,99,235,0.1)', color: '#2563EB', border: 'rgba(37,99,235,0.2)' },
  }[isKrw ? 'KRW' : transfer.display_tx_type] || {
    bg: 'rgba(255,255,255,0.08)',
    color: '#8B8FA8',
    border: 'rgba(255,255,255,0.08)',
  };

  const statusLabel = transfer.display_status ?? transfer.status;
  const statusBadge = getWalletStatusBadge(statusLabel);

  const isWithdrawal = transfer.direction === 'OUT';
  const showExternalWalletWithdrawalBreakdown =
    isWithdrawal && transfer.display_tx_type === 'External Wallet' && !isKrwOut;
  const withdrawalAmount = Math.abs(transfer.amount);
  const withdrawalFee = Math.abs(transfer.fee);
  const withdrawalNetAmount = withdrawalAmount - withdrawalFee;
  const shouldShowTxHash = transfer.source !== 'PAYOUT_REQ' && !isKrw;
  const requiresTxHash = isWithdrawal && transfer.source !== 'PAYOUT_REQ' && !isKrwOut;
  const txHashValue = requiresTxHash ? txHashInput : (transfer.tx_hash ?? '');
  const txHashBadge = requiresTxHash
    ? {
        label: '어드민 입력 필요',
        bg: 'rgba(217,119,6,0.1)',
        color: '#D97706',
        border: 'rgba(217,119,6,0.2)',
      }
    : {
        label: '유저 입력값',
        bg: 'rgba(124,106,247,0.12)',
        color: '#7C6AF7',
        border: 'rgba(124,106,247,0.2)',
      };

  const handleCopyTxid = async () => {
    if (txHashValue) {
      const copied = await copyTextToClipboard(txHashValue);
      setToast({
        message: copied ? '복사되었습니다' : '복사에 실패했습니다',
        type: copied ? 'success' : 'warning',
      });
    }
  };

  const handleApproveClick = (nextMode: PayoutApproveMode = 'FULL') => {
    if (mode === 'approval') {
      setPayoutMode(nextMode);
      setShowApproveConfirm(true);
    }
  };

  const handleRejectClick = () => {
    setShowRejectSection(true);
  };

  const handleCancelReject = () => {
    setShowRejectSection(false);
    setRejectReason('');
    setCustomReason('');
    setCustomReasonEn('');
  };

  const isCustomReason = rejectReason === CUSTOM_REASON;
  const isRejectConfirmDisabled = isCustomReason ? !customReason.trim() : !selectedReason;

  const isApproveConfirmDisabled =
    mode === 'approval' &&
    ((requiresTxHash && !txHashInput.trim()) ||
      (krwEditable && !krwApproval) ||
      (krwWithdrawalEditable && !krwWithdrawalApproval));

  const handleConfirmApprove = () => {
    setShowApproveConfirm(false);
    void onApprove?.(
      transfer.id,
      requiresTxHash ? txHashInput.trim() : undefined,
      krwEditable && krwApproval
        ? { received_krw: krwApproval.received_krw, received_at: krwApproval.received_at }
        : undefined,
      krwWithdrawalEditable && krwWithdrawalApproval ? krwWithdrawalApproval : undefined,
      isPayout ? { mode: payoutMode, note: approveNote.trim() || null } : undefined,
    );
  };

  const handleConfirmReject = () => {
    if (isRejectConfirmDisabled) {
      return;
    }
    setShowRejectConfirm(false);
    if (isCustomReason) {
      void onReject?.(transfer.id, customReason.trim(), customReasonEn.trim() || null);
    } else if (selectedReason) {
      void onReject?.(transfer.id, selectedReason.ko, selectedReason.en || null);
    }
  };

  if (showApproveConfirm) {
    return (
      <div
        onClick={() => setShowApproveConfirm(false)}
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: 'rgba(0,0,0,0.6)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1001,
        }}
      >
        <div
          onClick={(e) => e.stopPropagation()}
          style={{
            background: t.surface,
            borderRadius: 12,
            width: 400,
            padding: 24,
            border: `1px solid ${t.border}`,
          }}
        >
          <div style={{ fontSize: 16, fontWeight: 600, color: t.text, marginBottom: 12 }}>
            {isPayout ? (payoutMode === 'EXCLUDE_NEWS' ? '걸린 거래 수익 빼고 지급' : '승인 (전액)') : '입출금 승인'}
          </div>
          <div style={{ fontSize: 13, color: t.textSec, lineHeight: 1.6, marginBottom: isPayout ? 16 : 24 }}>
            {isPayout && payoutMode === 'EXCLUDE_NEWS' && excludePreview ? (
              <>
                걸린 거래(뉴스·양방) 이익 {formatUsdMoney(excludePreview.excluded_profit)}를 빼고{' '}
                <strong style={{ color: '#16A34A' }}>{formatUsdMoney(excludePreview.amount)}</strong>를 지급합니다
                (전액이면 {formatUsdMoney(excludePreview.full_amount)}). MT4에서는 수익 전액을 차감하고, 뺀 수익은 회수됩니다.
              </>
            ) : isPayout ? (
              <>
                수익 전액 기준으로 <strong style={{ color: '#16A34A' }}>{formatUsdMoney(Math.abs(transfer.amount))}</strong>를 지급합니다.
                {newsCheck.data?.current?.status === 'HITS' && (
                  <span style={{ color: '#DC2626' }}> 뉴스 거래 점검에 걸린 거래가 {newsCheck.data.current.hit_trades_count}건 있습니다.</span>
                )}
                {hedgeCheck.data?.current?.status === 'HITS' && (
                  <span style={{ color: '#DC2626' }}> 양방 의심 거래가 {hedgeCheck.data.current.paired_trades_count}건 있습니다.</span>
                )}
              </>
            ) : krwEditable && krwApproval?.preview ? (
              <>
                받은 금액 ₩{krwApproval.received_krw.toLocaleString('ko-KR')}으로{' '}
                <strong style={{ color: '#16A34A' }}>
                  {formatUsdMoney(krwApproval.preview.credited_usdt)}
                </strong>
                를 회원 지갑에 적립합니다. 승인하시겠습니까?
              </>
            ) : krwWithdrawalEditable ? (
              <>
                회원 계좌({transfer.bank_name} {transfer.account_number})로{' '}
                <strong style={{ color: '#2563EB' }}>
                  ₩{(transfer.krw_withdrawal?.payout_krw ?? transfer.krw_amount ?? 0).toLocaleString('ko-KR')}
                </strong>
                을 송금했나요? 승인하면 출금이 완료되고 회원에게 메일이 발송됩니다.
              </>
            ) : (
              '해당 입출금 요청을 승인하시겠습니까?'
            )}
          </div>
          {isPayout && checksWaiting.length > 0 && (
            <div
              style={{
                padding: '10px 12px', borderRadius: 8, marginBottom: 12, fontSize: 12, lineHeight: 1.6,
                background: dark ? 'rgba(245,158,11,0.12)' : '#FFFBEB', color: dark ? '#FBBF24' : '#B45309',
              }}
            >
              {checksWaiting.join('·')} 결과가 아직 나오지 않았습니다. 지금 승인하면 점검 결과를 보지 않고 처리합니다.
            </div>
          )}
          {isPayout && (
            <textarea
              value={approveNote}
              onChange={(e) => setApproveNote(e.target.value)}
              maxLength={500}
              rows={2}
              placeholder="메모 (선택, 처리 이력에 남습니다)"
              style={{
                width: '100%', boxSizing: 'border-box', padding: '8px 12px', borderRadius: 8, marginBottom: 16,
                border: `1px solid ${t.border}`, background: t.surface2, color: t.text, fontSize: 13, resize: 'none',
              }}
            />
          )}
          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <button
              onClick={() => setShowApproveConfirm(false)}
              style={{
                height: 36,
                padding: '0 16px',
                borderRadius: 8,
                border: 'none',
                background: t.surface2,
                color: t.textSec,
                fontSize: 13,
                fontWeight: 500,
                cursor: 'pointer',
              }}
            >
              취소
            </button>
            <button
              onClick={handleConfirmApprove}
              disabled={isApproveConfirmDisabled}
              style={{
                height: 36,
                padding: '0 16px',
                borderRadius: 8,
                border: 'none',
                background: isApproveConfirmDisabled ? t.surface2 : '#16A34A',
                color: isApproveConfirmDisabled ? t.textSec : '#fff',
                fontSize: 13,
                fontWeight: 500,
                cursor: isApproveConfirmDisabled ? 'not-allowed' : 'pointer',
              }}
            >
              승인 확정
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (showRejectConfirm) {
    return (
      <div
        onClick={() => setShowRejectConfirm(false)}
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: 'rgba(0,0,0,0.6)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1001,
        }}
      >
        <div
          onClick={(e) => e.stopPropagation()}
          style={{
            background: t.surface,
            borderRadius: 12,
            width: 400,
            padding: 24,
            border: `1px solid ${t.border}`,
          }}
        >
          <div style={{ fontSize: 16, fontWeight: 600, color: t.text, marginBottom: 12 }}>
            입출금 반려
          </div>
          <div style={{ fontSize: 13, color: t.textSec, lineHeight: 1.6, marginBottom: 24 }}>
            {isPayout
              ? '출금을 거절하면 계좌가 정지(INACTIVE)되고 거래 잠금이 유지됩니다. 다시 거래하게 하려면 계좌 관리에서 활성 복귀해야 합니다. 거절하시겠습니까?'
              : '해당 입출금 요청을 반려하시겠습니까?'}
          </div>
          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <button
              onClick={() => setShowRejectConfirm(false)}
              style={{
                height: 36,
                padding: '0 16px',
                borderRadius: 8,
                border: 'none',
                background: t.surface2,
                color: t.textSec,
                fontSize: 13,
                fontWeight: 500,
                cursor: 'pointer',
              }}
            >
              취소
            </button>
            <button
              onClick={handleConfirmReject}
              style={{
                height: 36,
                padding: '0 16px',
                borderRadius: 8,
                border: 'none',
                background: '#DC2626',
                color: '#fff',
                fontSize: 13,
                fontWeight: 500,
                cursor: 'pointer',
              }}
            >
              반려 확정
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div
      onClick={onClose}
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        background: 'rgba(0,0,0,0.6)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 1000,
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          background: t.surface,
          borderRadius: 12,
          width: isPayout ? 760 : 560,
          maxHeight: '90vh',
          overflow: 'hidden',
          display: 'flex',
          flexDirection: 'column',
          border: `1px solid ${t.border}`,
        }}
      >
        {/* Header */}
        <div
          style={{
            padding: '20px 24px',
            borderBottom: `1px solid ${t.border}`,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <span style={{ fontSize: 16, fontWeight: 600, color: t.text }}>입출금 상세</span>
          <button
            onClick={onClose}
            style={{
              width: 28,
              height: 28,
              borderRadius: 6,
              border: 'none',
              background: t.surface2,
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: t.textSec,
            }}
          >
            <X size={16} />
          </button>
        </div>

        {/* Content */}
        <div style={{ flex: 1, overflowY: 'auto', padding: 24 }}>
          {/* User Info Card */}
          <div
            style={{
              padding: 16,
              borderRadius: 8,
              background: t.surface2,
              marginBottom: 16,
            }}
          >
            <div style={{ fontSize: 11, color: t.textSec, marginBottom: 8 }}>유저 정보</div>
            <div style={{ fontSize: 14, fontWeight: 500, color: t.text, marginBottom: 4 }}>
              {transfer.user_nickname}
            </div>
            <div style={{ fontSize: 12, color: t.textHint }}>{transfer.user_email}</div>
          </div>

          {/* Amount Cards */}
          <div
            style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 16 }}
          >
            <div
              style={{
                padding: 12,
                borderRadius: 8,
                background: transfer.direction === 'IN' ? 'rgba(22,163,74,0.1)' : t.surface2,
                border:
                  transfer.direction === 'IN'
                    ? '1px solid rgba(22,163,74,0.2)'
                    : `1px solid ${t.border}`,
              }}
            >
              <div
                style={{
                  fontSize: 11,
                  color: transfer.direction === 'IN' ? '#16A34A' : t.textSec,
                  marginBottom: 4,
                }}
              >
                입금
              </div>
              <div
                style={{
                  fontSize: 17,
                  fontWeight: 600,
                  color: transfer.direction === 'IN' ? '#16A34A' : t.textHint,
                  fontFamily: "'DM Mono', monospace",
                }}
              >
                {transfer.direction === 'IN' ? formatUsdMoney(transfer.amount) : '—'}
              </div>
            </div>
            <div
              style={{
                padding: 12,
                borderRadius: 8,
                background: transfer.direction === 'OUT' ? 'rgba(220,38,38,0.1)' : t.surface2,
                border:
                  transfer.direction === 'OUT'
                    ? '1px solid rgba(220,38,38,0.2)'
                    : `1px solid ${t.border}`,
              }}
            >
              <div
                style={{
                  fontSize: 11,
                  color: transfer.direction === 'OUT' ? '#DC2626' : t.textSec,
                  marginBottom: 4,
                }}
              >
                출금
              </div>
              <div
                style={{
                  fontSize: 17,
                  fontWeight: 600,
                  color: transfer.direction === 'OUT' ? '#DC2626' : t.textHint,
                  fontFamily: "'DM Mono', monospace",
                  textAlign: 'left',
                }}
              >
                {transfer.direction === 'OUT'
                  ? `-${formatUsdMoney(withdrawalAmount)}`
                  : '—'}
              </div>
              {showExternalWalletWithdrawalBreakdown && (
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: '1fr 1fr',
                    gap: 12,
                    marginTop: 10,
                    paddingTop: 10,
                    borderTop: '1px solid rgba(220,38,38,0.2)',
                  }}
                >
                  <div>
                    <div style={{ marginBottom: 5, fontSize: 10, color: t.textSec }}>수수료</div>
                    <div
                      style={{
                        fontSize: 11,
                        color: '#DC2626',
                        fontFamily: "'DM Mono', monospace",
                      }}
                    >
                      -{formatUsdMoney(withdrawalFee)}
                    </div>
                  </div>
                  <div>
                    <div style={{ marginBottom: 5, fontSize: 10, color: t.textSec }}>실수령액</div>
                    <div
                      style={{
                        fontSize: 11,
                        fontWeight: 600,
                        color: t.text,
                        fontFamily: "'DM Mono', monospace",
                      }}
                    >
                      {formatUsdMoney(withdrawalNetAmount)}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>

          {isKrwOut && (
            <KrwWithdrawalSection
              transfer={transfer}
              t={t}
              editable={krwWithdrawalEditable}
              onChange={setKrwWithdrawalApproval}
              onCopied={(ok) =>
                setToast({ message: ok ? '복사되었습니다' : '복사에 실패했습니다', type: ok ? 'success' : 'warning' })
              }
            />
          )}

          {isKrwIn && (
            <KrwDepositSection
              transfer={transfer}
              t={t}
              editable={krwEditable}
              onChange={setKrwApproval}
            />
          )}

          {/* Detail Fields */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginBottom: 16 }}>
            <DetailField label="유형" value={getWalletTypeLabel(transfer)} badge={typeBadge} t={t} />
            <DetailField label="출처 계좌" value={transfer.source_account || '—'} t={t} />
            {shouldShowTxHash && (
              <div>
                <div
                  style={{
                    fontSize: 11,
                    color: t.textSec,
                    marginBottom: 4,
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                  }}
                >
                  <span>TXID</span>
                  <span
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      padding: '2px 8px',
                      borderRadius: 9999,
                      fontSize: 10,
                      fontWeight: 600,
                      background: txHashBadge.bg,
                      color: txHashBadge.color,
                      border: `1px solid ${txHashBadge.border}`,
                    }}
                  >
                    {txHashBadge.label}
                  </span>
                </div>
                {requiresTxHash && mode === 'approval' ? (
                  <input
                    type="text"
                    value={txHashInput}
                    onChange={(e) => setTxHashInput(e.target.value)}
                    placeholder="송금 완료 후 TXID를 입력하세요"
                    style={{
                      width: '100%',
                      boxSizing: 'border-box',
                      padding: '10px 12px',
                      borderRadius: 8,
                      border: `1px solid ${t.border}`,
                      background: t.surface2,
                      color: t.text,
                      fontSize: 12,
                      fontFamily: "'DM Mono', monospace",
                    }}
                  />
                ) : (
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                      padding: '10px 12px',
                      borderRadius: 8,
                      background: t.surface2,
                    }}
                  >
                    <span
                      style={{
                        flex: 1,
                        fontSize: 12,
                        color: txHashValue ? t.text : t.textHint,
                        fontFamily: "'DM Mono', monospace",
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                      }}
                    >
                      {txHashValue || '—'}
                    </span>
                    {txHashValue && (
                      <button
                        onClick={() => void handleCopyTxid()}
                        style={{
                          padding: 6,
                          borderRadius: 6,
                          border: 'none',
                          background: 'transparent',
                          cursor: 'pointer',
                          color: t.textHint,
                          display: 'flex',
                          alignItems: 'center',
                        }}
                      >
                        <Copy size={14} />
                      </button>
                    )}
                  </div>
                )}
              </div>
            )}
            <DetailField label="상태" value={statusLabel} badge={statusBadge} t={t} />
            {transfer.reject_reason && (
              <DetailField
                label="반려 사유"
                value={
                  transfer.reject_reason_en && transfer.reject_reason_en !== transfer.reject_reason
                    ? `${transfer.reject_reason} / ${transfer.reject_reason_en}`
                    : transfer.reject_reason
                }
                t={t}
              />
            )}
            {!isKrw && (
              <>
                <DetailField label="네트워크" value={transfer.network || '—'} t={t} />
                {transfer.tx_type === 'DEPOSIT' ? (
                  <>
                    <DetailField label="입금 주소" value={transfer.deposit_address || '—'} t={t} mono />
                    {transfer.deposit_address && transfer.deposit_address_is_current === false && (
                      <div
                        style={{
                          padding: '8px 12px',
                          borderRadius: 8,
                          background: dark ? 'rgba(245,158,11,0.12)' : '#FFFBEB',
                          color: dark ? '#FBBF24' : '#B45309',
                          fontSize: 12,
                          lineHeight: 1.6,
                        }}
                      >
                        이전 입금 주소로 신청된 건입니다. 지금 등록된 주소와 달라서, 위 주소의 지갑에서 입금을 확인해 주세요.
                      </div>
                    )}
                  </>
                ) : (
                  <DetailField label="지갑 주소" value={transfer.wallet_address || '—'} t={t} mono />
                )}
              </>
            )}
            {isKrwIn && transfer.received_at ? (
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                <DetailField label="신청일시" value={formatKstDateTime(transfer.created_at)} t={t} />
                <DetailField label="통장 입금 일시" value={formatKstDateTime(transfer.received_at)} t={t} />
              </div>
            ) : (
              <DetailField label="신청일시" value={formatKstDateTime(transfer.created_at)} t={t} />
            )}
          </div>

          {isPayout && payoutId != null && (
            <>
              <PayoutNewsCheckSection payoutId={payoutId} t={t} dark={dark} canRecheck={can('payout.approve')} />
              <PayoutHedgeCheckSection
                payoutId={payoutId}
                t={t}
                dark={dark}
                canAct={can('payout.approve') && mode === 'approval'}
              />
            </>
          )}

          {/* Reject Section (Approval mode only) */}
          {mode === 'approval' && showRejectSection && (
            <div style={{ marginBottom: 20 }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: t.text, marginBottom: 12 }}>
                반려 사유 선택 <span style={{ color: '#DC2626' }}>*</span>
              </div>
              <select
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                style={{
                  width: '100%',
                  height: 36,
                  padding: '0 12px',
                  borderRadius: 8,
                  border: `1px solid ${t.border}`,
                  background: t.surface2,
                  color: t.text,
                  fontSize: 13,
                  marginBottom: 12,
                }}
              >
                <option value="">{reasonOptions.isLoading ? '사유 목록을 불러오는 중입니다' : '사유를 선택하세요'}</option>
                {(reasonOptions.data ?? []).map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.ko}
                  </option>
                ))}
                <option value={CUSTOM_REASON}>직접 입력</option>
              </select>
              {reasonOptions.isError && (
                <div style={{ fontSize: 12, color: '#DC2626', marginBottom: 12 }}>
                  반려 사유 목록을 불러오지 못했습니다. '직접 입력'으로 반려할 수 있습니다.
                </div>
              )}
              {selectedReason && (
                <div style={{ fontSize: 12, color: t.textSec, marginBottom: 4 }}>
                  회원에게 보이는 영어 사유: <span style={{ color: t.text }}>{selectedReason.en || selectedReason.ko}</span>
                </div>
              )}
              {isCustomReason && (
                <textarea
                  value={customReason}
                  onChange={(e) => setCustomReason(e.target.value)}
                  placeholder="반려 사유를 입력하세요"
                  rows={3}
                  style={{
                    width: '100%',
                    boxSizing: 'border-box',
                    padding: '10px 12px',
                    borderRadius: 8,
                    border: `1px solid ${t.border}`,
                    background: t.surface2,
                    color: t.text,
                    fontSize: 13,
                    fontFamily: "'Noto Sans KR', sans-serif",
                    resize: 'vertical',
                  }}
                />
              )}
              {isCustomReason && (
                <>
                  <div style={{ fontSize: 12, fontWeight: 500, color: t.textSec, margin: '10px 0 6px' }}>
                    영어 사유 (선택)
                  </div>
                  <input
                    value={customReasonEn}
                    onChange={(e) => setCustomReasonEn(e.target.value)}
                    placeholder="비워 두면 영어를 쓰는 회원에게도 위 한국어 사유가 보입니다"
                    maxLength={500}
                    style={{
                      width: '100%',
                      boxSizing: 'border-box',
                      height: 36,
                      padding: '0 12px',
                      borderRadius: 8,
                      border: `1px solid ${t.border}`,
                      background: t.surface2,
                      color: t.text,
                      fontSize: 13,
                    }}
                  />
                </>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div
          style={{
            padding: '16px 24px',
            borderTop: `1px solid ${t.border}`,
            display: 'flex',
            justifyContent: 'space-between',
          }}
        >
          <button
            onClick={onClose}
            style={{
              height: 36,
              padding: '0 16px',
              borderRadius: 8,
              border: `1px solid ${t.border}`,
              background: 'transparent',
              color: t.textSec,
              fontSize: 13,
              fontWeight: 500,
              cursor: 'pointer',
            }}
          >
            닫기
          </button>

          {mode === 'approval' && !showRejectSection && can('wallet_tx.approve') && (
            <div style={{ display: 'flex', gap: 8 }}>
              <button
                onClick={handleRejectClick}
                style={{
                  height: 36,
                  padding: '0 16px',
                  borderRadius: 8,
                  border: '1px solid #DC2626',
                  background: 'transparent',
                  color: '#DC2626',
                  fontSize: 13,
                  fontWeight: 500,
                  cursor: 'pointer',
                }}
              >
                {isPayout ? '거절 (계좌 정지)' : '반려'}
              </button>
              {isPayout && (
                <button
                  onClick={() => handleApproveClick('EXCLUDE_NEWS')}
                  disabled={!canExclude}
                  title={canExclude ? undefined : '뉴스·양방 거래 점검에 걸린 이익 거래가 없거나 점검이 끝나지 않았습니다'}
                  style={{
                    height: 36,
                    padding: '0 16px',
                    borderRadius: 8,
                    border: canExclude ? '1px solid #D97706' : `1px solid ${t.border}`,
                    background: 'transparent',
                    color: canExclude ? '#D97706' : t.textHint,
                    fontSize: 13,
                    fontWeight: 500,
                    cursor: canExclude ? 'pointer' : 'not-allowed',
                  }}
                >
                  걸린 거래 수익 빼고 지급
                </button>
              )}
              <button
                onClick={() => handleApproveClick('FULL')}
                disabled={isApproveConfirmDisabled}
                style={{
                  height: 36,
                  padding: '0 16px',
                  borderRadius: 8,
                  border: 'none',
                  background: isApproveConfirmDisabled ? t.surface2 : '#16A34A',
                  color: isApproveConfirmDisabled ? t.textSec : '#fff',
                  fontSize: 13,
                  fontWeight: 500,
                  cursor: isApproveConfirmDisabled ? 'not-allowed' : 'pointer',
                }}
              >
                {isPayout ? '승인 (전액)' : '승인'}
              </button>
            </div>
          )}

          {mode === 'approval' && showRejectSection && (
            <div style={{ display: 'flex', gap: 8 }}>
              <button
                onClick={handleCancelReject}
                style={{
                  height: 36,
                  padding: '0 16px',
                  borderRadius: 8,
                  border: `1px solid ${t.border}`,
                  background: 'transparent',
                  color: t.textSec,
                  fontSize: 13,
                  fontWeight: 500,
                  cursor: 'pointer',
                }}
              >
                취소
              </button>
              <button
                onClick={() => setShowRejectConfirm(true)}
                disabled={isRejectConfirmDisabled}
                style={{
                  height: 36,
                  padding: '0 16px',
                  borderRadius: 8,
                  border: 'none',
                  background: isRejectConfirmDisabled ? t.surface2 : '#DC2626',
                  color: isRejectConfirmDisabled ? t.textSec : '#fff',
                  fontSize: 13,
                  fontWeight: 500,
                  cursor: isRejectConfirmDisabled ? 'not-allowed' : 'pointer',
                }}
              >
                반려 확정
              </button>
            </div>
          )}
        </div>
      </div>
      {toast && (
        <Toast
          message={toast.message}
          type={toast.type}
          dark={dark}
          onDone={() => setToast(null)}
        />
      )}
    </div>
  );
}

function DetailField({
  label,
  value,
  badge,
  t,
  mono,
}: {
  label: string;
  value: string;
  badge?: { bg: string; color: string; border: string };
  t: any;
  mono?: boolean;
}) {
  return (
    <div>
      <div style={{ fontSize: 11, color: t.textSec, marginBottom: 4 }}>{label}</div>
      {badge ? (
        <span
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            padding: '4px 10px',
            borderRadius: 9999,
            fontSize: 11,
            fontWeight: 600,
            background: badge.bg,
            color: badge.color,
            border: `1px solid ${badge.border}`,
          }}
        >
          {value}
        </span>
      ) : (
        <div
          style={{
            padding: '10px 12px',
            borderRadius: 8,
            background: t.surface2,
            fontSize: 13,
            color: t.text,
            fontFamily: mono ? "'DM Mono', monospace" : 'inherit',
            wordBreak: mono ? 'break-all' : 'normal',
          }}
        >
          {value}
        </div>
      )}
    </div>
  );
}
