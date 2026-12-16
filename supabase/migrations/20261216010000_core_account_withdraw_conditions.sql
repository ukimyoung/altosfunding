-- 회원 탈퇴 조건 (2026-12-16 사용자 결정)
-- 1) 비밀번호가 없는 계정(Google 가입·2FA 꺼짐)의 탈퇴 본인 확인 이메일 코드 (purpose ACCOUNT_WITHDRAW)
-- 2) 탈퇴 시 $50 이하 잔액 포기 → 회사 수익 계정
--    분개: 차) LIABILITY:USER_WALLET / 대) REVENUE:FORFEITED_BALANCE

alter table core.email_verifications drop constraint email_verifications_purpose_check;
alter table core.email_verifications
  add constraint email_verifications_purpose_check
  check (purpose in ('SIGNUP', 'WITHDRAW_REQUEST', 'PASSWORD_RESET', 'PARTNER_ACTIVATION', 'EMAIL_CHANGE', 'ACCOUNT_WITHDRAW'));

insert into core.ledger_accounts (code, name, account_type, description) values
  ('REVENUE:FORFEITED_BALANCE', '탈퇴 회원 포기 잔액', 'REVENUE', '회원 탈퇴 때 회원이 포기에 동의한 지갑 잔액 ($50 이하)')
on conflict (code) do nothing;

-- 메일 템플릿 (app/services/email_templates.py DEFAULT_TEMPLATES와 같은 내용)
insert into core.email_templates (id, name, description, is_system, variables) values
  ('account_withdraw_code', $tpl$회원 탈퇴 인증코드$tpl$, $tpl$비밀번호가 없는 계정(Google 가입)이 회원 탈퇴를 진행할 때 본인 이메일로 즉시 발송$tpl$, true, array['verification_code', 'expiry_minutes']::text[])
on conflict (id) do nothing;

insert into core.email_template_contents (template_id, locale, subject, html_content) values
  ('account_withdraw_code', 'en', $tpl$[Altos Funding] Account closure verification code$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">Account Closure</h2>
<p>Enter the code below to confirm closing your Altos Funding account. Once closed, the account cannot be restored.</p>
<div style="text-align:center;margin:24px 0;"><span style="font-size:32px;font-weight:bold;letter-spacing:8px;color:#1a1a2e;">{{ verification_code }}</span></div>
<p>The verification code will expire after {{ expiry_minutes }} minutes. Do not share your code with anyone.</p>
<p>If you did not request this, please change your password or contact support.</p>$tpl$),
  ('account_withdraw_code', 'ko', $tpl$[Altos Funding] 회원 탈퇴 인증코드$tpl$,
   $tpl$<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">회원 탈퇴 확인</h2>
<p>Altos Funding 회원 탈퇴를 진행하려면 아래 인증코드를 입력해 주세요. 탈퇴한 계정은 되돌릴 수 없습니다.</p>
<div style="text-align:center;margin:24px 0;"><span style="font-size:32px;font-weight:bold;letter-spacing:8px;color:#1a1a2e;">{{ verification_code }}</span></div>
<p>인증코드는 {{ expiry_minutes }}분 동안 유효합니다. 다른 사람에게 코드를 알려 주지 마세요.</p>
<p>직접 요청하지 않으셨다면 고객센터로 문의해 주세요.</p>$tpl$)
on conflict (template_id, locale) do nothing;
