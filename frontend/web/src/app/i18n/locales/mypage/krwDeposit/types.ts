export interface KrwDepositTranslations {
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

  // 1단계: 금액·송금인 명
  amountLabel: string;
  amountPlaceholder: string;
  amountRange: string; // {min} {max}
  amountMin: string; // {min}
  dailyRemaining: string; // {amount}
  errAmountRequired: string;
  errAmountInvalid: string;
  errAmountMin: string; // {min}
  errAmountMax: string; // {max}
  errAmountDaily: string; // {amount}
  rateLabel: string;
  rateValue: string; // {rate}
  convertedLabel: string;
  feeLabel: string; // {pct}
  totalLabel: string;
  calculating: string;
  quoteHint: string; // {minutes}
  senderLabel: string;
  senderPlaceholder: string;
  senderHint: string;
  errSenderRequired: string;
  noticeTitle: string;
  noticeDefault: string[]; // {minutes}
  quoteChanged: string;
  submit: string;
  cancel: string;
  close: string;

  // 2단계: 송금 안내
  guideTitle: string;
  guideSubtitle: string;
  payAmount: string;
  bankName: string;
  accountNumber: string;
  accountHolder: string;
  senderName: string;
  requestedUsdt: string;
  deadline: string;
  remaining: string; // {time}
  expired: string;
  guideNotice: string[];
  cancelRequest: string;
  cancelConfirm: string;
  cancelled: string;
  done: string;
  copied: string;

  apiErrorMessages: Record<string, string>;
  requestFailed: string;
}
