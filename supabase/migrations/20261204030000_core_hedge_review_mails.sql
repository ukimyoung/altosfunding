-- 양방향 거래 검토 회원 메일 (2026-12-04 사용자 결정, 4단계): 소명 요청·위반 확정(불합격) 안내.
-- 템플릿 내용은 app/services/email_templates.py DEFAULT_TEMPLATES와 같아야 한다.
insert into core.email_templates (id, name, description, is_system, variables) values
  ('hedge_info_request', $tpl$양방향 거래 소명 요청$tpl$, $tpl$양방향 거래 검토 중인 챌린지 계좌에 관리자가 소명을 요청하면 발송 (답변은 1:1 문의)$tpl$, true, array['user_name', 'challenge_name', 'mt4_login', 'message']::text[]),
  ('hedge_violation_confirmed', $tpl$양방향 거래 위반 확정 (챌린지 불합격)$tpl$, $tpl$양방향 거래 검토에서 관리자가 위반 확정하면 발송 (불합격, 환불 없음, 이의는 1:1 문의)$tpl$, true, array['user_name', 'challenge_name', 'mt4_login', 'start_date', 'end_date']::text[])
on conflict (id) do nothing;

insert into core.email_template_contents (template_id, locale, subject, html_content) values
  ('hedge_info_request', 'en', $tpl$[Altos Funding] Request for clarification on your challenge result (MT4 {{ mt4_login }})$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">Request for Clarification</h2>
<p>Dear {{ user_name }},</p>
<p>While reviewing the result of the challenge account below, we found trades that were opened in the opposite direction at almost the same time as trades in another challenge account. The result is being reviewed, and the pass result and funded account issuance are on hold until the review is complete.</p>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Challenge</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ challenge_name }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">MT4 Login Account</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ mt4_login }}</td></tr></table>
<p><strong>What we would like you to explain</strong></p>
<div style="background-color:#f5f4fb;border-radius:8px;padding:16px;margin:8px 0 20px 0;">{{ message|nl2br }}</div>
<p>Please reply through <strong>1:1 Inquiry</strong> on our website. We will let you know the result after reviewing your reply.</p>$tpl$),
  ('hedge_info_request', 'ko', $tpl$[Altos Funding] 챌린지 결과 확인을 위한 소명 요청 (MT4 {{ mt4_login }})$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">소명 요청 안내</h2>
<p>{{ user_name }}님, 안녕하세요.</p>
<p>아래 챌린지 계좌의 결과를 확인하는 중에, 다른 챌린지 계좌와 거의 같은 시각에 반대 방향으로 진입한 거래가 확인되었습니다. 현재 결과 확인이 진행 중이며, 확인이 끝날 때까지 합격 처리와 펀디드 계좌 발급이 보류됩니다.</p>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">챌린지</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ challenge_name }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">MT4 계좌</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ mt4_login }}</td></tr></table>
<p><strong>요청 내용</strong></p>
<div style="background-color:#f5f4fb;border-radius:8px;padding:16px;margin:8px 0 20px 0;">{{ message|nl2br }}</div>
<p>웹사이트의 <strong>1:1 문의</strong>로 답변해 주세요. 답변 내용을 확인한 뒤 결과를 안내해 드립니다.</p>$tpl$),
  ('hedge_violation_confirmed', 'en', $tpl$[Altos Funding] Challenge result notification (MT4 {{ mt4_login }})$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">Challenge Result Notification</h2>
<p>Dear {{ user_name }},</p>
<p>After review, the trades in the challenge account below were found to violate the rule in our Terms of Service that prohibits opposite-direction (hedging) trades between accounts. The challenge result has therefore been processed as Fail.</p>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Challenge</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ challenge_name }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">MT4 Login Account</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ mt4_login }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Period</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ start_date }} – {{ end_date }} (GMT)</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Result</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">Fail (cross-account hedging rule violation)</td></tr></table>
<p>As this result is due to a rule violation, the challenge fee is not refundable.</p>
<p>If you have any objection, please contact us through <strong>1:1 Inquiry</strong> on our website.</p>$tpl$),
  ('hedge_violation_confirmed', 'ko', $tpl$[Altos Funding] 챌린지 결과 안내 (MT4 {{ mt4_login }})$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">챌린지 결과 안내</h2>
<p>{{ user_name }}님, 안녕하세요.</p>
<p>확인 결과, 아래 챌린지 계좌의 거래가 이용약관의 계좌 간 양방향(반대 방향) 거래 금지 규정을 위반한 것으로 확인되어 챌린지 결과가 불합격 처리되었습니다.</p>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">챌린지</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ challenge_name }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">MT4 계좌</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ mt4_login }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">기간</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ start_date }} – {{ end_date }} (GMT)</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">결과</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">불합격 (계좌 간 양방향 거래 규정 위반)</td></tr></table>
<p>규정 위반에 따른 불합격이므로 참가비는 환불되지 않습니다.</p>
<p>이의가 있으시면 웹사이트의 <strong>1:1 문의</strong>로 연락해 주세요.</p>$tpl$)
on conflict (template_id, locale) do nothing;
