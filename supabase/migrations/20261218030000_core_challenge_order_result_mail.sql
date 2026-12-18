-- 챌린지 구매 메일 시점 변경 (2026-12-18 사용자 결정)
-- 구매 완료(challenge_applied) 메일은 결제 순간이 아니라 주문의 계좌 발급이 모두 끝난 뒤 Worker가 보낸다.
-- 발급하지 못해 환불한 계좌가 있으면 새 템플릿 challenge_order_refunded로 환불 안내를 보낸다.
-- 템플릿 내용은 app/services/email_templates.py DEFAULT_TEMPLATES와 같아야 한다.
insert into core.email_templates (id, name, description, is_system, variables) values
  ('challenge_order_refunded', $tpl$챌린지 계좌 발급 실패·환불 안내$tpl$, $tpl$챌린지 티켓 구매 후 MT4 계좌를 끝내 발급하지 못해 결제 금액을 지갑으로 환불했을 때 (주문의 발급이 모두 끝난 뒤)$tpl$, true, array['user_name', 'challenge_name', 'quantity', 'amount']::text[])
on conflict (id) do nothing;

insert into core.email_template_contents (template_id, locale, subject, html_content) values
  ('challenge_order_refunded', 'en', $tpl$[Altos Funding] Challenge account could not be issued - refunded$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">Challenge Account Not Issued</h2>
<p>Dear {{ user_name }},</p>
<p>We were unable to issue the challenge account you purchased due to a problem while creating it. The payment has been refunded to your wallet.</p>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Challenge Type</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ challenge_name }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Refunded Quantity</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ quantity }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Refunded Amount</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ amount }} USDT</td></tr></table>
<p>We apologize for the inconvenience. You can purchase the challenge again, or contact us through <strong>1:1 Inquiry</strong> on our website if you have any questions.</p>$tpl$),
  ('challenge_order_refunded', 'ko', $tpl$[Altos Funding] 챌린지 계좌 발급 실패 및 환불 안내$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">챌린지 계좌 발급 실패 안내</h2>
<p>{{ user_name }}님, 안녕하세요.</p>
<p>구매하신 챌린지 계좌를 만드는 중 문제가 생겨 계좌를 발급하지 못했습니다. 결제하신 금액은 지갑으로 환불되었습니다.</p>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">챌린지 유형</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ challenge_name }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">환불 수량</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ quantity }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">환불 금액</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ amount }} USDT</td></tr></table>
<p>불편을 드려 죄송합니다. 다시 구매하시거나, 궁금한 점은 웹사이트의 <strong>1:1 문의</strong>로 남겨 주세요.</p>$tpl$)
on conflict (template_id, locale) do nothing;

-- 구매 완료 메일: 설명과 마지막 안내 문장만 바꾼다 (관리자가 고친 다른 내용은 그대로 둔다).
update core.email_templates set description = $tpl$챌린지 티켓 구매 후 계좌 발급이 모두 끝났을 때 (발급된 계좌가 있으면, 수량·금액은 발급된 계좌 기준)$tpl$ where id = 'challenge_applied';
update core.email_template_contents
   set html_content = replace(html_content, $tpl$<p>You will receive a separate email once your challenge account has been created.</p>$tpl$,
                              $tpl$<p>Your challenge account details (MT4 login and password) are sent in a separate email.</p>$tpl$)
 where template_id = 'challenge_applied' and locale = 'en';
update core.email_template_contents
   set html_content = replace(html_content, $tpl$<p>챌린지 계좌가 생성되면 별도 메일로 안내드립니다.</p>$tpl$,
                              $tpl$<p>챌린지 계좌 정보(MT4 계좌·비밀번호)는 별도 메일로 안내드립니다.</p>$tpl$)
 where template_id = 'challenge_applied' and locale = 'ko';
