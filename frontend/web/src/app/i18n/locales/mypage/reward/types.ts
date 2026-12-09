export interface RewardTranslations {
  // Tabs
  tabReferralReward: string;
  tabMileageReward: string;

  // Mileage reward tab (목록은 추후 구현)
  mileageHistory: string;
  mileageHistorySubtitle: string;
  mileageEarned: string;
  mileageUsed: string;
  mileageExpired: string;
  mileageStatusCancelled: string;
  mileageComingSoon: string;

  // Section header
  rewardHistory: string;
  rewardHistorySubtitle: string;

  // Filter dropdowns
  allTypes: string;
  referralCommission: string;
  tradingBonus: string;
  affiliateCommission: string;
  affiliatePromotionCommission: string;
  allStatus: string;
  statusCompleted: string;
  statusPending: string;
  statusFailed: string;
  resetFilters: string;

  // Table column headers
  colDate: string;
  colType: string;
  colDescription: string;
  colAmount: string;
  colStatus: string;

  // Dynamic description content
  referee: string;
  /** 추천인 리워드 설명. {name} = 구매자(피추천인) 이름, 일부 가림 (예: 김**수) */
  referralFirstPurchase: string;
  /** 구매자 이름을 모를 때의 추천인 리워드 설명 */
  referralFirstPurchaseNoName: string;
  fundedPayoutPayBack: string;

  // Mobile card
  rewardAmount: string;

  // Failure tooltip
  failureReason: string;
  showFailureReason: string;
  closeFailureReasonTooltip: string;

  // Empty state
  emptyMessage: string;
  emptyTitle: string;
  emptyDescription: string;
  summaryLabel: string;
  endOfResults: string;

  // Pagination
  showingPagination: string;
  previous: string;
  next: string;

  // Reward dashboard / modal text
  totalRewardBalance: string;
  reward: string;
  referralProgram: string;
  referralProgramDescription: string;
  viewReferralDetails: string;
  withdrawRewards: string;
  withdrawRewardsSubtitle: string;
  withdrawalAmountPlaceholder: string;
  walletAddressPlaceholder: string;
  requestWithdrawal: string;

  // Transfer modal
  transferToTotalAsset: string;
  transferSubtitle: string;
  transferDirection: string;
  from: string;
  to: string;
  available: string;
  currentBalance: string;
  totalAsset: string;
  transferAmount: string;
  enterAmount: string;
  minimumAmount: string;
  useMax: string;
  transferInformation: string;
  transferInfoSourceToAsset: string;
  transferInfoInstantFree: string;
  transferInfoMinimum: string;
  transferInfoBalanceUpdate: string;
  cancel: string;
  confirmTransfer: string;
  amountRequired: string;
  amountGreaterThanZero: string;
  insufficientBalance: string;
  minimumTransferAmount: string;
}
