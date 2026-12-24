import type { AccountStatus, AccountTier, AdminAccount } from '@/api/account';
import type React from 'react';
import { Fragment } from 'react';
import type { Account } from '../../types/account';
import { tok, type Tok } from '../../theme/tokens';
import { DataTable } from '../shared/DataTable';
import { UserTypeBadge } from '../shared/Badge';
import { AcctStatusBadge } from './AccountStatusBadge';
import { formatKstDateTime, formatSignedUsdMoney, formatUsdMoney } from '../../utils/utils';
import { challengeTierLabel } from '../../utils/revenue';

const emptyValue = '-';

export type AccountListTableRow = {
  id: string;
  mt4Login?: string | number | null;
  drawerAccount: Account;
  accountNumber: string;
  user: string;
  email: string;
  userType: 'VIP' | 'Normal';
  accountType: string;
  capital: string;
  balance: string;
  profit: string;
  profitRate: string;
  profitPos: boolean;
  period: string;
  issuedDate: string;
  initialBalance: string;
  currentBalance: string;
  leverage: string;
  status: string;
  rawStatus: AccountStatus;
};

interface AccountListTableProps {
  dark: boolean;
  tier: AccountTier;
  accounts: AdminAccount[];
  footer?: React.ReactNode;
  isLoading?: boolean;
  emptyText?: string;
  context?: 'management' | 'memberDetail';
  onRowClick?: (row: AccountListTableRow) => void;
}

// 목록 글씨 크기·색. 계좌관리 화면(챌린지·펀디드·데모)은 크고 진하게(2026-12-24 사용자 요청),
// 회원 상세의 계좌 목록은 기존 크기를 유지한다.
type CellStyle = {
  accountNumber: number;
  member: number;
  memberOpacity: number;
  value: number;
  period: number;
  demoValue: number;
  date: number;
  badge: number;
  color: string;
  padding: string;
};

const getCellStyle = (context: AccountListTableProps['context'], t: Tok): CellStyle =>
  context === 'memberDetail'
    ? { accountNumber: 11, member: 10, memberOpacity: 0.72, value: 11, period: 9.5, demoValue: 13, date: 12, badge: 10, color: t.textSec, padding: '0 16px' }
    : { accountNumber: 13, member: 12, memberOpacity: 1, value: 13, period: 12, demoValue: 14, date: 13, badge: 11, color: t.text, padding: '0 12px' };

const display = (value: unknown) =>
  value === undefined || value === null || value === '' ? emptyValue : String(value);

const formatAccountType = (value: unknown) => {
  const displayed = display(value);
  if (displayed === emptyValue || displayed.startsWith('$')) return displayed;
  return `$${displayed}`;
};

const formatProfitRate = (profit: number, capital: number) => {
  if (!Number.isFinite(profit) || !Number.isFinite(capital) || capital <= 0) {
    return '0.00%';
  }

  const value = (profit / capital) * 100;
  if (value > 0) return `+${value.toFixed(2)}%`;
  if (value < 0) return `${value.toFixed(2)}%`;
  return '0.00%';
};

const formatAccountPeriod = (account: AdminAccount) => {
  const startAt = formatKstDateTime(account.start_at);

  if (account.tier !== 'CHALLENGE') {
    return `${startAt} (GMT+9)`;
  }

  return `${startAt} ~ ${account.end_at ? formatKstDateTime(account.end_at) : emptyValue} (GMT+9)`;
};

const getAccountId = (account: AdminAccount) =>
  account.mt4_login ? String(account.mt4_login) : display(account.account_id);

const getTierLabel = (tier: AccountTier) => {
  if (tier === 'CHALLENGE') return 'Challenge';
  if (tier === 'FUNDED') return 'Funded';
  if (tier === 'LIVE') return 'Live';
  return 'Demo';
};

const getDrawerStatus = (status: AccountStatus) => {
  if (status === 'ACTIVE') return 'Active';
  if (status === 'IN_PROGRESS') return 'Active';
  if (status === 'PASSED') return 'Active';
  if (status === 'PENDING_PAYOUT') return 'Active';
  if (status === 'INACTIVE' || status === 'PENDING') return 'Inactive';
  if (status === 'BANNED') return 'Banned';
  if (status === 'CLOSED' || status === 'FAILED' || status === 'CANCELLED') return 'Closed';
  return status;
};

const getListStatus = (status: AccountStatus) => {
  if (status === 'PENDING') return '대기';
  if (status === 'ACTIVE') return '활성';
  if (status === 'IN_PROGRESS') return '진행중';
  if (status === 'PENDING_PAYOUT') return '보상금 출금중';
  if (status === 'CLOSED') return '종료';
  if (status === 'PASSED') return '통과';
  if (status === 'FAILED') return '실패';
  if (status === 'INACTIVE') return '비활성';
  if (status === 'BANNED') return '영구정지';
  if (status === 'CANCELLED') return '주문 취소';
  return status;
};

const toAccountListTableRow = (account: AdminAccount): AccountListTableRow => {
  const id = getAccountId(account);
  // Core는 상품명('Challenge ' 제외)을 계좌 유형으로 보여 준다. 상품명이 없으면 기존처럼 type_code.
  const accountType = account.product_name
    ? challengeTierLabel(account.product_name)
    : formatAccountType(account.type_code);
  const profit = formatSignedUsdMoney(account.total_profit);
  const balance = formatUsdMoney(account.balance);
  const period = formatAccountPeriod(account);

  return {
    id,
    mt4Login: account.mt4_login,
    drawerAccount: {
      id,
      accountId: account.account_id,
      mt4Login: account.mt4_login,
      size: accountType,
      type: getTierLabel(account.tier),
      period,
      balance,
      profit,
      profitColor: profit.startsWith('-')
        ? '#DC2626'
        : profit.startsWith('+')
          ? '#16A34A'
          : '#6B7280',
      status: getDrawerStatus(account.status),
    },
    accountNumber: id,
    user: display(account.user_name),
    email: display(account.user_email),
    userType: (account.user_grade ?? '').toUpperCase() === 'VIP' ? 'VIP' : 'Normal',
    accountType,
    capital: formatUsdMoney(account.capital),
    balance,
    profit,
    profitRate: formatProfitRate(account.total_profit, account.capital),
    profitPos: !profit.startsWith('-'),
    period,
    issuedDate: formatKstDateTime(account.created_at),
    initialBalance: formatUsdMoney(account.capital),
    currentBalance: balance,
    leverage: (() => {
      const value = account.leverage_override ?? account.leverage;
      return value === null || value === undefined ? emptyValue : `x${value}`;
    })(),
    status: getListStatus(account.status),
    rawStatus: account.status,
  };
};

const getColumns = (tier: AccountTier, context: AccountListTableProps['context']) => {
  const isMemberDetail = context === 'memberDetail';

  if (tier === 'LIVE') {
    if (isMemberDetail) {
      return [
        { key: 'accountNumber', label: '계좌번호', width: '25%' },
        { key: 'balance', label: '잔고', width: '25%' },
        { key: 'issuedDate', label: '발급일', width: '25%' },
        { key: 'status', label: '상태', width: '25%' },
      ];
    }

    return [
      { key: 'accountNumber', label: '계좌번호', width: '25%' },
      { key: 'balance', label: '잔고', width: '25%' },
      { key: 'issuedDate', label: '발급일', width: '25%' },
      { key: 'status', label: '상태', width: '25%' },
    ];
  }

  if (tier === 'DEMO') {
    if (isMemberDetail) {
      return [
        { key: 'accountNumber', label: '계좌번호', width: '22%' },
        // 데모 계좌 잔고는 수집하지 않음(2026-12-02) → 현재잔고 열 숨김
        // { key: 'currentBalance', label: '현재잔고', width: '18%' },
        { key: 'initialBalance', label: '초기잔고', width: '22%' },
        { key: 'leverage', label: '레버리지', width: '18%' },
        { key: 'createdDate', label: '생성일', width: '22%' },
        { key: 'status', label: '상태', width: '16%' },
      ];
    }

    return [
      { key: 'accountNumber', label: '계좌번호', width: '22%' },
      // 데모 계좌 잔고는 수집하지 않음(2026-12-02) → 현재잔고 열 숨김
      // { key: 'currentBalance', label: '현재잔고', width: '18%' },
      { key: 'initialBalance', label: '초기잔고', width: '22%' },
      { key: 'leverage', label: '레버리지', width: '18%' },
      { key: 'createdDate', label: '생성일', width: '22%' },
      { key: 'status', label: '상태', width: '16%' },
    ];
  }

  if (!isMemberDetail) {
    // 글씨를 키운 만큼 계좌번호·기간·상태 열을 넓힌 비율
    const isChallenge = tier === 'CHALLENGE';
    return [
      { key: 'account', label: '계좌번호', width: '15%' },
      { key: 'userType', label: '회원 등급', width: '7%' },
      { key: 'type', label: '계좌 유형', width: '9%' },
      { key: 'balance', label: '잔고', width: '10.5%' },
      { key: 'capital', label: isChallenge ? '자본금' : '펀디드 자본금', width: '10.5%' },
      { key: 'profit', label: '수익', width: '10%' },
      { key: 'profitRate', label: '수익률', width: '8%' },
      { key: 'period', label: isChallenge ? '챌린지 기간' : '펀디드 시작일', width: '20.5%' },
      { key: 'status', label: '상태', width: '9.5%' },
    ];
  }

  return tier === 'CHALLENGE'
    ? [
        { key: 'account', label: '계좌번호', width: '13%' },
        { key: 'userType', label: '회원 등급', width: '9%' },
        { key: 'type', label: '계좌 유형', width: '12%' },
        { key: 'balance', label: '잔고', width: '11%' },
        { key: 'capital', label: '자본금', width: '11%' },
        { key: 'profit', label: '수익', width: '10%' },
        { key: 'profitRate', label: '수익률', width: '9%' },
        { key: 'period', label: '챌린지 기간', width: '17%' },
        { key: 'status', label: '상태', width: '8%' },
      ]
    : [
        { key: 'account', label: '계좌번호', width: '13%' },
        { key: 'userType', label: '회원 등급', width: '9%' },
        { key: 'type', label: '계좌 유형', width: '12%' },
        { key: 'balance', label: '잔고', width: '11%' },
        { key: 'capital', label: '펀디드 자본금', width: '12%' },
        { key: 'profit', label: '수익', width: '10%' },
        { key: 'profitRate', label: '수익률', width: '9%' },
        { key: 'period', label: '펀디드 시작일', width: '16%' },
        { key: 'status', label: '상태', width: '8%' },
      ];
};

export function AccountListTable({
  dark,
  tier,
  accounts,
  footer,
  isLoading = false,
  emptyText = '조회 결과가 없습니다.',
  context = 'management',
  onRowClick,
}: AccountListTableProps) {
  const t = tok(dark);
  const rows = accounts.map(toAccountListTableRow);
  const cell = getCellStyle(context, t);

  return (
    <DataTable
      columns={getColumns(tier, context)}
      rows={rows}
      isLoading={isLoading}
      rowKey={(row) => `${row.id}-${row.mt4Login ?? ''}`}
      onRowClick={onRowClick}
      rowStyle={(_, index, isHovered) => ({
        height: context === 'memberDetail' ? 56 : 68,
        background: isHovered ? t.surface2 : 'transparent',
        borderBottom: index < rows.length - 1 ? `1px solid ${t.border}` : 'none',
        cursor: onRowClick ? 'pointer' : 'default',
        transition: 'background 0.1s',
      })}
      shellStyle={{
        background: t.surface,
        border: `1px solid ${t.border}`,
        borderRadius: 12,
        overflow: 'hidden',
      }}
      tableStyle={{ width: '100%', minWidth: context === 'memberDetail' ? undefined : 1080, borderCollapse: 'collapse', tableLayout: 'fixed' }}
      headerRowStyle={{
        background: t.surface2,
        height: 40,
        borderBottom: `1px solid ${t.border}`,
      }}
      headerCellStyle={{
        padding: cell.padding,
        textAlign: 'left',
        fontSize: 10,
        fontWeight: 600,
        color: t.textHint,
        letterSpacing: '0.07em',
        textTransform: 'uppercase',
        fontFamily: "'DM Sans',sans-serif",
        whiteSpace: 'nowrap',
      }}
      emptyState={
        <div style={{ padding: 24, textAlign: 'center', color: t.textHint, fontSize: 12 }}>
          {emptyText}
        </div>
      }
      footer={footer}
      rowRenderer={(row) => {
        if (tier === 'LIVE') {
          return (
            <LiveRow
              row={row}
              text={t.text}
              cell={cell}
            />
          );
        }

        if (tier === 'DEMO') {
          return (
            <DemoRow
              row={row}
              text={t.text}
              cell={cell}
            />
          );
        }

        return <ChallengeFundedRow row={row} t={t} cell={cell} />;
      }}
    />
  );
}

function AccountCell({ row, cell }: { row: AccountListTableRow; cell: CellStyle }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      <span style={{ fontSize: cell.accountNumber, fontFamily: "'DM Mono',monospace", color: 'inherit' }}>
        {row.accountNumber}
      </span>
      <span style={{ fontSize: cell.member, color: 'inherit', opacity: cell.memberOpacity, overflowWrap: 'anywhere' }}>{row.user}</span>
      <span style={{ fontSize: cell.member, color: 'inherit', opacity: cell.memberOpacity, overflowWrap: 'anywhere' }}>
        {/* 칸이 좁으면 @ 앞에서 줄을 바꾼다 */}
        {row.email.split('@').map((part, i) => (i === 0 ? part : <Fragment key={i}><wbr />@{part}</Fragment>))}
      </span>
    </div>
  );
}

function ChallengeFundedRow({
  row,
  t,
  cell,
}: {
  row: AccountListTableRow;
  t: Tok;
  cell: CellStyle;
}) {
  return (
    <>
      <td style={{ padding: cell.padding, color: t.text }}>
        <AccountCell row={row} cell={cell} />
      </td>
      <td style={{ padding: cell.padding }}>
        <UserTypeBadge type={row.userType} t={t} fontSize={cell.badge} normalColor={cell.color} />
      </td>
      <td style={{ padding: cell.padding }}>
        <span style={{ fontSize: cell.value, fontFamily: "'DM Mono',monospace", color: cell.color }}>
          {row.accountType}
        </span>
      </td>
      <td style={{ padding: cell.padding }}>
        <span style={{ fontSize: cell.value, fontFamily: "'DM Mono',monospace", color: cell.color }}>
          {row.balance}
        </span>
      </td>
      <td style={{ padding: cell.padding }}>
        <span style={{ fontSize: cell.value, fontFamily: "'DM Mono',monospace", color: cell.color }}>
          {row.capital}
        </span>
      </td>
      <td style={{ padding: cell.padding }}>
        <PerformanceText value={row.profit} positive={row.profitPos} fontSize={cell.value} />
      </td>
      <td style={{ padding: cell.padding }}>
        <PerformanceText value={row.profitRate} positive={row.profitPos} fontSize={cell.value} />
      </td>
      <td style={{ padding: cell.padding }}>
        <span
          style={{
            fontSize: cell.period,
            fontFamily: "'DM Mono',monospace",
            color: cell.color,
            whiteSpace: 'nowrap',
          }}
        >
          {(() => {
            const sepIndex = row.period.indexOf(' ~ ');
            if (sepIndex < 0) return row.period;
            return (
              <>
                {row.period.slice(0, sepIndex + 2)}
                <br />
                {row.period.slice(sepIndex + 3)}
              </>
            );
          })()}
        </span>
      </td>
      <td style={{ padding: cell.padding }}>
        <AcctStatusBadge status={row.status} fontSize={cell.badge} />
      </td>
    </>
  );
}

function LiveRow({
  row,
  text,
  cell,
}: {
  row: AccountListTableRow;
  text: string;
  cell: CellStyle;
}) {
  return (
    <>
      <td style={{ padding: cell.padding, color: text }}>
        <AccountCell row={row} cell={cell} />
      </td>
      <td style={{ padding: cell.padding, fontSize: cell.demoValue, color: text, fontFamily: "'DM Mono', monospace" }}>
        {row.balance}
      </td>
      <DateCell value={row.issuedDate} cell={cell} />
      <StatusCell status={row.status} cell={cell} />
    </>
  );
}

function DemoRow({
  row,
  text,
  cell,
}: {
  row: AccountListTableRow;
  text: string;
  cell: CellStyle;
}) {
  return (
    <>
      <td style={{ padding: cell.padding, color: text }}>
        <AccountCell row={row} cell={cell} />
      </td>
      {/* 현재잔고 열 숨김 (데모 계좌 잔고 미수집, 2026-12-02)
      <td style={{ padding: cell.padding, fontSize: cell.demoValue, color: text, fontFamily: "'DM Mono', monospace" }}>
        {row.currentBalance}
      </td>
      */}
      <td style={{ padding: cell.padding, fontSize: cell.demoValue, color: text, fontFamily: "'DM Mono', monospace" }}>
        {row.initialBalance}
      </td>
      <td style={{ padding: cell.padding, fontSize: cell.demoValue, color: text, fontFamily: "'DM Mono', monospace", fontWeight: 600 }}>
        {row.leverage}
      </td>
      <DateCell value={row.issuedDate} cell={cell} />
      <StatusCell status={row.status} cell={cell} />
    </>
  );
}

function DateCell({ value, cell }: { value: string; cell: CellStyle }) {
  return (
    <td
      style={{
        padding: cell.padding,
        fontSize: cell.date,
        color: cell.color,
        fontFamily: "'DM Mono', monospace",
        whiteSpace: 'nowrap',
      }}
    >
      {value}
    </td>
  );
}

function StatusCell({ status, cell }: { status: string; cell: CellStyle }) {
  return (
    <td style={{ padding: cell.padding }}>
      <AcctStatusBadge status={status} fontSize={cell.badge} />
    </td>
  );
}

function PerformanceText({ value, positive, fontSize }: { value: string; positive: boolean; fontSize: number }) {
  return (
    <span
      style={{
        fontSize,
        fontFamily: "'DM Mono',monospace",
        color: positive ? '#16A34A' : '#DC2626',
      }}
    >
      {value}
    </span>
  );
}
