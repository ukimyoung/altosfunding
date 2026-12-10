import api from './axios';

// 트레이더 관리 > 규정 위반 이력 (Core /api/v1/admin/violation-history)
// 한 줄 = 위반 1건. 자동 감지·최종 판정(미달 포함)·양방향 위반 확정·관리자 비활성/영구정지를 한 목록으로 보여 준다.

export type ViolationTier = 'CHALLENGE' | 'FUNDED';
export type ViolationRuleKey =
  | 'MAX_DRAWDOWN'
  | 'DAILY_LOSS'
  | 'CONSISTENCY'
  | 'PROFIT_TARGET'
  | 'MIN_TRADING_DAYS'
  | 'HEDGE'
  | 'FREEZE'
  | 'BAN';
export type ViolationKind = 'VIOLATION' | 'HALT' | 'WARNING' | 'SHORTFALL' | 'ADMIN';
export type ViolationFinalResult = 'PENDING' | 'HOLD' | 'PASSED' | 'FAILED';

export interface ViolationItem {
  event_id: string;
  source: 'RULE' | 'EVALUATION' | 'HEDGE' | 'ADMIN' | string;
  rule_key: ViolationRuleKey | string;
  kind: ViolationKind | string;
  detected_at: string | null;
  trading_date_from: string | null;
  trading_date_to: string | null;
  days: number;
  observed_value: number | null;
  limit_value: number | null;
  detail: string | null;
  action: string | null;
  actor_email: string | null;
  actor_name: string | null;
  account_id: string;
  tier: ViolationTier | string;
  mt4_login: number | null;
  account_status: string;
  capital: number | null;
  trading_halted_until: string | null;
  daily_loss_count: number;
  final_result: ViolationFinalResult | null;
  product_id: string | null;
  product_name: string | null;
  challenge_id: string | null;
  challenge_name: string | null;
  source_account_id: string | null;
  source_mt4_login: number | null;
  user_id: string;
  user_uid: string | null;
  user_name: string | null;
  email: string | null;
}

export interface ViolationPage {
  items: ViolationItem[];
  total: number;
  page: number;
  size: number;
  pages: number;
}

export interface ListViolationsParams {
  tier: ViolationTier;
  date_from?: string;
  date_to?: string;
  rule_key?: string;
  kind?: string;
  result?: string;
  account_status?: string;
  product_id?: string;
  challenge_id?: string;
  halted_only?: boolean;
  min_daily_loss?: number;
  keyword?: string;
  page?: number;
  size?: number;
}

export interface ViolationSummary {
  date_from: string | null;
  date_to: string | null;
  challenge: {
    total: number;
    accounts: number;
    max_drawdown_accounts: number;
    consistency_warning_active: number;
    consistency_failed: number;
    hedge_confirmed: number;
    profit_target_shortfall: number;
    min_trading_days_shortfall: number;
    admin_action_accounts: number;
    hedge_reviews_open: number;
  };
  funded: {
    total: number;
    accounts: number;
    max_drawdown_accounts: number;
    daily_loss_events: number;
    daily_loss_accounts: number;
    admin_action_accounts: number;
    halted_now: number;
  };
}

export interface ViolationEvaluationCheck {
  key: string;
  label: string;
  passed: boolean;
  detail: string | null;
  values?: Record<string, unknown>;
}

export interface ViolationDetail extends ViolationItem {
  ruleset_snapshot: Record<string, unknown> | null;
  daily_stat: Record<string, number | string | boolean | null> | null;
  daily_warnings: {
    trading_date: string;
    detected_at: string;
    observed_value: number | null;
    limit_value: number | null;
    detail: string | null;
  }[];
  evaluation: {
    result: string;
    period_start: string;
    period_end: string;
    evaluated_at: string;
    checks: ViolationEvaluationCheck[];
  } | null;
  hedge_review: {
    id: string;
    status: string;
    pairs_count: number;
    counterpart_accounts: number;
    same_user: boolean;
    same_ip: boolean;
    referral: boolean;
    decided_at: string | null;
    decision_reason: string | null;
  } | null;
  timeline: ViolationItem[];
  status_history: {
    created_at: string;
    action: string;
    from_status: string;
    to_status: string;
    reason: string | null;
    actor_email: string | null;
    actor_name: string | null;
  }[];
}

export const listViolations = async (params: ListViolationsParams): Promise<ViolationPage> => {
  const response = await api.get<ViolationPage>('/v1/admin/violation-history', {
    params: { ...params, page: params.page ?? 1, size: params.size ?? 20 },
  });
  return response.data;
};

export const getViolationSummary = async (params: {
  date_from?: string;
  date_to?: string;
}): Promise<ViolationSummary> => {
  const response = await api.get<ViolationSummary>('/v1/admin/violation-history/summary', { params });
  return response.data;
};

export const getViolationDetail = async (eventId: string): Promise<ViolationDetail> => {
  const response = await api.get<ViolationDetail>(
    `/v1/admin/violation-history/${encodeURIComponent(eventId)}`,
  );
  return response.data;
};
