export interface StartNewChallengeTranslations {
  // Page header
  pageTitle: string;
  accountSizeTitle: string;
  accountSizeSubtitle: string;

  // Account tier names
  tierNames: { starter: string; pro: string; elite: string; prime: string };

  // Card labels
  mostPopular: string;
  fundingCapital: string;
  oneTimeFee: string;
  evaluationPhase: string;
  fundedAccount: string;

  // Stage section headings
  challengeStage: string;
  fundedStage: string;

  // Row labels inside cards
  phase: string;
  tradingPeriod: string;
  dailyLossLimit: string;
  maxDrawdown: string;
  maxDrawdownEod: string;
  /** 카드 Challenge Stage의 'Min. Trading Days' (룰셋 최소 거래일) */
  minTradingDaysShort: string;
  consistency: string;
  profitSplit: string;
  leverage: string;
  daysFormat: string; // "{n} Days"
  noOpenRound: string;
  paymentComingSoonTitle: string;
  paymentComingSoonMsg: string;
  tooltips: {
    profitTarget: string;
    /** 펀딩 단계 수익 목표 */
    fundedProfitTarget: string;
    maxDrawdownEod: string;
    /** 펀딩 단계 최대 낙폭(EOD) */
    fundedMaxDrawdownEod: string;
    dailyLossLimit: string;
    minTradingDays: string;
    consistency: string;
    tradingPeriod: string;
    profitSplit: string; // "{trader}" / "{company}"
    maxDrawdown: string;
    leverage: string;
  };
  activationFee: string;
  consistencyRule: string;
  none: string;

  // Trading objectives block
  tradingObjectives: string;
  profitTarget: string;
  maxDailyLoss: string;
  maxTotalDrawdown: string;
  minTradingDays: string;
  noTimeLimit: string;
  leverageText: string;

  // Quantity selector
  quantityLabel: string;
  account: string;
  accounts: string;
  dailyLimitInfo: string;
  dailyLimitReachedTitle: string;
  dailyLimitReached: string;
  dailyLimitExceeded: string;

  // Order summary
  orderSummary: string;
  challengeAccountType: string;
  quantity: string;
  totalAmount: string;
  proceedToPayment: string;
  chooseChallengeAccountType: string;
  selected: string;
  fiveDays: string;
  requestFailed: string;
  processing: string;
  checking: string;
  noActiveChallenges: string;
  completePaymentError: string;
  profileNameRequired: string;
  challengeUnavailable: string;
  challengeChanged: string;
  refreshFailed: string;

  // Refund note
  refundableRegFee: string;
  refundableRegFeeDesc: string;

  // Payment method selection
  selectPaymentMethod: string;
  cryptoPayment: string;
  creditDebitCard: string;
  enterBillingDetails: string;
  purchaseChallenge: string;

  // Payment modal
  completePaymentTitle: string;
  completePaymentSub: string;
  availableTotalAsset: string;
  challengeDetails: string;
  paymentSummary: string;
  challengeFee: string;
  processingFee: string;
  free: string;
  discountCode: string;
  discountCodePlaceholder: string;
  verifyCode: string;
  verifyingCode: string;
  discountApplied: string; // "{rate}% off applied"
  discountInvalid: string;
  discountAmount: string;
  couponErrors: {
    coupon_not_found: string;
    coupon_inactive: string;
    coupon_not_started: string;
    coupon_expired: string;
    coupon_exhausted: string;
    coupon_not_applicable: string;
    coupon_already_used: string;
    coupon_changed: string;
    check_failed: string;
  };
  totalPayment: string;
  remainingBalance: string;
  paymentInfoTitle: string;
  /** warning이 true인 줄은 빨간색으로 표시 */
  paymentInfoItems: { text: string; warning?: boolean }[];
  cancel: string;
  completePaymentBtn: string;

  // Insufficient funds modal
  insufficientFunds: string;
  unableToComplete: string;
  insufficientFundsMsg: string;
  requiredAmount: string;
  currentBalance: string;
  amountNeeded: string;
  close: string;
  goToMyAsset: string;

  // Success toast
  paymentSuccessful: string;
  paymentSuccessMsg: string;

  // Purchase result (MT4 account issuance)
  purchaseResultTitle: string;
  purchaseResultMsg: string;
  orderNumber: string;
  accountIssuing: string;
  accountIssued: string;
  accountIssueFailed: string;
  accountIssueRefunded: string;
  credentialsByEmail: string;
  checkMyAccount: string;
}
