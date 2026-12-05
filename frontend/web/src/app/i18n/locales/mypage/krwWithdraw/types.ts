export interface KrwWithdrawTranslations {
  tabUsdt: string;
  tabKrw: string;
  titleKrw: string;
  subtitleKrw: string;
  loading: string;
  loadFailed: string;
  retry: string;

  // 이용 불가
  unavailableDisabled: string;
  unavailableKyc: string;
  unavailableRate: string;
  goToKyc: string;

  // 처리 대기 중인 신청
  openTitle: string; // {count}
  openRow: string; // {usdt} {krw}

  // 1단계: 금액·받는 계좌
  availableBalance: string;
  amountLabel: string;
  amountPlaceholder: string;
  useMax: string;
  amountRange: string; // {min} {max}
  amountMin: string; // {min}
  dailyRemaining: string; // {amount}
  errAmountRequired: string;
  errAmountInvalid: string;
  errAmountMin: string; // {min}
  errAmountMax: string; // {max}
  errAmountDaily: string; // {amount}
  errInsufficient: string;
  rateLabel: string;
  rateValue: string; // {rate}
  convertedLabel: string;
  feeLabel: string; // {pct}
  roundingLabel: string;
  payoutLabel: string;
  calculating: string;
  quoteHint: string;
  accountTitle: string;
  bankLabel: string;
  bankPlaceholder: string;
  banks: string[];
  accountNumberLabel: string;
  accountNumberPlaceholder: string;
  accountNumberHint: string;
  holderLabel: string;
  holderPlaceholder: string;
  holderHint: string;
  savedAccountHint: string;
  errBankRequired: string;
  errAccountNumber: string;
  errHolderRequired: string;
  noticeTitle: string;
  noticeDefault: string[];
  next: string;
  cancel: string;
  close: string;

  // 2단계: 확인·보안 인증
  confirmTitle: string;
  confirmSubtitle: string;
  withdrawUsdt: string;
  bankName: string;
  accountNumber: string;
  accountHolder: string;
  securityTitle: string;
  emailCodeLabel: string;
  emailCodePlaceholder: string;
  sendCode: string;
  sending: string;
  authCodeLabel: string;
  authCodePlaceholder: string;
  authCodeHint: string;
  errEmailCode: string;
  errAuthCode: string;
  emailMissing: string;
  back: string;
  submit: string;
  submitting: string;
  quoteChanged: string;

  // 3단계: 완료
  doneTitle: string;
  doneSubtitle: string;
  requestedAt: string;
  cancelRequest: string;
  cancelConfirm: string;
  cancelledToast: string;
  done: string;

  apiErrorMessages: Record<string, string>;
  requestFailed: string;
}
