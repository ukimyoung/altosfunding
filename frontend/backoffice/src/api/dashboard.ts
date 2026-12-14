import api from './axios';

// 백오피스 대시보드 (Core /admin/dashboard/*). 날짜 경계는 한국 시간(GMT+9).

export type DashboardRange = 'today' | 'yesterday' | 'this_week' | 'this_month';
export type DashboardTrendPeriod = 'daily' | 'weekly' | 'monthly';

export interface DashboardSystem {
  worker_alive: boolean;
  worker_last_seen_at: string | null;
  /** {"DEMO": "OK" | "실패 HTTP 500" | "미설정", "LIVE": ...}. 점검 전이면 빈 객체 */
  mt4: Record<string, string>;
  mt4_checked_at: string | null;
  failed_jobs: number;
  pending_jobs: number;
  provisioning_accounts: number;
}

export interface DashboardActions {
  withdraw_pending_count: number;
  withdraw_pending_amount: number;
  deposit_pending_count: number;
  contacts_unanswered: number;
  rewards_pending_count: number;
  kyc_pending: number;
  // 양방향 거래 검토 대기(검토 대기·소명 요청)와 그중 처리 기한(3영업일) 초과
  hedge_reviews_open?: number;
  hedge_reviews_overdue?: number;
  /** 펀디드 출금 양방(헤지) 의심 처리 대기 (승인 대기·지급 실패 중 지금 점검 결과 HITS) */
  payout_hedge_open?: number;
  // 전량 청산을 기한(5일) 안에 끝내지 못한 계좌 수 (관리자가 MT4에서 직접 닫아야 함)
  close_failed_accounts?: number;
}

export interface DashboardRevenueValue {
  amount: number | null;
  prev_amount: number | null;
  change_pct: number | null;
}

export interface DashboardRevenue {
  challenge: DashboardRevenueValue;
  funded: DashboardRevenueValue & { ready: boolean };
  total: DashboardRevenueValue;
}

export interface DashboardCompetition {
  challenge_id: string;
  name: string;
  product_id: string;
  product_name: string;
  participants: number;
  group_size: number | null;
  start_at: string;
  end_at: string;
}

export interface DashboardCompetitions {
  recruiting: DashboardCompetition[];
  active: DashboardCompetition[];
  recruiting_participants: number;
  active_participants: number;
  ended: { competitions: number; participants: number; passed: number; failed: number };
  pass_rate: { days: number; passed: number; failed: number; rate: number | null };
}

export interface DashboardMembers {
  total_users: number;
  total_users_at_end: number;
  total_users_prev: number;
  total_change_pct: number | null;
  new_signups: number;
  new_signups_prev: number;
  new_signups_change_pct: number | null;
}

export interface DashboardAccounts {
  challenge_active: number;
  challenge_issued: number;
  challenge_issued_prev: number;
  challenge_issued_change_pct: number | null;
  funded_active: number;
  funded_issued: number;
  funded_issued_prev: number;
  funded_issued_change_pct: number | null;
  funded_halted: number;
}

export interface DashboardFunds {
  total_deposit_amount: number;
  total_withdraw_amount: number;
}

/** Stage 별 계좌 지표: 챌린지 (상태는 지금 상태, CANCELLED 제외) */
export interface DashboardChallengeStage {
  total: number;
  /** 진행 전 = PENDING */
  pending: number;
  /** 진행 중 = ACTIVE·IN_PROGRESS·판정 전 CLOSED */
  in_progress: number;
  passed: number;
  /** 탈락 = FAILED·INACTIVE·BANNED */
  failed: number;
  /** 합격 ÷ (합격 + 탈락) × 100, 판정 계좌가 없으면 null */
  pass_rate: number | null;
}

/** Stage 별 계좌 지표: 펀디드 (선택 기간에 하루라도 살아 있던 계좌) */
export interface DashboardFundedStage {
  total: number;
  /** 활성 = ACTIVE·PENDING_PAYOUT */
  active: number;
  ended: number;
  /** 활성 ÷ 전체 × 100 */
  retention_rate: number | null;
}

export interface DashboardStages {
  /** 누적 (기간 선택과 상관없음) */
  challenge_total: DashboardChallengeStage;
  /** 대회 기간이 선택 기간에 걸친 계좌 */
  challenge: DashboardChallengeStage;
  funded: DashboardFundedStage;
}

export interface DashboardSummary {
  range: DashboardRange;
  start_date: string;
  end_date: string;
  prev_start_date: string;
  prev_end_date: string;
  generated_at: string;
  system: DashboardSystem;
  actions: DashboardActions;
  revenue: DashboardRevenue;
  competitions: DashboardCompetitions;
  members: DashboardMembers;
  accounts: DashboardAccounts;
  funds: DashboardFunds;
  stages?: DashboardStages;
}

export interface DashboardSeriesProduct {
  product_id: string;
  label: string;
  values: number[];
}

export interface DashboardSeries {
  labels: string[];
  products: DashboardSeriesProduct[];
  totals: number[];
  sum: number;
}

/** 상품 구분 없는 한 줄 추이 */
export interface DashboardSimpleSeries {
  labels: string[];
  totals: number[];
  sum: number;
}

export type DashboardTrendMetric = 'revenue' | 'accounts' | 'signups' | 'funds';

export interface DashboardTrendParams {
  metric: DashboardTrendMetric;
  period: DashboardTrendPeriod;
  start_date?: string | null;
  end_date?: string | null;
}

export interface DashboardTrends {
  metric: DashboardTrendMetric;
  period: DashboardTrendPeriod;
  start_date: string;
  end_date: string;
  revenue?: DashboardSeries;
  challenge?: DashboardSeries;
  funded?: DashboardSeries;
  signups?: DashboardSimpleSeries;
  deposit?: DashboardSimpleSeries;
  withdraw?: DashboardSimpleSeries;
}

export async function getDashboardSummary(range: DashboardRange): Promise<DashboardSummary> {
  const { data } = await api.get<DashboardSummary>('/v1/admin/dashboard/summary', { params: { range } });
  return data;
}

export async function getDashboardTrends(params: DashboardTrendParams): Promise<DashboardTrends> {
  const { data } = await api.get<DashboardTrends>('/v1/admin/dashboard/trends', {
    params: {
      metric: params.metric,
      period: params.period,
      start_date: params.start_date || undefined,
      end_date: params.end_date || undefined,
    },
  });
  return data;
}
