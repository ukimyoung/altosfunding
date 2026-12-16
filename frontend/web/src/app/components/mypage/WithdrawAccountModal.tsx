// 회원 탈퇴 확인 창 (2026-12-16 사용자 결정)
// 1) 열 때 탈퇴 조건 확인(GET /auth/account/withdraw/check) → 막는 사유가 있으면 목록만 보여 주고 닫기
// 2) 없으면 안내(하위 회원·IB) + $50 이하 잔액 포기 동의 + 본인 확인(2FA 켜짐=OTP, 아니면 비밀번호,
//    비밀번호 없는 Google 가입 계정=이메일 인증코드) → 탈퇴
import { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { AlertCircle, Ban, Info, Loader2 } from 'lucide-react';
import { getApiErrorCode, getApiErrorMessage } from '@altosfunding/shared/api/errors';
import {
  getWithdrawCheck,
  sendWithdrawCode,
  type WithdrawCheckItem,
} from '@/api/user';
import { useWithdrawAccountMutation } from '@/app/queries/profile';
import { useLocale } from '@/app/i18n/LocaleContext';

type Props = {
  open: boolean;
  onClose: () => void;
  onWithdrawn: () => void;
};

const RESEND_SECONDS = 60;

const fmtAmount = (value?: number | null) =>
  (value ?? 0).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function fill(template: string, item: { count?: number; amount?: number | null; limit?: number | null }) {
  return template
    .replace('{count}', String(item.count ?? 0))
    .replace('{amount}', fmtAmount(item.amount))
    .replace('{limit}', fmtAmount(item.limit));
}

export function WithdrawAccountModal({ open, onClose, onWithdrawn }: Props) {
  const { T } = useLocale();
  const text = T.myAccount;

  const check = useQuery({
    queryKey: ['account-withdraw-check'],
    queryFn: getWithdrawCheck,
    enabled: open,
    staleTime: 0,
    gcTime: 0,
    retry: false,
  });
  const { mutateAsync: withdraw, isPending: isWithdrawing } = useWithdrawAccountMutation();

  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [agreeForfeit, setAgreeForfeit] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [timer, setTimer] = useState(0);
  const [buttonReady, setButtonReady] = useState(false);

  // 창을 열 때마다 입력을 비우고, 실수 클릭을 막으려고 1초 뒤에 탈퇴 버튼을 켠다.
  useEffect(() => {
    if (!open) return;
    setPassword('');
    setCode('');
    setAgreeForfeit(false);
    setError('');
    setNotice('');
    setButtonReady(false);
    const id = window.setTimeout(() => setButtonReady(true), 1000);
    return () => window.clearTimeout(id);
  }, [open]);

  useEffect(() => {
    if (timer <= 0) return;
    const id = window.setTimeout(() => setTimer((t) => t - 1), 1000);
    return () => window.clearTimeout(id);
  }, [timer]);

  const errorText = (e: unknown) => {
    const code = getApiErrorCode(e);
    return (code && text.wdErrors[code]) || getApiErrorMessage(e, text.requestFailed);
  };

  const sendCode = useMutation({
    mutationFn: sendWithdrawCode,
    onSuccess: () => {
      setError('');
      setNotice(text.wdCodeSent);
      setTimer(RESEND_SECONDS);
    },
    onError: (e) => {
      setNotice('');
      setError(errorText(e));
    },
  });

  const data = check.data;
  const method = data?.verify_method;
  const blockers = data?.blockers ?? [];
  const warnings = data?.warnings ?? [];
  const forfeitRequired = Boolean(data?.forfeit_required);

  const verifyFilled =
    method === 'PASSWORD' ? password.length > 0 : method === '2FA' || method === 'EMAIL_CODE' ? code.trim().length > 0 : false;
  const canSubmit =
    Boolean(data?.can_withdraw) && verifyFilled && (!forfeitRequired || agreeForfeit) && buttonReady && !isWithdrawing;

  const handleSubmit = async () => {
    if (!canSubmit || !data) return;
    setError('');
    try {
      await withdraw({
        password: method === 'PASSWORD' ? password : undefined,
        code: method === 'PASSWORD' ? undefined : code.trim(),
        forfeit_balance: forfeitRequired ? agreeForfeit : false,
      });
      onWithdrawn();
    } catch (e) {
      setError(errorText(e));
      // 조건이 바뀌었으면(새 입금 등) 최신 상태로 다시 보여 준다.
      const errCode = getApiErrorCode(e);
      if (errCode === 'withdraw_blocked' || errCode === 'balance_forfeit_required') {
        void check.refetch();
      }
    }
  };

  const renderItem = (item: WithdrawCheckItem, labels: Record<string, string>, fallback: string) => (
    <li key={item.code} className="flex gap-2 text-sm leading-relaxed">
      <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-current opacity-70" />
      <span>{labels[item.code] ? fill(labels[item.code], item) : fallback}</span>
    </li>
  );

  const inputClass =
    'w-full rounded-lg border border-[#2a2a3a] bg-[#1a1a24] px-4 py-2.5 text-sm text-white placeholder:text-gray-500 focus:border-red-500/50 focus:outline-none';

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="fixed inset-0 bg-black/80 backdrop-blur-sm z-[60]"
            onClick={onClose}
          />

          <motion.div
            initial={{ opacity: 0, scale: 0.95, y: 20 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 20 }}
            transition={{ duration: 0.3, type: 'spring', damping: 25, stiffness: 300 }}
            className="fixed inset-0 z-[60] flex items-center justify-center p-4 pointer-events-none"
          >
            <div
              className="pointer-events-auto bg-[#0f0f17] border border-red-500/30 rounded-2xl shadow-2xl shadow-red-500/20 max-w-md w-full max-h-[90dvh] flex flex-col"
              data-testid="withdraw-account-modal"
            >
              {/* Header */}
              <div className="px-8 py-6 border-b border-red-500/20 bg-gradient-to-r from-red-500/10 to-red-600/10 shrink-0">
                <div className="flex items-center gap-3">
                  <div className="w-12 h-12 rounded-lg bg-red-500/20 border border-red-500/30 flex items-center justify-center">
                    {blockers.length > 0 ? (
                      <Ban size={24} className="text-red-400" />
                    ) : (
                      <AlertCircle size={24} className="text-red-400" />
                    )}
                  </div>
                  <div>
                    <h2 className="text-xl text-white font-medium">
                      {blockers.length > 0 ? text.wdBlockedTitle : text.areYouSure}
                    </h2>
                    <p className="text-gray-400 text-sm mt-0.5">
                      {blockers.length > 0 ? text.wdBlockedDesc : text.actionCannotBeUndone}
                    </p>
                  </div>
                </div>
              </div>

              {/* Body */}
              <div className="p-8 overflow-y-auto space-y-5">
                {check.isLoading && (
                  <div className="flex items-center gap-2 text-sm text-gray-400">
                    <Loader2 size={16} className="animate-spin" />
                    {text.wdChecking}
                  </div>
                )}

                {check.isError && (
                  <div className="p-4 bg-red-500/10 border border-red-500/20 rounded-lg text-sm text-red-300">
                    {text.wdCheckFailed}
                  </div>
                )}

                {data && blockers.length > 0 && (
                  <ul className="p-4 bg-red-500/10 border border-red-500/20 rounded-lg text-red-300 space-y-2">
                    {blockers.map((b) => renderItem(b, text.wdBlockers, text.wdBlockerUnknown))}
                  </ul>
                )}

                {data && blockers.length === 0 && (
                  <>
                    <p className="text-gray-300 text-sm leading-relaxed">{text.deactivateConfirmQuestion}</p>
                    <div className="p-4 bg-red-500/10 border border-red-500/20 rounded-lg">
                      <p className="text-red-300 text-sm leading-relaxed">{text.deactivateDataWarning}</p>
                    </div>

                    {warnings.length > 0 && (
                      <div className="p-4 bg-amber-500/10 border border-amber-500/20 rounded-lg text-amber-200">
                        <div className="flex items-center gap-2 mb-2 text-sm font-medium">
                          <Info size={16} />
                          {text.wdWarningsTitle}
                        </div>
                        <ul className="space-y-1.5">
                          {warnings.map((w) => renderItem(w, text.wdWarnings, ''))}
                        </ul>
                      </div>
                    )}

                    {forfeitRequired && (
                      <div className="p-4 bg-[#1a1a24] border border-[#2a2a3a] rounded-lg space-y-3">
                        <p className="text-sm text-gray-300 leading-relaxed">
                          {fill(text.wdForfeitDesc, { amount: data.balance })}
                        </p>
                        <label className="flex items-start gap-2 text-sm text-white cursor-pointer">
                          <input
                            type="checkbox"
                            checked={agreeForfeit}
                            onChange={(e) => setAgreeForfeit(e.target.checked)}
                            className="mt-0.5 h-4 w-4 accent-red-500"
                          />
                          <span>{fill(text.wdForfeitAgree, { amount: data.balance })}</span>
                        </label>
                      </div>
                    )}

                    <div className="space-y-2">
                      <h3 className="text-sm font-medium text-white">{text.wdVerifyTitle}</h3>
                      {method === 'PASSWORD' && (
                        <>
                          <label className="block text-xs font-medium text-gray-300">{text.wdPasswordLabel}</label>
                          <input
                            type="password"
                            autoComplete="current-password"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            placeholder={text.wdPasswordPlaceholder}
                            className={inputClass}
                          />
                        </>
                      )}
                      {method === '2FA' && (
                        <>
                          <label className="block text-xs font-medium text-gray-300">{text.wdOtpLabel}</label>
                          <input
                            inputMode="numeric"
                            autoComplete="one-time-code"
                            value={code}
                            onChange={(e) => setCode(e.target.value.replace(/\s/g, '').slice(0, 20))}
                            placeholder={text.wdOtpPlaceholder}
                            className={inputClass}
                          />
                        </>
                      )}
                      {method === 'EMAIL_CODE' && (
                        <>
                          <p className="text-xs text-gray-400 leading-relaxed">{text.wdEmailCodeDesc}</p>
                          <label className="block text-xs font-medium text-gray-300">{text.wdEmailCodeLabel}</label>
                          <div className="flex gap-2">
                            <input
                              inputMode="numeric"
                              autoComplete="one-time-code"
                              value={code}
                              onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                              placeholder={text.wdEmailCodePlaceholder}
                              className={inputClass}
                            />
                            <button
                              type="button"
                              onClick={() => sendCode.mutate()}
                              disabled={timer > 0 || sendCode.isPending}
                              className="shrink-0 rounded-lg border border-[#2a2a3a] bg-[#1a1a24] px-4 text-sm text-gray-200 hover:bg-[#2a2a3a] disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              {sendCode.isPending
                                ? text.wdSending
                                : timer > 0
                                  ? `${timer}s`
                                  : sendCode.isSuccess
                                    ? text.wdResendCode
                                    : text.wdSendCode}
                            </button>
                          </div>
                        </>
                      )}
                    </div>
                  </>
                )}

                {notice && !error && <p className="text-sm text-[#00FF94]">{notice}</p>}
                {error && <p className="text-sm text-red-400">{error}</p>}
              </div>

              {/* Footer */}
              <div className="px-8 py-6 border-t border-red-500/20 bg-gradient-to-r from-[#0f0f17] to-[#12121a] flex justify-end gap-3 shrink-0">
                {check.isError && (
                  <button
                    onClick={() => void check.refetch()}
                    className="px-6 py-2.5 bg-[#1a1a24] text-gray-300 rounded-lg hover:bg-[#2a2a3a] hover:text-white transition-colors font-medium"
                  >
                    {text.wdRetry}
                  </button>
                )}
                <button
                  onClick={onClose}
                  className="px-6 py-2.5 bg-[#1a1a24] text-gray-300 rounded-lg hover:bg-[#2a2a3a] hover:text-white transition-colors font-medium"
                >
                  {data && blockers.length === 0 ? text.keepMyAccount : text.wdClose}
                </button>
                {data && blockers.length === 0 && (
                  <button
                    onClick={handleSubmit}
                    disabled={!canSubmit}
                    className="px-6 py-2.5 bg-red-500 text-white rounded-lg hover:bg-red-600 transition-colors font-medium flex items-center gap-2 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    <AlertCircle size={18} />
                    <span>{isWithdrawing ? text.wdWithdrawing : text.yesDeactivate}</span>
                  </button>
                )}
              </div>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
