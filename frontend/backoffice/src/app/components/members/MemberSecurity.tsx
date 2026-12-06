import { useState } from 'react';
import type * as React from 'react';
import { Check, ShieldCheck, ShieldOff } from 'lucide-react';
import { ModalCloseBtn } from '../shared/ModalCloseButton';
import { tok } from '../../theme/tokens';
import { useGetUserSecurityHistoryQuery } from '../../queries/users';
import type {
  SecurityHistoryItem,
  UpdateUserSecurityRequest,
  User,
  UserKycStatus,
} from '@/api/user';

type Tok = ReturnType<typeof tok>;

const emptyValue = '-';

const formatKstDate = (value?: string | null) => {
  if (!value) return emptyValue;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Seoul',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(date);
  const get = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((part) => part.type === type)?.value ?? '';
  return `${get('year')}-${get('month')}-${get('day')} (GMT+9)`;
};

const formatKstDateTime = (value?: string | null) => {
  if (!value) return emptyValue;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
};

/** 회원 상세 '보안' 카드 안의 소제목 (KYC 인증 현황·이메일 인증 현황·2단계 인증(2FA) 현황) */
export function SecuritySubTitle({
  title,
  hint,
  t,
}: {
  title: string;
  hint?: string;
  t: Tok;
}) {
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        marginBottom: 8,
      }}
    >
      <span
        style={{
          fontSize: 11,
          fontWeight: 600,
          color: t.textSec,
          fontFamily: "'Noto Sans KR',sans-serif",
        }}
      >
        {title}
      </span>
      {hint ? (
        <span style={{ fontSize: 10, color: t.textHint, fontFamily: "'Noto Sans KR',sans-serif" }}>
          {hint}
        </span>
      ) : null}
    </div>
  );
}

function StatusRow({
  bg,
  border,
  icon,
  label,
  labelColor,
  right,
  t,
}: {
  bg: string;
  border: string;
  icon: React.ReactNode;
  label: string;
  labelColor: string;
  right: string;
  t: Tok;
}) {
  return (
    <div
      style={{
        background: bg,
        border: `1px solid ${border}`,
        borderRadius: 8,
        padding: '10px 14px',
        display: 'flex',
        alignItems: 'center',
        gap: 10,
      }}
    >
      {icon}
      <span
        style={{
          flex: 1,
          fontSize: 12,
          fontWeight: 600,
          color: labelColor,
          fontFamily: "'Noto Sans KR',sans-serif",
        }}
      >
        {label}
      </span>
      <span style={{ fontSize: 10, color: t.textHint, whiteSpace: 'nowrap' }}>{right}</span>
    </div>
  );
}

const greyDot = (t: Tok) => (
  <div
    style={{ width: 10, height: 10, borderRadius: '50%', background: t.textHint, flexShrink: 0 }}
  />
);

export function EmailVerifiedStatus({ user, t }: { user?: User | null; t: Tok }) {
  if (user?.email_verified) {
    return (
      <StatusRow
        t={t}
        bg="rgba(22,163,74,0.07)"
        border="rgba(22,163,74,0.2)"
        icon={<Check size={14} strokeWidth={2.5} style={{ color: '#16A34A', flexShrink: 0 }} />}
        label="Verified"
        labelColor="#16A34A"
        right={user.email_verified_at ? `인증일: ${formatKstDate(user.email_verified_at)}` : '이메일 인증 완료'}
      />
    );
  }
  return (
    <StatusRow
      t={t}
      bg="rgba(251,191,36,0.06)"
      border="rgba(217,119,6,0.25)"
      icon={
        <div
          style={{
            width: 14,
            height: 14,
            borderRadius: '50%',
            border: '1.5px dashed #D97706',
            flexShrink: 0,
          }}
        />
      }
      label="Unverified"
      labelColor="#D97706"
      right="이메일 인증 전 · 로그인 불가"
    />
  );
}

export function TwoFactorStatus({ user, t }: { user?: User | null; t: Tok }) {
  if (user?.is_2fa_enabled) {
    return (
      <StatusRow
        t={t}
        bg="rgba(22,163,74,0.07)"
        border="rgba(22,163,74,0.2)"
        icon={<ShieldCheck size={14} strokeWidth={2.25} style={{ color: '#16A34A', flexShrink: 0 }} />}
        label="Enabled"
        labelColor="#16A34A"
        right="OTP 앱 사용 중"
      />
    );
  }
  return (
    <StatusRow
      t={t}
      bg={t.surface2}
      border={t.border}
      icon={greyDot(t)}
      label="Disabled"
      labelColor={t.textHint}
      right="2단계 인증을 설정하지 않은 상태"
    />
  );
}

// ───────────────────────────── 정보수정 슬라이드 패널 ─────────────────────────────

const KYC_OPTIONS: Array<{ value: UserKycStatus; label: string }> = [
  { value: 'NONE', label: 'None' },
  { value: 'PENDING', label: 'Unverified' },
  { value: 'APPROVED', label: 'Approved' },
  { value: 'REJECTED', label: 'Rejected' },
];

const KYC_LABEL: Record<string, string> = {
  NONE: 'None',
  PENDING: 'Unverified (심사 중)',
  APPROVED: 'Approved',
  REJECTED: 'Rejected',
};

const ITEM_LABEL: Record<string, string> = {
  KYC: 'KYC 인증',
  EMAIL_VERIFIED: '이메일 인증',
  TWO_FACTOR: '2단계 인증',
};

const VALUE_LABEL: Record<string, string> = {
  ...KYC_LABEL,
  VERIFIED: '인증 완료',
  UNVERIFIED: '미인증',
  ENABLED: '사용',
  DISABLED: '해제',
};

function SectionTitle({ children, t }: { children: string; t: Tok }) {
  return (
    <div
      style={{
        fontSize: 11,
        fontWeight: 600,
        color: t.textSec,
        letterSpacing: '0.07em',
        textTransform: 'uppercase',
        fontFamily: "'DM Sans','Noto Sans KR',sans-serif",
        borderBottom: `1px solid ${t.border}`,
        paddingBottom: 8,
        marginBottom: 14,
      }}
    >
      {children}
    </div>
  );
}

function Segmented<T extends string | boolean>({
  options,
  value,
  onChange,
  t,
}: {
  options: Array<{ value: T; label: string; disabled?: boolean }>;
  value: T;
  onChange: (value: T) => void;
  t: Tok;
}) {
  return (
    <div style={{ display: 'flex', gap: 8 }}>
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={String(option.value)}
            type="button"
            disabled={option.disabled}
            onClick={() => onChange(option.value)}
            style={{
              flex: 1,
              height: 36,
              borderRadius: 8,
              border: active ? 'none' : `1px solid ${t.border}`,
              background: active ? t.accent : 'transparent',
              color: active ? '#fff' : t.textSec,
              cursor: option.disabled ? 'not-allowed' : 'pointer',
              opacity: option.disabled && !active ? 0.45 : 1,
              fontSize: 13,
              fontWeight: 500,
              fontFamily: "'DM Sans','Noto Sans KR',sans-serif",
            }}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

function Hint({ children, t, tone = 'normal' }: { children: React.ReactNode; t: Tok; tone?: 'normal' | 'warn' }) {
  if (tone === 'warn') {
    return (
      <div
        style={{
          marginTop: 8,
          padding: '8px 12px',
          borderRadius: 8,
          fontSize: 12,
          lineHeight: 1.6,
          background: 'rgba(245,158,11,0.12)',
          color: '#B45309',
        }}
      >
        {children}
      </div>
    );
  }
  return <div style={{ fontSize: 11, color: t.textSec, marginTop: 6, lineHeight: 1.6 }}>{children}</div>;
}

const textareaStyle = (t: Tok): React.CSSProperties => ({
  width: '100%',
  padding: '10px 12px',
  borderRadius: 8,
  border: `1px solid ${t.border}`,
  background: t.surface2,
  color: t.text,
  fontSize: 13,
  fontFamily: "'Noto Sans KR','DM Sans',sans-serif",
  resize: 'vertical',
  boxSizing: 'border-box',
  outline: 'none',
});

const labelStyle = (t: Tok): React.CSSProperties => ({
  display: 'block',
  fontSize: 12,
  fontWeight: 500,
  color: t.textSec,
  marginBottom: 6,
  fontFamily: "'Noto Sans KR','DM Sans',sans-serif",
});

function HistoryList({ items, t }: { items: SecurityHistoryItem[]; t: Tok }) {
  if (!items.length) {
    return <div style={{ fontSize: 12, color: t.textHint, padding: '6px 0' }}>변경 이력이 없습니다.</div>;
  }
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      {items.map((item) => (
        <div
          key={item.id}
          style={{
            padding: '10px 12px',
            border: `1px solid ${t.border}`,
            borderRadius: 8,
            background: t.surface2,
            fontSize: 12,
            color: t.text,
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, marginBottom: 4 }}>
            <span style={{ fontWeight: 600 }}>
              {ITEM_LABEL[item.item] ?? item.item}: {VALUE_LABEL[item.from_value] ?? item.from_value} →{' '}
              {VALUE_LABEL[item.to_value] ?? item.to_value}
            </span>
            <span style={{ fontSize: 11, color: t.textHint, whiteSpace: 'nowrap' }}>
              {formatKstDateTime(item.created_at)}
            </span>
          </div>
          <div style={{ color: t.textSec, lineHeight: 1.5 }}>사유: {item.reason}</div>
          <div style={{ fontSize: 11, color: t.textHint, marginTop: 2 }}>
            처리자: {item.changed_by_email ?? emptyValue}
          </div>
        </div>
      ))}
    </div>
  );
}

export function MemberSecurityDrawer({
  user,
  dark,
  onClose,
  onSave,
  saving,
}: {
  user: User;
  dark: boolean;
  onClose: () => void;
  onSave: (payload: UpdateUserSecurityRequest) => void;
  saving: boolean;
}) {
  const t = tok(dark);
  const currentKyc: UserKycStatus = user.kyc_status ?? 'NONE';
  const [kyc, setKyc] = useState<UserKycStatus>(currentKyc);
  const [rejectReason, setRejectReason] = useState(user.kyc_reject_reason ?? '');
  const [emailVerified, setEmailVerified] = useState<boolean>(Boolean(user.email_verified));
  const [twoFactorOn, setTwoFactorOn] = useState<boolean>(Boolean(user.is_2fa_enabled));
  const [reason, setReason] = useState('');
  const historyQuery = useGetUserSecurityHistoryQuery(user.id);
  const isAdmin = user.role === 'ADMIN';

  const kycChanged =
    kyc !== currentKyc ||
    (kyc === 'REJECTED' && rejectReason.trim() !== (user.kyc_reject_reason ?? '').trim());
  const emailChanged = emailVerified !== Boolean(user.email_verified);
  const twoFactorChanged = twoFactorOn !== Boolean(user.is_2fa_enabled);
  const anyChanged = kycChanged || emailChanged || twoFactorChanged;
  const rejectReasonMissing = kyc === 'REJECTED' && !rejectReason.trim();
  const canSave = anyChanged && reason.trim().length > 0 && !rejectReasonMissing && !saving;

  const handleSave = () => {
    if (!canSave) return;
    onSave({
      kyc_status: kycChanged ? kyc : undefined,
      kyc_reject_reason: kycChanged && kyc === 'REJECTED' ? rejectReason.trim() : undefined,
      email_verified: emailChanged ? true : undefined,
      disable_2fa: twoFactorChanged ? true : undefined,
      reason: reason.trim(),
    });
  };

  const displayName =
    [user.first_name, user.last_name].filter(Boolean).join(' ').trim() || emptyValue;

  return (
    <>
      <div
        onClick={onClose}
        style={{ position: 'fixed', inset: 0, zIndex: 90, background: 'rgba(0,0,0,0.5)' }}
      />
      <div
        style={{
          position: 'fixed',
          top: 0,
          right: 0,
          bottom: 0,
          width: 560,
          maxWidth: '100vw',
          zIndex: 95,
          background: t.surface,
          borderLeft: `1px solid ${t.border}`,
          display: 'flex',
          flexDirection: 'column',
          boxShadow: '-4px 0 32px rgba(0,0,0,0.15)',
          fontFamily: "'DM Sans','Noto Sans KR',sans-serif",
        }}
      >
        <div style={{ padding: '20px 24px', borderBottom: `1px solid ${t.border}`, flexShrink: 0 }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              marginBottom: 6,
            }}
          >
            <span style={{ fontSize: 16, fontWeight: 600, color: t.text }}>보안 정보 수정</span>
            <ModalCloseBtn onClick={onClose} t={t} />
          </div>
          <div style={{ fontSize: 12, color: t.textSec }}>
            {displayName} · {user.uid || emptyValue}
          </div>
        </div>

        <div style={{ flex: 1, overflowY: 'auto', padding: 24 }}>
          {/* KYC */}
          <SectionTitle t={t}>KYC 인증 현황</SectionTitle>
          <div style={{ marginBottom: 28 }}>
            <Segmented<UserKycStatus>
              t={t}
              value={kyc}
              onChange={setKyc}
              options={KYC_OPTIONS.map((o) => ({ value: o.value, label: o.label }))}
            />
            <Hint t={t}>
              현재: {KYC_LABEL[currentKyc] ?? currentKyc}. Unverified는 '솔루션 검토 중' 상태입니다. 승인·반려로
              바꾸면 회원에게 안내 메일이 발송됩니다.
            </Hint>
            {kyc === 'REJECTED' ? (
              <div style={{ marginTop: 12 }}>
                <label style={labelStyle(t)}>
                  반려 사유 (회원에게 표시)<span style={{ color: '#DC2626' }}>*</span>
                </label>
                <textarea
                  value={rejectReason}
                  onChange={(event) => setRejectReason(event.target.value)}
                  rows={2}
                  maxLength={500}
                  placeholder="예: 신분증 사진이 흐려 확인할 수 없습니다."
                  style={textareaStyle(t)}
                />
              </div>
            ) : null}
            {kycChanged ? (
              <Hint t={t} tone="warn">
                KYC는 Sumsub 솔루션이 자동 처리합니다. 수동으로 바꾼 뒤에도 Sumsub 심사 결과가 들어오면 그 결과로 다시
                바뀝니다.
              </Hint>
            ) : null}
          </div>

          {/* 이메일 인증 */}
          <SectionTitle t={t}>이메일 인증 현황</SectionTitle>
          <div style={{ marginBottom: 28 }}>
            <Segmented<boolean>
              t={t}
              value={emailVerified}
              onChange={setEmailVerified}
              options={[
                { value: false, label: 'Unverified', disabled: Boolean(user.email_verified) },
                { value: true, label: 'Verified' },
              ]}
            />
            <Hint t={t}>
              {user.email_verified
                ? `인증일: ${formatKstDate(user.email_verified_at)}. 인증된 이메일은 미인증으로 되돌릴 수 없습니다.`
                : '이메일 미인증 회원은 로그인할 수 없습니다. Verified로 바꾸면 바로 로그인할 수 있습니다.'}
            </Hint>
          </div>

          {/* 2FA */}
          <SectionTitle t={t}>2단계 인증(2FA) 현황</SectionTitle>
          <div style={{ marginBottom: 28 }}>
            <Segmented<boolean>
              t={t}
              value={twoFactorOn}
              onChange={setTwoFactorOn}
              options={[
                { value: true, label: 'Enabled', disabled: !user.is_2fa_enabled || isAdmin },
                { value: false, label: 'Disabled', disabled: isAdmin },
              ]}
            />
            <Hint t={t}>
              {isAdmin
                ? '관리자 계정의 2단계 인증은 시스템 > 관리자 계정에서 초기화합니다.'
                : '관리자는 2단계 인증을 켤 수 없고 해제(초기화)만 할 수 있습니다. 켜기는 회원이 웹 보안 설정에서 직접 합니다.'}
            </Hint>
            {twoFactorChanged ? (
              <Hint t={t} tone="warn">
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                  <ShieldOff size={13} strokeWidth={2} />
                  해제하면 OTP 앱 연결과 백업 코드가 지워지고, 회원의 모든 기기에서 로그아웃됩니다.
                </span>
              </Hint>
            ) : null}
          </div>

          {/* 사유 */}
          <SectionTitle t={t}>변경 사유</SectionTitle>
          <div style={{ marginBottom: 28 }}>
            <label style={labelStyle(t)}>
              사유<span style={{ color: '#DC2626' }}>*</span>
            </label>
            <textarea
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              rows={2}
              maxLength={500}
              placeholder="예: 회원 요청으로 휴대폰 분실에 따른 2단계 인증 해제"
              style={textareaStyle(t)}
            />
            <Hint t={t}>저장할 때 OTP(또는 비밀번호)를 한 번 더 확인하며, 변경 내용은 아래 이력에 남습니다.</Hint>
          </div>

          <SectionTitle t={t}>변경 이력</SectionTitle>
          {historyQuery.isLoading ? (
            <div style={{ fontSize: 12, color: t.textHint }}>불러오는 중...</div>
          ) : (
            <HistoryList items={historyQuery.data?.items ?? []} t={t} />
          )}
        </div>

        <div
          style={{
            padding: '16px 24px',
            borderTop: `1px solid ${t.border}`,
            display: 'flex',
            justifyContent: 'space-between',
            gap: 8,
            flexShrink: 0,
          }}
        >
          <button
            onClick={onClose}
            disabled={saving}
            style={{
              height: 36,
              padding: '0 20px',
              borderRadius: 8,
              border: `1px solid ${t.border2}`,
              background: 'transparent',
              color: t.textSec,
              fontSize: 13,
              fontWeight: 500,
              cursor: saving ? 'default' : 'pointer',
            }}
          >
            취소
          </button>
          <button
            onClick={handleSave}
            disabled={!canSave}
            style={{
              height: 36,
              padding: '0 20px',
              borderRadius: 8,
              border: 'none',
              background: t.accent,
              color: '#fff',
              fontSize: 13,
              fontWeight: 600,
              cursor: canSave ? 'pointer' : 'default',
              opacity: canSave ? 1 : 0.5,
            }}
          >
            {saving ? '저장 중...' : '저장'}
          </button>
        </div>
      </div>
    </>
  );
}
