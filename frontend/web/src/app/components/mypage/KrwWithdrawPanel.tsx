// 출금 팝업의 '원화(KRW) 출금' 탭.
// 1) 출금할 USDT 금액·받는 계좌 입력 → 받을 원화 계산(수수료 차감)
// 2) 내용 확인 + 보안 인증(이메일 코드·OTP, 켠 회원만) → 신청 (USDT는 바로 잔액에서 빠지고 받을 원화 고정)
// 3) 접수 완료. 관리자가 처리하기 전에는 취소할 수 있다 (처리 대기 목록에서도 취소 가능).
import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import axios from 'axios';
import { ArrowUpRight, CheckCircle2, Clock, Landmark, Shield, Wallet } from 'lucide-react';
import {
  cancelKrwWithdraw,
  createKrwWithdraw,
  getKrwWithdrawConfig,
  getKrwWithdrawQuote,
  type KrwBankAccount,
  type KrwWithdrawConfig,
  type KrwWithdrawQuote,
  type KrwWithdrawRequest,
} from '@/api/krwWithdrawal';
import { sendVerificationEmail } from '@/api/signup';
import { useLocale } from '@/app/i18n/LocaleContext';
import {
  krwWithdrawTranslations,
  type KrwWithdrawTranslations,
} from '@/app/i18n/locales/mypage/krwWithdraw';
import { useMeQuery } from '@/app/queries/profile';
import { walletsQueryKeys } from '@/app/queries/wallets';
import {
  FieldError,
  Footer,
  GuideRow,
  InfoBox,
  Notice,
  PanelBody,
  PrimaryButton,
  Row,
  SecondaryButton,
  useDebounced,
} from './KrwDepositPanel';

export const krwWithdrawConfigKey = ['krwWithdraw', 'config'] as const;

export const useKrwWithdrawConfig = (enabled: boolean) =>
  useQuery({
    queryKey: krwWithdrawConfigKey,
    queryFn: getKrwWithdrawConfig,
    enabled,
    staleTime: 15_000,
  });

const fill = (template: string, values: Record<string, string | number>) =>
  Object.entries(values).reduce((s, [k, v]) => s.replaceAll(`{${k}}`, String(v)), template);

const won = (value: number) => value.toLocaleString('ko-KR');
const usdt = (value: number) =>
  value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const rateText = (value: number) =>
  value.toLocaleString('ko-KR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const maskAccount = (value: string) => (value.length > 4 ? `${'*'.repeat(value.length - 4)}${value.slice(-4)}` : value);

const errorCode = (error: unknown) =>
  axios.isAxiosError<{ error_code?: string }>(error) ? error.response?.data?.error_code : undefined;

const apiError = (error: unknown, t: KrwWithdrawTranslations) => {
  const code = errorCode(error);
  return (code && t.apiErrorMessages[code]) || t.requestFailed;
};

const AMOUNT_PATTERN = /^\d+(\.\d{1,2})?$/;
const ACCOUNT_PATTERN = /^\d{6,20}$/;
const CODE_PATTERN = /^\d{6}$/;

const inputClass = (hasError: boolean) =>
  `w-full rounded-lg border bg-[#1a1a24] px-4 py-2.5 text-sm text-white placeholder:text-gray-500 transition-colors focus:border-[#0052FF] focus:outline-none ${
    hasError ? 'border-red-500' : 'border-[#2a2a3a]'
  }`;

type Props = {
  /** 출금 가능 잔액 (USDT) */
  balance: number;
  onClose: () => void;
  onGoToKyc: () => void;
  /** 신청·취소로 잔액이 바뀌었을 때 */
  onBalanceChanged: () => void;
};

type Draft = { amount: string; account: KrwBankAccount; quote: KrwWithdrawQuote };

export function KrwWithdrawPanel({ balance, onClose, onGoToKyc, onBalanceChanged }: Props) {
  const { locale } = useLocale();
  const t = krwWithdrawTranslations[locale] ?? krwWithdrawTranslations.en;
  const configQuery = useKrwWithdrawConfig(true);
  const [step, setStep] = useState<'form' | 'confirm' | 'done'>('form');
  const [draft, setDraft] = useState<Draft | null>(null);
  const [created, setCreated] = useState<KrwWithdrawRequest | null>(null);
  const [formMessage, setFormMessage] = useState<string | null>(null);

  if (configQuery.isLoading) {
    return (
      <PanelBody>
        <p className="py-10 text-center text-sm text-gray-400">{t.loading}</p>
      </PanelBody>
    );
  }
  if (configQuery.isError || !configQuery.data) {
    return (
      <>
        <PanelBody>
          <Notice tone="error">{t.loadFailed}</Notice>
        </PanelBody>
        <Footer>
          <SecondaryButton onClick={onClose}>{t.close}</SecondaryButton>
          <PrimaryButton onClick={() => configQuery.refetch()}>{t.retry}</PrimaryButton>
        </Footer>
      </>
    );
  }

  if (step === 'done' && created) {
    return <DoneView t={t} request={created} onClose={onClose} onCancelled={onBalanceChanged} />;
  }
  if (step === 'confirm' && draft) {
    return (
      <ConfirmView
        t={t}
        draft={draft}
        onBack={() => setStep('form')}
        onQuoteChanged={(quote) => {
          setDraft({ ...draft, quote });
          setFormMessage(t.quoteChanged);
          setStep('form');
        }}
        onCreated={(request) => {
          setCreated(request);
          setStep('done');
          onBalanceChanged();
        }}
      />
    );
  }
  return (
    <RequestForm
      t={t}
      config={configQuery.data}
      balance={balance}
      initial={draft}
      message={formMessage}
      onClose={onClose}
      onGoToKyc={onGoToKyc}
      onBalanceChanged={onBalanceChanged}
      onNext={(next) => {
        setDraft(next);
        setFormMessage(null);
        setStep('confirm');
      }}
    />
  );
}

// ── 처리 대기 중인 신청 (취소 가능) ─────────────────────────

function OpenRequests({
  t,
  requests,
  onCancelled,
}: {
  t: KrwWithdrawTranslations;
  requests: KrwWithdrawRequest[];
  onCancelled: () => void;
}) {
  if (requests.length === 0) return null;
  return (
    <div className="mb-4 rounded-xl border border-[#FFB800]/30 bg-[#FFB800]/5 p-3">
      <p className="mb-2 flex items-center gap-2 text-sm font-semibold text-[#FFD466]">
        <Clock size={14} />
        {fill(t.openTitle, { count: requests.length })}
      </p>
      <div className="divide-y divide-[#2a2a3a]">
        {requests.map((request) => (
          <OpenRequestRow key={request.request_id} t={t} request={request} onCancelled={onCancelled} />
        ))}
      </div>
    </div>
  );
}

function OpenRequestRow({
  t,
  request,
  onCancelled,
}: {
  t: KrwWithdrawTranslations;
  request: KrwWithdrawRequest;
  onCancelled: () => void;
}) {
  const { locale } = useLocale();
  const cancel = useCancel(t, request.request_id, onCancelled);
  return (
    <div className="flex items-center justify-between gap-3 py-2 text-xs">
      <div className="min-w-0">
        <p className="font-medium text-white">
          {fill(t.openRow, { usdt: usdt(request.usdt), krw: won(request.payout_krw) })}
        </p>
        <p className="truncate text-gray-400">
          {new Date(request.created_at).toLocaleString(locale === 'ko' ? 'ko-KR' : 'en-US', {
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
          })}
          {' · '}
          {request.bank_name} {maskAccount(request.account_number)}
        </p>
        {cancel.error && <p className="text-red-400">{cancel.error}</p>}
      </div>
      <button
        type="button"
        onClick={cancel.click}
        disabled={cancel.pending}
        className={`flex-shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors disabled:opacity-60 ${
          cancel.confirming ? 'bg-red-500/20 text-red-300' : 'bg-[#1a1a24] text-gray-300 hover:text-white'
        }`}
      >
        {cancel.confirming ? t.cancelConfirm : t.cancelRequest}
      </button>
    </div>
  );
}

function useCancel(t: KrwWithdrawTranslations, requestId: number, onCancelled: () => void) {
  const queryClient = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState('');
  const mutation = useMutation({
    mutationFn: () => cancelKrwWithdraw(requestId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: walletsQueryKeys.all });
      queryClient.invalidateQueries({ queryKey: krwWithdrawConfigKey });
      onCancelled();
    },
    onError: (e) => {
      setConfirming(false);
      setError(apiError(e, t));
      queryClient.invalidateQueries({ queryKey: krwWithdrawConfigKey });
    },
  });
  return {
    confirming,
    error,
    pending: mutation.isPending,
    done: mutation.isSuccess,
    click: () => (confirming ? mutation.mutate() : setConfirming(true)),
  };
}

// ── 1단계: 금액·받는 계좌 ─────────────────────────────────

function RequestForm({
  t,
  config,
  balance,
  initial,
  message,
  onClose,
  onGoToKyc,
  onBalanceChanged,
  onNext,
}: {
  t: KrwWithdrawTranslations;
  config: KrwWithdrawConfig;
  balance: number;
  initial: Draft | null;
  message: string | null;
  onClose: () => void;
  onGoToKyc: () => void;
  onBalanceChanged: () => void;
  onNext: (draft: Draft) => void;
}) {
  const saved = config.saved_account;
  const [amount, setAmount] = useState(initial?.amount ?? '');
  const [bank, setBank] = useState(initial?.account.bank_name ?? saved?.bank_name ?? '');
  const [accountNumber, setAccountNumber] = useState(initial?.account.account_number ?? saved?.account_number ?? '');
  const [holder, setHolder] = useState(initial?.account.account_holder ?? saved?.account_holder ?? '');
  const [touched, setTouched] = useState({ amount: false, bank: false, number: false, holder: false });
  const [changedQuote, setChangedQuote] = useState<KrwWithdrawQuote | null>(message ? (initial?.quote ?? null) : null);

  // 저장된 계좌가 목록에 없는 은행이면 그 이름도 선택지에 넣는다
  const bankOptions = useMemo(
    () => (bank && !t.banks.includes(bank) ? [bank, ...t.banks] : t.banks),
    [bank, t.banks],
  );

  const amountError = useMemo(() => {
    if (!amount) return t.errAmountRequired;
    if (!AMOUNT_PATTERN.test(amount)) return t.errAmountInvalid;
    const value = Number(amount);
    if (value < config.min_usdt) return fill(t.errAmountMin, { min: config.min_usdt });
    if (config.max_usdt != null && value > config.max_usdt) return fill(t.errAmountMax, { max: config.max_usdt });
    if (value > balance) return t.errInsufficient;
    if (config.daily_remaining_usdt != null && value > config.daily_remaining_usdt) {
      return fill(t.errAmountDaily, { amount: usdt(config.daily_remaining_usdt) });
    }
    return '';
  }, [amount, balance, config, t]);

  const debouncedAmount = useDebounced(amountError ? '' : amount, 350);
  const quoteQuery = useQuery({
    queryKey: ['krwWithdraw', 'quote', debouncedAmount],
    queryFn: () => getKrwWithdrawQuote(Number(debouncedAmount)),
    enabled: config.available && Boolean(debouncedAmount),
    staleTime: 20_000,
    refetchInterval: 60_000, // 견적(남은 시간·환율)을 1분마다 새로 받는다
    retry: false,
  });
  const quote = changedQuote ?? (debouncedAmount && !amountError ? quoteQuery.data : undefined);
  const quoteError = !changedQuote && debouncedAmount && quoteQuery.isError ? apiError(quoteQuery.error, t) : '';

  useEffect(() => {
    if (!message) setChangedQuote(null);
  }, [message]);

  if (!config.available) {
    const reason = config.unavailable_reason;
    return (
      <>
        <PanelBody>
          <OpenRequests t={t} requests={config.open_requests} onCancelled={onBalanceChanged} />
          <Notice tone="warning">
            {reason === 'kyc_required'
              ? t.unavailableKyc
              : reason === 'rate_unavailable'
                ? t.unavailableRate
                : t.unavailableDisabled}
          </Notice>
        </PanelBody>
        <Footer>
          <SecondaryButton onClick={onClose}>{t.close}</SecondaryButton>
          {reason === 'kyc_required' && <PrimaryButton onClick={onGoToKyc}>{t.goToKyc}</PrimaryButton>}
        </Footer>
      </>
    );
  }

  const cleanNumber = accountNumber.replace(/[\s-]/g, '');
  const bankError = bank ? '' : t.errBankRequired;
  const numberError = ACCOUNT_PATTERN.test(cleanNumber) ? '' : t.errAccountNumber;
  const holderError = holder.trim() ? '' : t.errHolderRequired;
  const canNext = !amountError && !bankError && !numberError && !holderError && Boolean(quote);

  const maxAmount = () => {
    const limits = [balance, config.max_usdt, config.daily_remaining_usdt].filter(
      (v): v is number => v != null,
    );
    const value = Math.floor(Math.max(0, Math.min(...limits)) * 100) / 100;
    setAmount(value > 0 ? value.toFixed(2) : '');
    setChangedQuote(null);
    setTouched((s) => ({ ...s, amount: true }));
  };

  const next = () => {
    setTouched({ amount: true, bank: true, number: true, holder: true });
    if (!canNext || !quote) return;
    onNext({
      amount,
      quote,
      account: { bank_name: bank, account_number: cleanNumber, account_holder: holder.trim() },
    });
  };

  const amountHint = [
    config.max_usdt != null
      ? fill(t.amountRange, {
          min: config.min_usdt.toLocaleString('en-US'),
          max: config.max_usdt.toLocaleString('en-US'),
        })
      : fill(t.amountMin, { min: config.min_usdt.toLocaleString('en-US') }),
    config.daily_remaining_usdt != null ? fill(t.dailyRemaining, { amount: usdt(config.daily_remaining_usdt) }) : null,
  ]
    .filter(Boolean)
    .join(' · ');
  const showAmountError = touched.amount && amount ? amountError : '';
  const usingSaved =
    Boolean(saved) &&
    saved?.bank_name === bank &&
    saved?.account_number === cleanNumber &&
    saved?.account_holder === holder.trim();

  return (
    <>
      <PanelBody>
        <OpenRequests t={t} requests={config.open_requests} onCancelled={onBalanceChanged} />

        {/* 금액 */}
        <div className="mb-4">
          <div className="mb-2 flex items-center justify-between">
            <label className="text-sm font-semibold text-white">
              {t.amountLabel} <span className="text-red-500">*</span>
            </label>
            <span className="flex items-center gap-1 text-xs text-gray-400">
              <Wallet size={12} />
              {t.availableBalance} <span className="font-semibold text-white">{usdt(balance)} USDT</span>
            </span>
          </div>
          <div className="relative">
            <input
              type="text"
              inputMode="decimal"
              value={amount}
              onChange={(e) => {
                const value = e.target.value;
                if (value === '' || /^\d*\.?\d{0,2}$/.test(value)) {
                  setAmount(value);
                  setChangedQuote(null);
                }
              }}
              onBlur={() => setTouched((s) => ({ ...s, amount: true }))}
              placeholder={t.amountPlaceholder}
              className={`${inputClass(Boolean(showAmountError))} pr-28`}
            />
            <div className="absolute right-3 top-1/2 flex -translate-y-1/2 items-center gap-2">
              <button
                type="button"
                onClick={maxAmount}
                className="text-xs font-medium text-[#0052FF] hover:text-[#0052FF]/80"
              >
                {t.useMax}
              </button>
              <span className="rounded-md border border-[#0052FF]/30 bg-[#0052FF]/10 px-2 py-0.5 text-xs font-semibold text-[#0052FF]">
                USDT
              </span>
            </div>
          </div>
          {showAmountError ? (
            <FieldError>{showAmountError}</FieldError>
          ) : (
            <p className="mt-1.5 text-xs text-gray-500">{amountHint}</p>
          )}
        </div>

        {/* 계산 결과 */}
        <div className="mb-4 rounded-xl border border-[#2a2a3a] bg-[#14141d] p-4">
          <Row label={t.rateLabel}>
            {fill(t.rateValue, { rate: rateText(quote?.applied_rate ?? config.applied_rate ?? 0) })}
          </Row>
          <Row label={t.convertedLabel}>{quote ? `${won(quote.converted_krw)}원` : '-'}</Row>
          <Row label={fill(t.feeLabel, { pct: config.fee_pct })}>{quote ? `-${won(quote.fee_krw)}원` : '-'}</Row>
          {quote && quote.rounding_krw > 0 && (
            <Row label={t.roundingLabel}>{`-${won(quote.rounding_krw)}원`}</Row>
          )}
          <div className="mt-3 flex items-end justify-between border-t border-[#2a2a3a] pt-3">
            <span className="text-sm font-semibold text-white">{t.payoutLabel}</span>
            <span className="text-2xl font-bold text-[#00FF94]" data-testid="krw-payout">
              {quote ? `${won(quote.payout_krw)}원` : quoteQuery.isFetching ? t.calculating : '-'}
            </span>
          </div>
          {quoteError ? <FieldError>{quoteError}</FieldError> : <p className="mt-2 text-xs text-gray-500">{t.quoteHint}</p>}
        </div>

        {/* 받는 계좌 */}
        <p className="mb-2 flex items-center gap-2 text-sm font-semibold text-white">
          <Landmark size={16} className="text-[#0052FF]" />
          {t.accountTitle}
        </p>
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-2 block text-xs font-medium text-gray-300">
              {t.bankLabel} <span className="text-red-500">*</span>
            </label>
            <select
              value={bank}
              onChange={(e) => setBank(e.target.value)}
              onBlur={() => setTouched((s) => ({ ...s, bank: true }))}
              className={`${inputClass(touched.bank && Boolean(bankError))} cursor-pointer appearance-none`}
              style={{
                backgroundImage: `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath fill='%23888' d='M6 9L1 4h10z'/%3E%3C/svg%3E")`,
                backgroundRepeat: 'no-repeat',
                backgroundPosition: 'right 0.75rem center',
                backgroundSize: '12px',
              }}
            >
              <option value="">{t.bankPlaceholder}</option>
              {bankOptions.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
            {touched.bank && bankError && <FieldError>{bankError}</FieldError>}
          </div>
          <div>
            <label className="mb-2 block text-xs font-medium text-gray-300">
              {t.accountNumberLabel} <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              inputMode="numeric"
              value={accountNumber}
              maxLength={30}
              onChange={(e) => setAccountNumber(e.target.value.replace(/[^\d\s-]/g, ''))}
              onBlur={() => setTouched((s) => ({ ...s, number: true }))}
              placeholder={t.accountNumberPlaceholder}
              className={`${inputClass(touched.number && Boolean(numberError))} font-mono`}
            />
            {touched.number && numberError ? (
              <FieldError>{numberError}</FieldError>
            ) : (
              <p className="mt-1.5 text-xs text-gray-500">{t.accountNumberHint}</p>
            )}
          </div>
          <div className="sm:col-span-2">
            <label className="mb-2 block text-xs font-medium text-gray-300">
              {t.holderLabel} <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              value={holder}
              maxLength={30}
              onChange={(e) => setHolder(e.target.value)}
              onBlur={() => setTouched((s) => ({ ...s, holder: true }))}
              placeholder={t.holderPlaceholder}
              className={inputClass(touched.holder && Boolean(holderError))}
            />
            {touched.holder && holderError ? (
              <FieldError>{holderError}</FieldError>
            ) : (
              <p className="mt-1.5 text-xs text-[#FFD466]">{t.holderHint}</p>
            )}
            {usingSaved && <p className="mt-1 text-xs text-gray-500">{t.savedAccountHint}</p>}
          </div>
        </div>

        <InfoBox title={t.noticeTitle} lines={[...t.noticeDefault, ...config.notice]} />

        {message && (
          <div className="mt-4">
            <Notice tone="warning">{message}</Notice>
          </div>
        )}
      </PanelBody>
      <Footer>
        <SecondaryButton onClick={onClose}>{t.cancel}</SecondaryButton>
        <PrimaryButton onClick={next} disabled={!canNext}>
          {t.next}
        </PrimaryButton>
      </Footer>
    </>
  );
}

// ── 2단계: 확인·보안 인증 ─────────────────────────────────

function ConfirmView({
  t,
  draft,
  onBack,
  onQuoteChanged,
  onCreated,
}: {
  t: KrwWithdrawTranslations;
  draft: Draft;
  onBack: () => void;
  onQuoteChanged: (quote: KrwWithdrawQuote) => void;
  onCreated: (request: KrwWithdrawRequest) => void;
}) {
  const queryClient = useQueryClient();
  const { data: me } = useMeQuery();
  const needEmail = Boolean(me?.is_email_enabled);
  const needOtp = Boolean(me?.is_2fa_enabled);
  const [emailCode, setEmailCode] = useState('');
  const [otp, setOtp] = useState('');
  const [timer, setTimer] = useState(0);
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState('');
  const { quote, account } = draft;

  useEffect(() => {
    if (timer <= 0) return undefined;
    const id = setTimeout(() => setTimer((s) => s - 1), 1000);
    return () => clearTimeout(id);
  }, [timer]);

  const sendCode = useMutation({
    mutationFn: sendVerificationEmail,
    onSuccess: () => setTimer(60),
    onError: (e) => setError(apiError(e, t)),
  });

  const submit = useMutation({
    mutationFn: createKrwWithdraw,
    onSuccess: (request) => {
      queryClient.invalidateQueries({ queryKey: walletsQueryKeys.all });
      queryClient.invalidateQueries({ queryKey: krwWithdrawConfigKey });
      onCreated(request);
    },
    onError: (e) => {
      if (errorCode(e) === 'quote_changed' && axios.isAxiosError(e)) {
        const next = (e.response?.data as { data?: { quote?: KrwWithdrawQuote } })?.data?.quote;
        if (next) {
          onQuoteChanged(next);
          return;
        }
      }
      setError(apiError(e, t));
    },
  });

  const emailError = needEmail && !CODE_PATTERN.test(emailCode) ? t.errEmailCode : '';
  const otpError = needOtp && !CODE_PATTERN.test(otp) ? t.errAuthCode : '';

  const confirm = () => {
    setTouched(true);
    setError('');
    if (emailError || otpError || submit.isPending) return;
    submit.mutate({
      amount: Number(draft.amount),
      ...account,
      verification_code: needEmail ? emailCode : undefined,
      totp_code: needOtp ? otp : undefined,
      expected_payout_krw: quote.payout_krw,
    });
  };

  const requestCode = () => {
    if (!me?.email) {
      setError(t.emailMissing);
      return;
    }
    setError('');
    sendCode.mutate({ email: me.email, purpose: 'WITHDRAW_REQUEST' });
  };

  return (
    <>
      <PanelBody>
        <div className="mb-4">
          <p className="text-sm font-semibold text-white">{t.confirmTitle}</p>
          <p className="text-xs text-gray-400">{t.confirmSubtitle}</p>
        </div>

        <div className="mb-4 rounded-xl border border-[#00FF94]/30 bg-[#00FF94]/5 p-4">
          <p className="mb-1 text-xs text-gray-400">{t.payoutLabel}</p>
          <span className="text-2xl font-bold text-[#00FF94]" data-testid="krw-confirm-payout">
            {won(quote.payout_krw)}원
          </span>
        </div>

        <div className="mb-4 divide-y divide-[#2a2a3a] rounded-xl border border-[#2a2a3a] bg-[#14141d] px-4">
          <GuideRow label={t.withdrawUsdt}>{usdt(quote.usdt)} USDT</GuideRow>
          <GuideRow label={t.rateLabel}>{fill(t.rateValue, { rate: rateText(quote.applied_rate) })}</GuideRow>
          <GuideRow label={t.convertedLabel}>{won(quote.converted_krw)}원</GuideRow>
          <GuideRow label={fill(t.feeLabel, { pct: quote.fee_pct })}>-{won(quote.fee_krw)}원</GuideRow>
          {quote.rounding_krw > 0 && <GuideRow label={t.roundingLabel}>-{won(quote.rounding_krw)}원</GuideRow>}
          <GuideRow label={t.bankName}>{account.bank_name}</GuideRow>
          <GuideRow label={t.accountNumber}>
            <span className="font-mono">{account.account_number}</span>
          </GuideRow>
          <GuideRow label={t.accountHolder}>{account.account_holder}</GuideRow>
        </div>

        {(needEmail || needOtp) && (
          <div className="mb-4 rounded-xl border border-[#2a2a3a] p-4">
            <p className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
              <Shield size={16} className="text-[#0052FF]" />
              {t.securityTitle}
            </p>
            {needEmail && (
              <div className="mb-3">
                <label className="mb-2 block text-xs font-medium text-gray-300">{t.emailCodeLabel}</label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    inputMode="numeric"
                    value={emailCode}
                    maxLength={6}
                    onChange={(e) => setEmailCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    placeholder={t.emailCodePlaceholder}
                    className={inputClass(touched && Boolean(emailError))}
                  />
                  <button
                    type="button"
                    onClick={requestCode}
                    disabled={timer > 0 || sendCode.isPending}
                    className="whitespace-nowrap rounded-lg bg-[#0052FF] px-4 text-sm font-medium text-white transition-all hover:bg-[#0052FF]/90 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {sendCode.isPending ? t.sending : timer > 0 ? `${timer}s` : t.sendCode}
                  </button>
                </div>
                {touched && emailError && <FieldError>{emailError}</FieldError>}
              </div>
            )}
            {needOtp && (
              <div>
                <label className="mb-2 block text-xs font-medium text-gray-300">{t.authCodeLabel}</label>
                <input
                  type="text"
                  inputMode="numeric"
                  value={otp}
                  maxLength={6}
                  onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                  placeholder={t.authCodePlaceholder}
                  className={inputClass(touched && Boolean(otpError))}
                />
                {touched && otpError ? (
                  <FieldError>{otpError}</FieldError>
                ) : (
                  <p className="mt-1.5 text-xs text-gray-500">{t.authCodeHint}</p>
                )}
              </div>
            )}
          </div>
        )}

        {error && <Notice tone="error">{error}</Notice>}
      </PanelBody>
      <Footer>
        <SecondaryButton onClick={onBack} disabled={submit.isPending}>
          {t.back}
        </SecondaryButton>
        <PrimaryButton onClick={confirm} disabled={submit.isPending}>
          <ArrowUpRight size={20} />
          {submit.isPending ? t.submitting : t.submit}
        </PrimaryButton>
      </Footer>
    </>
  );
}

// ── 3단계: 접수 완료 ───────────────────────────────────────

function DoneView({
  t,
  request,
  onClose,
  onCancelled,
}: {
  t: KrwWithdrawTranslations;
  request: KrwWithdrawRequest;
  onClose: () => void;
  onCancelled: () => void;
}) {
  const { locale } = useLocale();
  const cancel = useCancel(t, request.request_id, onCancelled);

  if (cancel.done) {
    return (
      <>
        <PanelBody>
          <Notice tone="warning">{t.cancelledToast}</Notice>
        </PanelBody>
        <Footer>
          <PrimaryButton onClick={onClose}>{t.done}</PrimaryButton>
        </Footer>
      </>
    );
  }

  return (
    <>
      <PanelBody>
        <div className="mb-4 flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#00FF94]/10">
            <CheckCircle2 size={18} className="text-[#00FF94]" />
          </div>
          <div>
            <p className="text-sm font-semibold text-white">{t.doneTitle}</p>
            <p className="text-xs text-gray-400">{t.doneSubtitle}</p>
          </div>
        </div>

        <div className="mb-4 rounded-xl border border-[#00FF94]/30 bg-[#00FF94]/5 p-4">
          <p className="mb-1 text-xs text-gray-400">{t.payoutLabel}</p>
          <span className="text-2xl font-bold text-[#00FF94]">{won(request.payout_krw)}원</span>
        </div>

        <div className="mb-4 divide-y divide-[#2a2a3a] rounded-xl border border-[#2a2a3a] bg-[#14141d] px-4">
          <GuideRow label={t.withdrawUsdt}>{usdt(request.usdt)} USDT</GuideRow>
          <GuideRow label={t.bankName}>{request.bank_name}</GuideRow>
          <GuideRow label={t.accountNumber}>
            <span className="font-mono">{request.account_number}</span>
          </GuideRow>
          <GuideRow label={t.accountHolder}>{request.account_holder}</GuideRow>
          <GuideRow label={t.requestedAt}>
            {new Date(request.created_at).toLocaleString(locale === 'ko' ? 'ko-KR' : 'en-US', {
              month: 'short',
              day: 'numeric',
              hour: '2-digit',
              minute: '2-digit',
            })}
          </GuideRow>
        </div>

        {cancel.error && <Notice tone="error">{cancel.error}</Notice>}
      </PanelBody>
      <Footer>
        {request.status === 'REQUESTED' && (
          <SecondaryButton onClick={cancel.click} disabled={cancel.pending} danger={cancel.confirming}>
            {cancel.confirming ? t.cancelConfirm : t.cancelRequest}
          </SecondaryButton>
        )}
        <PrimaryButton onClick={onClose}>{t.done}</PrimaryButton>
      </Footer>
    </>
  );
}
