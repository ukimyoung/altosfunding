export type BadgeColor = { bg: string; color: string; border: string };

const statusBadgeByDisplayStatus: Record<string, BadgeColor> = {
  Pending: {
    bg: 'rgba(217,119,6,0.1)',
    color: '#D97706',
    border: 'rgba(217,119,6,0.2)',
  },
  Completed: {
    bg: 'rgba(22,163,74,0.1)',
    color: '#16A34A',
    border: 'rgba(22,163,74,0.2)',
  },
  Failed: {
    bg: 'rgba(220,38,38,0.1)',
    color: '#DC2626',
    border: 'rgba(220,38,38,0.2)',
  },
};

const fallbackStatusBadge: BadgeColor = {
  bg: 'rgba(255,255,255,0.08)',
  color: '#8B8FA8',
  border: 'rgba(255,255,255,0.08)',
};

export const getWalletStatusBadge = (displayStatus: string): BadgeColor =>
  statusBadgeByDisplayStatus[displayStatus] ?? fallbackStatusBadge;

// 원화(KRW) 입금은 서버 유형이 External Wallet이라 화면에서 '계좌 입금'으로 바꿔 보여 준다
export const isKrwDeposit = (transfer: { method?: string | null }) => transfer.method === 'KRW';

export const getWalletTypeLabel = (transfer: { method?: string | null; display_tx_type: string }) =>
  isKrwDeposit(transfer) ? '계좌 입금 (KRW)' : transfer.display_tx_type;

export const formatKrw = (value: number | null | undefined) =>
  typeof value === 'number' ? `₩${value.toLocaleString('ko-KR')}` : '—';

// 원화 신청의 송금 기한이 지났는지 (만료 EXPIRED 포함)
export const isKrwOverdue = (transfer: { status: string; quote_expires_at?: string | null }) =>
  transfer.status === 'EXPIRED' ||
  (transfer.status === 'PENDING' &&
    !!transfer.quote_expires_at &&
    new Date(transfer.quote_expires_at).getTime() < Date.now());
