-- Worker 운영 경고 관리자 메일 (2026-12-17 사용자 결정, MT4 demo 429 대책)
-- 펀디드(live) 평가금액 일괄 조회가 연속 실패하거나, 챌린지 거래 수집이 받아야 할 시점에서 오래 밀리면
-- MT4_ALERT_EMAILS로 보낸다 (app/services/ops_alert.py). 템플릿 내용은 app/services/email_templates.py DEFAULT_TEMPLATES와 같아야 한다.
insert into core.email_templates (id, name, description, is_system, variables) values
  ('worker_ops_alert', $tpl$Worker 운영 경고 (관리자 알림)$tpl$, $tpl$Worker가 감시·수집 문제를 발견하면 발송 (펀디드 평가금액 일괄 조회 연속 실패, 챌린지 거래 수집 지연 등, MT4_ALERT_EMAILS)$tpl$, true, array['title', 'detail', 'environment', 'occurred_at']::text[])
on conflict (id) do nothing;

insert into core.email_template_contents (template_id, locale, subject, html_content) values
  ('worker_ops_alert', 'en', $tpl$[Altos Funding][Alert] {{ title }}$tpl$,
   $tpl$<h2 style="color:#d92d20;font-size:18px;margin:0 0 16px 0;">{{ title }}</h2>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Environment</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ environment }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">Time</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ occurred_at }}</td></tr></table>
<p style="white-space:pre-line;">{{ detail }}</p>$tpl$),
  ('worker_ops_alert', 'ko', $tpl$[Altos Funding][경고] {{ title }}$tpl$,
   $tpl$<h2 style="color:#d92d20;font-size:18px;margin:0 0 16px 0;">{{ title }}</h2>
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;"><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">환경</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ environment }}</td></tr><tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">발생 시각</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{{ occurred_at }}</td></tr></table>
<p style="white-space:pre-line;">{{ detail }}</p>$tpl$)
on conflict (template_id, locale) do nothing;
