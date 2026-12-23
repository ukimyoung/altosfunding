-- 대회 시작 전 챌린지 주문 취소 (백오피스 재무/정산 > 전체구매/결제이력 상세 팝업, 2026-12-23 사용자 결정)
--
-- 규칙
-- - 대회 시작 전(challenges.status = PENDING, start_at 이전)이고 발급이 끝난 거래 전 계좌만 취소한다. 계좌 단위로 고를 수 있다.
-- - 결제 금액을 회원 통합 지갑으로 환불하고 IB·쿠폰 커미션을 회수한다. 취소 뒤 남은 구매가 없으면 추천인 리워드를 반려·회수한다.
-- - 취소한 계좌: trading_accounts.status = CANCELLED, provision_status = DONE (발급 실패 환불은 provision_status = FAILED).
--   사유·처리자·시각은 trading_account_status_history(action = ORDER_CANCEL)에 남긴다.
--
-- 분개
--   환불: 차) REVENUE:CHALLENGE_SALES / 대) LIABILITY:USER_WALLET (계좌별 결제 금액, 구매 분개의 역분개)
--   추천인 리워드 회수: 차) LIABILITY:USER_WALLET / 대) EXPENSE:REFERRAL_REWARD

alter table core.trading_account_status_history drop constraint trading_account_status_history_action_check;
alter table core.trading_account_status_history
  add constraint trading_account_status_history_action_check
  check (action in ('FREEZE', 'UNFREEZE', 'BAN', 'RULE_VIOLATION', 'EVALUATION',
                    'PAYOUT_REQUEST', 'PAYOUT_EXECUTED', 'PAYOUT_REJECTED', 'HEDGE', 'ORDER_CANCEL'));

insert into core.admin_permissions (key, resource, action, label, is_sensitive, sort) values
  ('order.execute', 'order', 'execute', '전체구매/결제이력 주문 취소(환불)', true, 125)
on conflict (key) do nothing;

-- 재무 담당에게 준다. 슈퍼관리자는 원래 모든 권한. 다른 역할은 관리자 역할 화면에서 켤 수 있다.
insert into core.admin_role_permissions (role_id, permission_key)
select r.id, 'order.execute'
from core.admin_roles r
where r.code = 'finance'
on conflict do nothing;

-- 취소 안내 메일. 내용은 app/services/email_templates.py DEFAULT_TEMPLATES와 같아야 한다.
insert into core.email_templates (id, name, description, is_system, variables) values
  ('challenge_order_cancelled', $tpl$챌린지 주문 취소·환불 안내$tpl$, $tpl$관리자가 대회 시작 전 챌린지 주문(전체 또는 일부 계좌)을 취소하고 결제 금액을 지갑으로 환불했을 때$tpl$, true, array['user_name', 'order_id', 'challenge_name', 'quantity', 'mt4_logins', 'amount']::text[])
on conflict (id) do nothing;

insert into core.email_template_contents (template_id, locale, subject, html_content) values
  ('challenge_order_cancelled', 'en', $tpl$[Altos Funding] Your challenge order has been cancelled and refunded$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">Challenge Order Cancelled</h2>
<p>Dear {{ user_name }},</p>
<p>Your challenge order has been cancelled and the payment has been refunded to your wallet. The cancelled account(s) can no longer be used.</p>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Order Number</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ order_id }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Challenge</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ challenge_name }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Cancelled Quantity</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ quantity }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">MT4 Login Account</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ mt4_logins }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Refunded Amount</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ amount }} USDT</td></tr></table>
<p>If you have any questions, please contact us through <strong>1:1 Inquiry</strong> on our website.</p>$tpl$),
  ('challenge_order_cancelled', 'ko', $tpl$[Altos Funding] 챌린지 주문 취소 및 환불 안내$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">챌린지 주문 취소 안내</h2>
<p>{{ user_name }}님, 안녕하세요.</p>
<p>챌린지 주문이 취소되어 결제하신 금액이 지갑으로 환불되었습니다. 취소된 계좌는 더 이상 사용할 수 없습니다.</p>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">주문번호</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ order_id }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">챌린지</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ challenge_name }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">취소 수량</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ quantity }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">MT4 계좌</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ mt4_logins }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">환불 금액</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ amount }} USDT</td></tr></table>
<p>궁금한 점은 웹사이트의 <strong>1:1 문의</strong>로 남겨 주세요.</p>$tpl$)
on conflict (template_id, locale) do nothing;
