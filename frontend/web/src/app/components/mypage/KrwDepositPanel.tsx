// 입금 팝업의 '원화(KRW) 입금' 탭.
// 1) 충전할 USDT 금액·송금인 명 입력 → 입금할 원화 계산(수수료 포함)
// 2) 신청하면 환율이 고정되고 입금 계좌·송금 기한을 보여 준다 (진행 중 신청이 있으면 바로 이 화면)
import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import axios from 'axios';
import { AlertCircle, ArrowDownLeft, Check, Clock, Copy, Landmark } from 'lucide-react';
import {
  cancelKrwDeposit,
  createKrwDeposit,
  getKrwDepositConfig,
  getKrwQuote,
  type KrwDepositConfig,
  type KrwDepositRequest,
  type KrwQuote,
} from '@/api/krwDeposit';
import { useLocale } from '@/app/i18n/LocaleContext';
import {
  krwDepositTranslations,
  type KrwDepositTranslations,
} from '@/app/i18n/locales/mypage/krwDeposit';
import { walletsQueryKeys } from '@/app/queries/wallets';

export const krwDepositConfigKey = ['krwDeposit', 'config'] as const;

export const useKrwDepositConfig = (enabled: boolean) =>
  useQuery({
    queryKey: krwDepositConfigKey,
    queryFn: getKrwDepositConfig,
    enabled,
    staleTime: 15_000,
  });

const fill = (template: string, values: Record<string, string | number>) =>
  Object.entries(values).reduce((s, [k, v]) => s.replaceAll(`{${k}}`, String(v)), template);

const won = (value: number) => value.toLocaleString('ko-KR');
const usdt = (value: number) =>
  value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const apiError = (error: unknown, t: KrwDepositTranslations) => {
  if (!axios.isAxiosError<{ error_code?: string }>(error)) return t.requestFailed;
  const code = error.response?.data?.error_code;
  return (code && t.apiErrorMessages[code]) || t.requestFailed;
};

const errorCode = (error: unknown) =>
  axios.isAxiosError<{ error_code?: string }>(error) ? error.response?.data?.error_code : undefined;

const AMOUNT_PATTERN = /^\d+(\.\d{1,2})?$/;

export function useDebounced<T>(value: T, ms: number) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return debounced;
}

function useNow(active: boolean) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return undefined;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [active]);
  return now;
}

const formatRemaining = (ms: number) => {
  const total = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
};

type Props = {
  onClose: () => void;
  onGoToKyc: () => void;
};

export function KrwDepositPanel({ onClose, onGoToKyc }: Props) {
  const { locale } = useLocale();
  const t = krwDepositTranslations[locale] ?? krwDepositTranslations.en;
  const configQuery = useKrwDepositConfig(true);
  const [request, setRequest] = useState<KrwDepositRequest | null>(null);

  // 진행 중 신청이 있으면 바로 송금 안내
  useEffect(() => {
    if (configQuery.data?.open_request) setRequest(configQuery.data.open_request);
  }, [configQuery.data?.open_request]);

  if (configQuery.isLoading) {
    return <PanelBody><p className="py-10 text-center text-sm text-gray-400">{t.loading}</p></PanelBody>;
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
  if (request) {
    return <TransferGuide t={t} request={request} onClose={onClose} onCancelled={() => setRequest(null)} />;
  }
  return (
    <RequestForm
      t={t}
      config={configQuery.data}
      onClose={onClose}
      onGoToKyc={onGoToKyc}
      onCreated={setRequest}
    />
  );
}

// ── 1단계: 금액·송금인 명 ─────────────────────────────────

function RequestForm({
  t,
  config,
  onClose,
  onGoToKyc,
  onCreated,
}: {
  t: KrwDepositTranslations;
  config: KrwDepositConfig;
  onClose: () => void;
  onGoToKyc: () => void;
  onCreated: (request: KrwDepositRequest) => void;
}) {
  const queryClient = useQueryClient();
  const [amount, setAmount] = useState('');
  const [sender, setSender] = useState('');
  const [touched, setTouched] = useState({ amount: false, sender: false });
  const [message, setMessage] = useState<{ tone: 'error' | 'warning'; text: string } | null>(null);
  const [changedQuote, setChangedQuote] = useState<KrwQuote | null>(null);

  const amountError = useMemo(() => {
    if (!amount) return t.errAmountRequired;
    if (!AMOUNT_PATTERN.test(amount)) return t.errAmountInvalid;
    const value = Number(amount);
    if (value < config.min_usdt) return fill(t.errAmountMin, { min: config.min_usdt });
    if (config.max_usdt != null && value > config.max_usdt) return fill(t.errAmountMax, { max: config.max_usdt });
    if (config.daily_remaining_usdt != null && value > config.daily_remaining_usdt) {
      return fill(t.errAmountDaily, { amount: usdt(config.daily_remaining_usdt) });
    }
    return '';
  }, [amount, config, t]);

  const debouncedAmount = useDebounced(amountError ? '' : amount, 350);
  const quoteQuery = useQuery({
    queryKey: ['krwDeposit', 'quote', debouncedAmount],
    queryFn: () => getKrwQuote(Number(debouncedAmount)),
    enabled: config.available && Boolean(debouncedAmount),
    staleTime: 20_000,
    refetchInterval: 60_000, // 견적(남은 시간·환율)을 1분마다 새로 받는다
  });
  const quote = changedQuote ?? (debouncedAmount && !amountError ? quoteQuery.data : undefined);

  const mutation = useMutation({
    mutationFn: createKrwDeposit,
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: walletsQueryKeys.all });
      queryClient.invalidateQueries({ queryKey: krwDepositConfigKey });
      onCreated(created);
    },
    onError: (error) => {
      const code = errorCode(error);
      if (code === 'quote_changed' && axios.isAxiosError(error)) {
        const next = (error.response?.data as { data?: { quote?: KrwQuote } })?.data?.quote;
        if (next) setChangedQuote(next);
        setMessage({ tone: 'warning', text: t.quoteChanged });
        return;
      }
      if (code === 'krw_deposit_in_progress') {
        queryClient.invalidateQueries({ queryKey: krwDepositConfigKey });
      }
      setMessage({ tone: 'error', text: apiError(error, t) });
    },
  });

  if (!config.available) {
    const reason = config.unavailable_reason;
    return (
      <>
        <PanelBody>
          <Notice tone="warning">
            {reason === 'kyc_required' ? t.unavailableKyc : reason === 'rate_unavailable' ? t.unavailableRate : t.unavailableDisabled}
          </Notice>
        </PanelBody>
        <Footer>
          <SecondaryButton onClick={onClose}>{t.close}</SecondaryButton>
          {reason === 'kyc_required' && <PrimaryButton onClick={onGoToKyc}>{t.goToKyc}</PrimaryButton>}
        </Footer>
      </>
    );
  }

  const senderError = sender.trim() ? '' : t.errSenderRequired;
  const canSubmit = !amountError && !senderError && Boolean(quote) && !mutation.isPending;
  const amountHint = [
    config.max_usdt != null
      ? fill(t.amountRange, { min: config.min_usdt.toLocaleString('en-US'), max: config.max_usdt.toLocaleString('en-US') })
      : fill(t.amountMin, { min: config.min_usdt.toLocaleString('en-US') }),
    config.daily_remaining_usdt != null ? fill(t.dailyRemaining, { amount: usdt(config.daily_remaining_usdt) }) : null,
  ]
    .filter(Boolean)
    .join(' · ');

  const submit = () => {
    setTouched({ amount: true, sender: true });
    if (!canSubmit || !quote) return;
    setMessage(null);
    mutation.mutate({ amount: Number(amount), sender_name: sender.trim(), expected_total_krw: quote.total_krw });
  };

  const showAmountError = touched.amount ? amountError : '';
  const notices = [...t.noticeDefault.map((line) => fill(line, { minutes: config.quote_minutes })), ...config.notice];

  return (
    <>
      <PanelBody>
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-2 block text-sm font-semibold text-white">
              {t.amountLabel} <span className="text-red-500">*</span>
            </label>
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
                    setMessage(null);
                  }
                }}
                onBlur={() => setTouched((s) => ({ ...s, amount: true }))}
                placeholder={t.amountPlaceholder}
                className={`w-full rounded-lg border bg-[#1a1a24] px-4 py-2.5 pr-16 text-sm text-white placeholder:text-gray-500 transition-colors focus:border-[#0052FF] focus:outline-none ${
                  showAmountError ? 'border-red-500' : 'border-[#2a2a3a]'
                }`}
              />
              <div className="absolute right-3 top-1/2 -translate-y-1/2 rounded-md border border-[#0052FF]/30 bg-[#0052FF]/10 px-2 py-0.5">
                <span className="text-xs font-semibold text-[#0052FF]">USDT</span>
              </div>
            </div>
            {showAmountError ? (
              <FieldError>{showAmountError}</FieldError>
            ) : (
              <p className="mt-1.5 text-xs text-gray-500">{amountHint}</p>
            )}
          </div>

          <div>
            <label className="mb-2 block text-sm font-semibold text-white">
              {t.senderLabel} <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              value={sender}
              maxLength={20}
              onChange={(e) => {
                setSender(e.target.value);
                setMessage(null);
              }}
              onBlur={() => setTouched((s) => ({ ...s, sender: true }))}
              placeholder={t.senderPlaceholder}
              className={`w-full rounded-lg border bg-[#1a1a24] px-4 py-2.5 text-sm text-white placeholder:text-gray-500 transition-colors focus:border-[#0052FF] focus:outline-none ${
                touched.sender && senderError ? 'border-red-500' : 'border-[#2a2a3a]'
              }`}
            />
            {touched.sender && senderError ? (
              <FieldError>{senderError}</FieldError>
            ) : (
              <p className="mt-1.5 text-xs text-gray-500">{t.senderHint}</p>
            )}
          </div>
        </div>

        {/* 계산 결과 */}
        <div className="mb-4 rounded-xl border border-[#2a2a3a] bg-[#14141d] p-4">
          <Row label={t.rateLabel}>
            {fill(t.rateValue, { rate: (quote?.applied_rate ?? config.applied_rate ?? 0).toLocaleString('ko-KR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) })}
          </Row>
          <Row label={t.convertedLabel}>{quote ? `${won(quote.converted_krw)}원` : '-'}</Row>
          <Row label={fill(t.feeLabel, { pct: config.fee_pct })}>{quote ? `${won(quote.fee_krw)}원` : '-'}</Row>
          <div className="mt-3 flex items-end justify-between border-t border-[#2a2a3a] pt-3">
            <span className="text-sm font-semibold text-white">{t.totalLabel}</span>
            <span className="text-2xl font-bold text-[#00FF94]" data-testid="krw-total">
              {quote ? `${won(quote.total_krw)}원` : quoteQuery.isFetching ? t.calculating : '-'}
            </span>
          </div>
          <p className="mt-2 text-xs text-gray-500">{fill(t.quoteHint, { minutes: config.quote_minutes })}</p>
        </div>

        <InfoBox title={t.noticeTitle} lines={notices} />

        {message && (
          <div className="mt-4">
            <Notice tone={message.tone}>{message.text}</Notice>
          </div>
        )}
      </PanelBody>
      <Footer>
        <SecondaryButton onClick={onClose}>{t.cancel}</SecondaryButton>
        <PrimaryButton onClick={submit} disabled={!canSubmit}>
          <ArrowDownLeft size={20} />
          {mutation.isPending ? '...' : t.submit}
        </PrimaryButton>
      </Footer>
    </>
  );
}

// ── 2단계: 송금 안내 ───────────────────────────────────────

function TransferGuide({
  t,
  request,
  onClose,
  onCancelled,
}: {
  t: KrwDepositTranslations;
  request: KrwDepositRequest;
  onClose: () => void;
  onCancelled: () => void;
}) {
  const { locale } = useLocale();
  const queryClient = useQueryClient();
  const [copied, setCopied] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [error, setError] = useState('');
  const expiresAt = new Date(request.expires_at).getTime();
  const now = useNow(request.status === 'PENDING');
  const expired = request.status === 'EXPIRED' || (request.status === 'PENDING' && now >= expiresAt);

  const cancel = useMutation({
    mutationFn: () => cancelKrwDeposit(request.request_id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: walletsQueryKeys.all });
      queryClient.invalidateQueries({ queryKey: krwDepositConfigKey });
      onCancelled();
    },
    onError: (e) => setError(apiError(e, t)),
  });

  const copy = async (value: string, key: string) => {
    try {
      await navigator.clipboard.writeText(value);
    } catch {
      const area = document.createElement('textarea');
      area.value = value;
      document.body.appendChild(area);
      area.select();
      document.execCommand('copy');
      document.body.removeChild(area);
    }
    setCopied(key);
    setTimeout(() => setCopied(null), 1500);
  };

  const deadlineText = new Date(request.expires_at).toLocaleString(locale === 'ko' ? 'ko-KR' : 'en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });

  return (
    <>
      <PanelBody>
        <div className="mb-4 flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#00FF94]/10">
            <Landmark size={18} className="text-[#00FF94]" />
          </div>
          <div>
            <p className="text-sm font-semibold text-white">{t.guideTitle}</p>
            <p className="text-xs text-gray-400">{t.guideSubtitle}</p>
          </div>
        </div>

        <div className="mb-4 rounded-xl border border-[#00FF94]/30 bg-[#00FF94]/5 p-4">
          <p className="mb-1 text-xs text-gray-400">{t.payAmount}</p>
          <div className="flex items-center justify-between gap-3">
            <span className="text-2xl font-bold text-[#00FF94]" data-testid="krw-pay-amount">
              {won(request.total_krw)}원
            </span>
            <CopyButton active={copied === 'amount'} label={t.copied} onClick={() => copy(String(request.total_krw), 'amount')} />
          </div>
        </div>

        <div className="mb-4 divide-y divide-[#2a2a3a] rounded-xl border border-[#2a2a3a] bg-[#14141d] px-4">
          <GuideRow label={t.bankName}>{request.bank.bank_name}</GuideRow>
          <GuideRow label={t.accountNumber}>
            <span className="flex items-center gap-2">
              <span className="font-mono">{request.bank.account_number}</span>
              <CopyButton
                active={copied === 'account'}
                label={t.copied}
                onClick={() => copy(request.bank.account_number.replace(/[^0-9]/g, ''), 'account')}
              />
            </span>
          </GuideRow>
          <GuideRow label={t.accountHolder}>{request.bank.account_holder}</GuideRow>
          <GuideRow label={t.senderName}>{request.sender_name}</GuideRow>
          <GuideRow label={t.requestedUsdt}>{usdt(request.usdt)} USDT</GuideRow>
          <GuideRow label={t.deadline}>
            <span className="flex flex-wrap items-center justify-end gap-x-2 gap-y-1">
              <span className="whitespace-nowrap">{deadlineText}</span>
              {!expired && (
                <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-md bg-[#FFB800]/10 px-2 py-0.5 text-xs font-semibold text-[#FFB800]">
                  <Clock size={12} />
                  {fill(t.remaining, { time: formatRemaining(expiresAt - now) })}
                </span>
              )}
            </span>
          </GuideRow>
        </div>

        {expired ? <Notice tone="warning">{t.expired}</Notice> : <InfoBox title={t.noticeTitle} lines={t.guideNotice} />}

        {error && (
          <div className="mt-4">
            <Notice tone="error">{error}</Notice>
          </div>
        )}
      </PanelBody>
      <Footer>
        {request.status === 'PENDING' && !expired && (
          <SecondaryButton
            onClick={() => (confirmCancel ? cancel.mutate() : setConfirmCancel(true))}
            disabled={cancel.isPending}
            danger={confirmCancel}
          >
            {confirmCancel ? t.cancelConfirm : t.cancelRequest}
          </SecondaryButton>
        )}
        <PrimaryButton onClick={onClose}>{t.done}</PrimaryButton>
      </Footer>
    </>
  );
}

// ── 작은 부품 ──────────────────────────────────────────────

export function PanelBody({ children }: { children: React.ReactNode }) {
  return <div className="px-6 py-4">{children}</div>;
}

export function Footer({ children }: { children: React.ReactNode }) {
  return (
    <div className="sticky bottom-0 flex items-center gap-3 border-t border-[#1a1a24] bg-[#0f0f17] px-6 py-4">
      {children}
    </div>
  );
}

export function PrimaryButton({
  children,
  onClick,
  disabled,
}: {
  children: React.ReactNode;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`flex flex-1 items-center justify-center gap-2 rounded-xl px-6 py-3 font-semibold transition-all ${
        disabled
          ? 'cursor-not-allowed bg-gray-600 text-gray-400'
          : 'bg-[#0052FF] text-white hover:bg-[#0052FF]/90 hover:shadow-lg hover:shadow-[#0052FF]/30'
      }`}
    >
      {children}
    </button>
  );
}

export function SecondaryButton({
  children,
  onClick,
  disabled,
  danger,
}: {
  children: React.ReactNode;
  onClick: () => void;
  disabled?: boolean;
  danger?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`flex-1 rounded-xl px-6 py-3 text-sm font-medium transition-colors disabled:opacity-60 ${
        danger ? 'bg-red-500/15 text-red-300 hover:bg-red-500/25' : 'bg-[#1a1a24] text-white hover:bg-[#2a2a3a]'
      }`}
    >
      {children}
    </button>
  );
}

export function FieldError({ children }: { children: React.ReactNode }) {
  return (
    <div className="mt-1.5 flex items-center gap-1 text-xs text-red-400">
      <AlertCircle size={12} />
      <span>{children}</span>
    </div>
  );
}

export function Notice({ tone, children }: { tone: 'error' | 'warning'; children: React.ReactNode }) {
  const style =
    tone === 'error'
      ? 'border-red-500/20 bg-red-500/10 text-red-300'
      : 'border-[#FFB800]/20 bg-[#FFB800]/5 text-[#FFD466]';
  return (
    <div className={`flex items-start gap-2 rounded-xl border px-4 py-3 text-sm ${style}`}>
      <AlertCircle size={16} className="mt-0.5 flex-shrink-0" />
      <span>{children}</span>
    </div>
  );
}

export function InfoBox({ title, lines }: { title: string; lines: string[] }) {
  return (
    <div className="rounded-xl border border-[#FFB800]/20 bg-[#FFB800]/5 p-3">
      <div className="flex gap-3">
        <AlertCircle size={20} className="mt-0.5 flex-shrink-0 text-[#FFB800]" />
        <div>
          <p className="mb-1 text-sm font-medium text-white">{title}</p>
          <ul className="space-y-1 text-xs text-gray-400">
            {lines.map((line) => (
              <li key={line}>• {line}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

export function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between py-1 text-sm">
      <span className="text-gray-400">{label}</span>
      <span className="text-white">{children}</span>
    </div>
  );
}

export function GuideRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 py-2.5 text-sm">
      <span className="flex-shrink-0 text-gray-400">{label}</span>
      <span className="min-w-0 text-right font-medium text-white">{children}</span>
    </div>
  );
}

export function CopyButton({ active, label, onClick }: { active: boolean; label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex flex-shrink-0 items-center gap-1 text-xs text-gray-400 transition-colors hover:text-[#0052FF]"
      aria-label="copy"
    >
      {active ? (
        <>
          <Check size={14} className="text-[#00FF94]" />
          <span className="text-[#00FF94]">{label}</span>
        </>
      ) : (
        <Copy size={14} />
      )}
    </button>
  );
}
