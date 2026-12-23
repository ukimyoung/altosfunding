"""메일 템플릿 렌더링과 기본 템플릿.

- 템플릿 본문은 DB(core.email_templates / core.email_template_contents)에 있고 백오피스
  '운영 관리 > 이메일/알림 관리 > 템플릿 관리'에서 수정·등록한다.
- 여기 DEFAULT_TEMPLATES는 Core 코드가 직접 보내는 기본 템플릿이다. 마이그레이션이 같은 내용을 DB에 넣고,
  DB에 템플릿이 없거나 관리자가 고친 템플릿이 렌더링에 실패하면 이 기본값으로 보낸다.
- 제목·본문은 Jinja2 문법({{ 변수 }})을 쓴다. 관리자가 고치는 내용이라 샌드박스 환경에서 렌더링한다.
- 본문(html)은 공통 레이아웃(헤더·푸터) 안에 들어갈 내용만 저장한다.
"""

import re
from dataclasses import dataclass
from html import escape, unescape
from typing import Any

from jinja2.sandbox import ImmutableSandboxedEnvironment
from markupsafe import Markup

from app.config import settings
from app.services.email_templates_legacy import LEGACY_TEMPLATES

SUPPORTED_LOCALES = ("en", "ko")
DEFAULT_LOCALE = "en"


@dataclass(frozen=True)
class EmailAttachment:
    """메일에 붙이는 파일.

    content_id가 있으면 본문 이미지(<img src="cid:...">)로 쓰고 첨부 목록에는 넣지 않는다 (inline).
    없으면 일반 첨부 파일이다.
    """

    filename: str
    content: bytes
    mime_type: str  # 예: image/png
    content_id: str | None = None


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    html: str
    text: str
    attachments: tuple[EmailAttachment, ...] = ()


# 템플릿 본문이 이 값을 쓰지 않았으면(관리자가 {{ 변수 }}를 넣지 않았으면) 본문 끝에 붙인다. 예: 출금 인증서 이미지.
APPEND_HTML_VAR = "_append_html"


def lang(locale: str | None) -> str:
    return "ko" if (locale or "").lower().startswith("ko") else "en"


def _nl2br(value: Any) -> Markup:
    # Markup.join이 각 줄을 이스케이프한다.
    return Markup("<br>").join(str(value or "").split("\n"))


_html_env = ImmutableSandboxedEnvironment(autoescape=True)
_html_env.filters["nl2br"] = _nl2br
_text_env = ImmutableSandboxedEnvironment(autoescape=False)


def render_html(source: str, variables: dict[str, Any]) -> str:
    return _html_env.from_string(source).render(**variables)


def render_subject(source: str, variables: dict[str, Any]) -> str:
    return " ".join(_text_env.from_string(source).render(**variables).split())


_FOOTER = {
    "en": "This email is send-only. For inquiries, please contact",
    "ko": "본 메일은 발신 전용입니다. 문의:",
}


# 헤더 로고(흰색, 투명 배경). 메일 클라이언트(Gmail 등)는 SVG·data URI를 막아 웹 사이트 정적 PNG를 쓴다.
# 파일: frontend/web/public/email/logo-white.png (원본 icons/ms-icon-310x310.png를 흰색으로 변환, 96px)
EMAIL_LOGO_PATH = "/email/logo-white.png"


def email_logo_url() -> str:
    return settings.web_base_url.rstrip("/") + EMAIL_LOGO_PATH


def layout(content_html: str, locale: str) -> str:
    """기존 서버 altos_modern 레이아웃(헤더·본문·푸터)에 본문을 넣는다."""
    lg = lang(locale)
    support = escape(settings.email_support_address)
    logo = escape(email_logo_url())
    return f"""<!DOCTYPE html>
<html lang="{lg}">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>
<body style="font-family:'Helvetica Neue',Arial,sans-serif;background-color:#f4f6f9;color:#1a1a2e;margin:0;padding:20px;">
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f4f6f9;">
<tr><td align="center" style="padding:20px 0;">
<table width="600" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;width:100%;background-color:#ffffff;border-radius:12px;text-align:left;margin:0 auto;">
<tr><td style="background-color:#16264f;padding:28px 40px;border-top-left-radius:12px;border-top-right-radius:12px;">
<table cellpadding="0" cellspacing="0" border="0" role="presentation"><tr>
<td style="vertical-align:middle;padding-right:12px;"><img src="{logo}" width="32" height="32" alt="" style="display:block;width:32px;height:32px;border:0;outline:none;text-decoration:none;"></td>
<td style="vertical-align:middle;"><h1 style="color:#ffffff;font-size:20px;font-weight:700;margin:0;">Altos Funding</h1></td>
</tr></table>
</td></tr>
<tr><td style="padding:36px 40px;font-size:14px;line-height:1.75;color:#444444;background-color:#ffffff;">
{content_html}
</td></tr>
<tr><td style="background-color:#f5f4fb;padding:20px 40px;border-top:1px solid #e8e6f0;text-align:center;border-bottom-left-radius:12px;border-bottom-right-radius:12px;">
<p style="font-size:11px;color:#9a9ab0;line-height:1.7;margin:0;">&copy; Altos Funding. All rights reserved.<br>
{_FOOTER[lg]} <a href="mailto:{support}" style="color:#7c6af7;text-decoration:none;">{support}</a></p>
</td></tr>
</table></td></tr></table>
</body></html>"""


_BLOCK_END = re.compile(r"</(p|div|h[1-6]|li|tr|table|blockquote)>|<br\s*/?>|<hr\s*/?>", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")


def html_to_text(html: str) -> str:
    """본문 HTML에서 텍스트 메일 내용을 만든다."""
    text = _BLOCK_END.sub("\n", html)
    text = unescape(_TAG.sub("", text))
    lines = [" ".join(line.split()) for line in text.splitlines()]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip() + "\n\nAltos Funding"


def build(subject_src: str, html_src: str, locale: str, variables: dict[str, Any]) -> RenderedEmail:
    content = render_html(html_src, variables)
    extra = variables.get(APPEND_HTML_VAR)
    if extra and str(extra) not in content:
        content += "\n" + str(extra)
    return RenderedEmail(
        subject=render_subject(subject_src, variables),
        html=layout(content, locale),
        text=html_to_text(content),
    )


# ---------------------------------------------------------------------------
# 기본 템플릿 (코드가 보내는 메일). 마이그레이션 20261117010000_core_email_templates.sql과 내용이 같아야 한다.
# ---------------------------------------------------------------------------

_H2 = '<h2 style="color:#1a1a2e;font-size:18px;margin:0 0 16px 0;">'
_CODE = '<div style="text-align:center;margin:24px 0;"><span style="font-size:32px;font-weight:bold;letter-spacing:8px;color:#1a1a2e;">{{ verification_code }}</span></div>'
_BOX = '<div style="background-color:#f5f4fb;border-radius:8px;padding:16px;margin:8px 0 20px 0;">'
_BUTTON = '<div style="text-align:center;margin:24px 0;"><a href="{{ reset_url }}" style="display:inline-block;background-color:#0057ff;color:#ffffff;padding:12px 28px;border-radius:8px;text-decoration:none;font-weight:bold;">'

DEFAULT_TEMPLATES: dict[str, dict[str, Any]] = {
    "email_verification_requested": {
        "name": "회원가입 인증코드",
        "description": "회원가입 화면에서 인증코드 요청 시 즉시 발송",
        "variables": ["verification_code", "expiry_minutes"],
        "locales": {
            "en": {
                "subject": "[Altos Funding] Sign-up verification code",
                "html": f"{_H2}Email Verification</h2>\n<p>Please enter the verification code below to complete your sign-up.</p>\n{_CODE}\n<p>The verification code will expire after {{{{ expiry_minutes }}}} minutes. Do not share your code with anyone.</p>\n<p>If you did not request this, please ignore this email.</p>",
            },
            "ko": {
                "subject": "[Altos Funding] 회원가입 인증코드",
                "html": f"{_H2}이메일 인증</h2>\n<p>회원가입을 완료하려면 아래 인증코드를 입력해 주세요.</p>\n{_CODE}\n<p>인증코드는 {{{{ expiry_minutes }}}}분 동안 유효합니다. 다른 사람에게 코드를 알려 주지 마세요.</p>\n<p>직접 요청하지 않으셨다면 이 메일을 무시해 주세요.</p>",
            },
        },
    },
    "withdraw_verification_code": {
        "name": "출금 신청 인증코드",
        "description": "출금 신청 마지막 단계(Security Verification)에서 Send Code 클릭 시 즉시 발송",
        "variables": ["verification_code", "expiry_minutes"],
        "locales": {
            "en": {
                "subject": "[Altos Funding] Withdrawal verification code",
                "html": f"{_H2}Email Verification</h2>\n<p>A withdrawal request was started on your account. Enter the code below to confirm the withdrawal.</p>\n{_CODE}\n<p>The verification code will expire after {{{{ expiry_minutes }}}} minutes. Do not share your code with anyone.</p>\n<p>If you did not request a withdrawal, change your password immediately and contact support.</p>",
            },
            "ko": {
                "subject": "[Altos Funding] 출금 신청 인증코드",
                "html": f"{_H2}이메일 인증</h2>\n<p>회원님의 계정에서 출금 신청이 진행 중입니다. 출금을 확정하려면 아래 인증코드를 입력해 주세요.</p>\n{_CODE}\n<p>인증코드는 {{{{ expiry_minutes }}}}분 동안 유효합니다. 다른 사람에게 코드를 알려 주지 마세요.</p>\n<p>출금을 신청하지 않으셨다면 즉시 비밀번호를 변경하고 고객센터로 문의해 주세요.</p>",
            },
        },
    },
    "partner_activation_code": {
        "name": "제휴 회원 계정 활성화 인증코드",
        "description": "제휴사 회원이 처음 로그인해 계정 활성화 코드를 요청할 때 즉시 발송",
        "variables": ["verification_code", "expiry_minutes", "member_id"],
        "locales": {
            "en": {
                "subject": "[Altos Funding] Account activation code",
                "html": f"{_H2}Activate Your Account</h2>\n<p>Enter the code below to activate your Altos Funding account for Member ID <strong>{{{{ member_id }}}}</strong>.</p>\n{_CODE}\n<p>The verification code will expire after {{{{ expiry_minutes }}}} minutes. Do not share your code with anyone.</p>\n<p>If you did not request this, please ignore this email.</p>",
            },
            "ko": {
                "subject": "[Altos Funding] 계정 활성화 인증코드",
                "html": f"{_H2}계정 활성화</h2>\n<p>Member ID <strong>{{{{ member_id }}}}</strong>의 Altos Funding 계정을 활성화하려면 아래 인증코드를 입력해 주세요.</p>\n{_CODE}\n<p>인증코드는 {{{{ expiry_minutes }}}}분 동안 유효합니다. 다른 사람에게 코드를 알려 주지 마세요.</p>\n<p>직접 요청하지 않으셨다면 이 메일을 무시해 주세요.</p>",
            },
        },
    },
    "email_change_code": {
        "name": "이메일 변경 인증코드",
        "description": "Edit Profile에서 새 이메일로 변경할 때 새 이메일로 즉시 발송",
        "variables": ["verification_code", "expiry_minutes"],
        "locales": {
            "en": {
                "subject": "[Altos Funding] Email change verification code",
                "html": f"{_H2}Email Verification</h2>\n<p>Enter the code below to use this address as your Altos Funding account email.</p>\n{_CODE}\n<p>The verification code will expire after {{{{ expiry_minutes }}}} minutes. Do not share your code with anyone.</p>\n<p>If you did not request this, please ignore this email.</p>",
            },
            "ko": {
                "subject": "[Altos Funding] 이메일 변경 인증코드",
                "html": f"{_H2}이메일 인증</h2>\n<p>이 주소를 Altos Funding 계정 이메일로 사용하려면 아래 인증코드를 입력해 주세요.</p>\n{_CODE}\n<p>인증코드는 {{{{ expiry_minutes }}}}분 동안 유효합니다. 다른 사람에게 코드를 알려 주지 마세요.</p>\n<p>직접 요청하지 않으셨다면 이 메일을 무시해 주세요.</p>",
            },
        },
    },
    "account_withdraw_code": {
        "name": "회원 탈퇴 인증코드",
        "description": "비밀번호가 없는 계정(Google 가입)이 회원 탈퇴를 진행할 때 본인 이메일로 즉시 발송",
        "variables": ["verification_code", "expiry_minutes"],
        "locales": {
            "en": {
                "subject": "[Altos Funding] Account closure verification code",
                "html": f"{_H2}Account Closure</h2>\n<p>Enter the code below to confirm closing your Altos Funding account. Once closed, the account cannot be restored.</p>\n{_CODE}\n<p>The verification code will expire after {{{{ expiry_minutes }}}} minutes. Do not share your code with anyone.</p>\n<p>If you did not request this, please change your password or contact support.</p>",
            },
            "ko": {
                "subject": "[Altos Funding] 회원 탈퇴 인증코드",
                "html": f"{_H2}회원 탈퇴 확인</h2>\n<p>Altos Funding 회원 탈퇴를 진행하려면 아래 인증코드를 입력해 주세요. 탈퇴한 계정은 되돌릴 수 없습니다.</p>\n{_CODE}\n<p>인증코드는 {{{{ expiry_minutes }}}}분 동안 유효합니다. 다른 사람에게 코드를 알려 주지 마세요.</p>\n<p>직접 요청하지 않으셨다면 고객센터로 문의해 주세요.</p>",
            },
        },
    },
    "password_reset": {
        "name": "비밀번호 재설정",
        "description": "비밀번호 찾기에서 재설정 링크 요청 시 즉시 발송",
        "variables": ["reset_url", "expiry_minutes"],
        "locales": {
            "en": {
                "subject": "[Altos Funding] Reset your password",
                "html": f'{_H2}Password Reset</h2>\n<p>Click the button below to set a new password.</p>\n{_BUTTON}Reset Password</a></div>\n<p style="word-break:break-all;font-size:12px;color:#888888;">{{{{ reset_url }}}}</p>\n<p>This link expires in {{{{ expiry_minutes }}}} minutes. If you did not request this, please ignore this email.</p>',
            },
            "ko": {
                "subject": "[Altos Funding] 비밀번호 재설정 안내",
                "html": f'{_H2}비밀번호 재설정</h2>\n<p>아래 버튼을 눌러 새 비밀번호를 설정해 주세요.</p>\n{_BUTTON}비밀번호 재설정</a></div>\n<p style="word-break:break-all;font-size:12px;color:#888888;">{{{{ reset_url }}}}</p>\n<p>링크는 {{{{ expiry_minutes }}}}분 동안 유효합니다. 직접 요청하지 않으셨다면 이 메일을 무시해 주세요.</p>',
            },
        },
    },
    "contact_received": {
        "name": "문의 접수 안내",
        "description": "문의하기(Contact Us) 접수 직후 문의자에게 발송",
        "variables": ["name", "inquiry_subject", "contact_id"],
        "locales": {
            "en": {
                "subject": "[Altos Funding] We received your inquiry (#{{ contact_id }})",
                "html": "<p>Dear {{ name }},</p>\n<p>Your inquiry has been received. Our team will review it and reply by email.</p>\n<p><strong>Subject:</strong> {{ inquiry_subject }} (#{{ contact_id }})</p>",
            },
            "ko": {
                "subject": "[Altos Funding] 문의가 접수되었습니다 (#{{ contact_id }})",
                "html": "<p>{{ name }}님, 안녕하세요.</p>\n<p>문의가 정상적으로 접수되었습니다. 담당자가 확인 후 이메일로 답변드리겠습니다.</p>\n<p><strong>문의 제목:</strong> {{ inquiry_subject }} (#{{ contact_id }})</p>",
            },
        },
    },
    "contact_replied": {
        "name": "문의 답변 안내",
        "description": "백오피스에서 문의 답변 등록 시 문의자에게 발송",
        "variables": ["name", "inquiry_subject", "inquiry", "reply", "contact_id"],
        "locales": {
            "en": {
                "subject": "[Altos Funding] Reply to your inquiry (#{{ contact_id }})",
                "html": f"<p>Dear {{{{ name }}}},</p>\n<p>Here is our reply to your inquiry.</p>\n<p><strong>Your inquiry:</strong> {{{{ inquiry_subject }}}} (#{{{{ contact_id }}}})</p>\n{_BOX}{{{{ inquiry|nl2br }}}}</div>\n<p><strong>Our reply</strong></p>\n{_BOX}{{{{ reply|nl2br }}}}</div>",
            },
            "ko": {
                "subject": "[Altos Funding] 문의에 대한 답변입니다 (#{{ contact_id }})",
                "html": f"<p>{{{{ name }}}}님, 안녕하세요.</p>\n<p>보내 주신 문의에 답변드립니다.</p>\n<p><strong>문의 내용:</strong> {{{{ inquiry_subject }}}} (#{{{{ contact_id }}}})</p>\n{_BOX}{{{{ inquiry|nl2br }}}}</div>\n<p><strong>답변</strong></p>\n{_BOX}{{{{ reply|nl2br }}}}</div>",
            },
        },
    },
}

# 관리자 알림: Worker MT4 연결 확인 (app.services.mt4_monitor, MT4_ALERT_EMAILS로 한국어 발송)
_ROW = '<tr><td style="background:#f5f4fb;font-weight:600;width:32%;padding:8px 12px;border:1px solid #e8e6f0;">{label}</td><td style="padding:8px 12px;border:1px solid #e8e6f0;word-break:break-word;">{value}</td></tr>'
_TABLE = '<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:16px 0;font-size:13px;">'


def _rows(*pairs: tuple[str, str]) -> str:
    return _TABLE + "".join(_ROW.format(label=label, value=value) for label, value in pairs) + "</table>"


_ALERT_H2 = '<h2 style="color:#d92d20;font-size:18px;margin:0 0 16px 0;">'
_OK_H2 = '<h2 style="color:#039855;font-size:18px;margin:0 0 16px 0;">'

DEFAULT_TEMPLATES.update(
    {
        "mt4_connection_failed": {
            "name": "MT4 연결 실패 (관리자 알림)",
            "description": "Worker의 MT4 연결 확인이 실패하면 바로 발송, 장애가 이어지면 정해진 간격마다 다시 발송 (MT4_ALERT_EMAILS)",
            "variables": [
                "server", "base_url", "environment", "status_text", "failed_at", "checked_at", "duration",
                "error_message", "repeat_minutes",
            ],
            "locales": {
                "en": {
                    "subject": "[Altos Funding][Alert] MT4 connection failed: {{ server }} ({{ status_text }})",
                    "html": _ALERT_H2 + "MT4 Connection Failed</h2>\n<p>The worker could not reach the MT4 broker API. Account issuing, trade collection and rule checks on this server may be affected.</p>\n"
                    + _rows(
                        ("Server", "{{ server }}"), ("API URL", "{{ base_url }}"), ("Environment", "{{ environment }}"),
                        ("Failed since", "{{ failed_at }}"), ("Last check", "{{ checked_at }}"), ("Duration", "{{ duration }}"),
                        ("Error", "{{ error_message }}"),
                    )
                    + "\n<p>While the outage continues, this alert is sent again every {{ repeat_minutes }} minutes. A recovery email is sent when the connection is restored.</p>",
                },
                "ko": {
                    "subject": "[Altos Funding][장애] MT4 연결 실패: {{ server }} ({{ status_text }})",
                    "html": _ALERT_H2 + "MT4 연결 실패</h2>\n<p>Worker가 MT4 브로커 API에 연결하지 못했습니다. 이 서버의 계좌 발급·거래 수집·룰 감시가 멈출 수 있습니다.</p>\n"
                    + _rows(
                        ("서버", "{{ server }}"), ("API 주소", "{{ base_url }}"), ("환경", "{{ environment }}"),
                        ("장애 시작", "{{ failed_at }}"), ("마지막 확인", "{{ checked_at }}"), ("지속 시간", "{{ duration }}"),
                        ("오류 내용", "{{ error_message }}"),
                    )
                    + "\n<p>장애가 이어지는 동안 {{ repeat_minutes }}분마다 이 메일을 다시 보내고, 연결이 복구되면 복구 메일을 보냅니다.</p>",
                },
            },
        },
        "mt4_connection_recovered": {
            "name": "MT4 연결 복구 (관리자 알림)",
            "description": "MT4 연결 실패 뒤 Worker의 연결 확인이 다시 성공하면 한 번 발송 (MT4_ALERT_EMAILS)",
            "variables": ["server", "base_url", "environment", "failed_at", "recovered_at", "duration", "last_error"],
            "locales": {
                "en": {
                    "subject": "[Altos Funding][Recovered] MT4 connection restored: {{ server }} (down {{ duration }})",
                    "html": _OK_H2 + "MT4 Connection Restored</h2>\n<p>The worker can reach the MT4 broker API again.</p>\n"
                    + _rows(
                        ("Server", "{{ server }}"), ("API URL", "{{ base_url }}"), ("Environment", "{{ environment }}"),
                        ("Failed since", "{{ failed_at }}"), ("Recovered at", "{{ recovered_at }}"), ("Downtime", "{{ duration }}"),
                        ("Last error", "{{ last_error }}"),
                    ),
                },
                "ko": {
                    "subject": "[Altos Funding][복구] MT4 연결 복구: {{ server }} (장애 {{ duration }})",
                    "html": _OK_H2 + "MT4 연결 복구</h2>\n<p>Worker가 MT4 브로커 API에 다시 연결되었습니다.</p>\n"
                    + _rows(
                        ("서버", "{{ server }}"), ("API 주소", "{{ base_url }}"), ("환경", "{{ environment }}"),
                        ("장애 시작", "{{ failed_at }}"), ("복구 시각", "{{ recovered_at }}"), ("장애 시간", "{{ duration }}"),
                        ("마지막 오류", "{{ last_error }}"),
                    ),
                },
            },
        },
        # Worker 운영 경고 (2026-12-17 사용자 결정): 펀디드 평가금액 감시 공백·챌린지 거래 수집 지연 등
        "worker_ops_alert": {
            "name": "Worker 운영 경고 (관리자 알림)",
            "description": "Worker가 감시·수집 문제를 발견하면 발송 (펀디드 평가금액 일괄 조회 연속 실패, 챌린지 거래 수집 지연 등, MT4_ALERT_EMAILS)",
            "variables": ["title", "detail", "environment", "occurred_at"],
            "locales": {
                "en": {
                    "subject": "[Altos Funding][Alert] {{ title }}",
                    "html": _ALERT_H2 + "{{ title }}</h2>\n"
                    + _rows(("Environment", "{{ environment }}"), ("Time", "{{ occurred_at }}"))
                    + '\n<p style="white-space:pre-line;">{{ detail }}</p>',
                },
                "ko": {
                    "subject": "[Altos Funding][경고] {{ title }}",
                    "html": _ALERT_H2 + "{{ title }}</h2>\n"
                    + _rows(("환경", "{{ environment }}"), ("발생 시각", "{{ occurred_at }}"))
                    + '\n<p style="white-space:pre-line;">{{ detail }}</p>',
                },
            },
        },
    }
)

# 양방향 거래 검토 (2026-12-04 사용자 결정, 4단계): 소명 요청·위반 확정 안내. 관리자가 적은 판단 사유는 내부용이라 넣지 않는다.
DEFAULT_TEMPLATES.update(
    {
        "hedge_info_request": {
            "name": "양방향 거래 소명 요청",
            "description": "양방향 거래 검토 중인 챌린지 계좌에 관리자가 소명을 요청하면 발송 (답변은 1:1 문의)",
            "variables": ["user_name", "challenge_name", "mt4_login", "message"],
            "locales": {
                "en": {
                    "subject": "[Altos Funding] Request for clarification on your challenge result (MT4 {{ mt4_login }})",
                    "html": _H2 + "Request for Clarification</h2>\n<p>Dear {{ user_name }},</p>\n"
                    "<p>While reviewing the result of the challenge account below, we found trades that were opened in the opposite direction at almost the same time as trades in another challenge account. "
                    "The result is being reviewed, and the pass result and funded account issuance are on hold until the review is complete.</p>\n"
                    + _rows(("Challenge", "{{ challenge_name }}"), ("MT4 Login Account", "{{ mt4_login }}"))
                    + "\n<p><strong>What we would like you to explain</strong></p>\n" + _BOX + "{{ message|nl2br }}</div>\n"
                    "<p>Please reply through <strong>1:1 Inquiry</strong> on our website. We will let you know the result after reviewing your reply.</p>",
                },
                "ko": {
                    "subject": "[Altos Funding] 챌린지 결과 확인을 위한 소명 요청 (MT4 {{ mt4_login }})",
                    "html": _H2 + "소명 요청 안내</h2>\n<p>{{ user_name }}님, 안녕하세요.</p>\n"
                    "<p>아래 챌린지 계좌의 결과를 확인하는 중에, 다른 챌린지 계좌와 거의 같은 시각에 반대 방향으로 진입한 거래가 확인되었습니다. "
                    "현재 결과 확인이 진행 중이며, 확인이 끝날 때까지 합격 처리와 펀디드 계좌 발급이 보류됩니다.</p>\n"
                    + _rows(("챌린지", "{{ challenge_name }}"), ("MT4 계좌", "{{ mt4_login }}"))
                    + "\n<p><strong>요청 내용</strong></p>\n" + _BOX + "{{ message|nl2br }}</div>\n"
                    "<p>웹사이트의 <strong>1:1 문의</strong>로 답변해 주세요. 답변 내용을 확인한 뒤 결과를 안내해 드립니다.</p>",
                },
            },
        },
        "hedge_violation_confirmed": {
            "name": "양방향 거래 위반 확정 (챌린지 불합격)",
            "description": "양방향 거래 검토에서 관리자가 위반 확정하면 발송 (불합격, 환불 없음, 이의는 1:1 문의)",
            "variables": ["user_name", "challenge_name", "mt4_login", "start_date", "end_date"],
            "locales": {
                "en": {
                    "subject": "[Altos Funding] Challenge result notification (MT4 {{ mt4_login }})",
                    "html": _H2 + "Challenge Result Notification</h2>\n<p>Dear {{ user_name }},</p>\n"
                    "<p>After review, the trades in the challenge account below were found to violate the rule in our Terms of Service that prohibits opposite-direction (hedging) trades between accounts. "
                    "The challenge result has therefore been processed as Fail.</p>\n"
                    + _rows(
                        ("Challenge", "{{ challenge_name }}"), ("MT4 Login Account", "{{ mt4_login }}"),
                        ("Period", "{{ start_date }} – {{ end_date }} (GMT)"), ("Result", "Fail (cross-account hedging rule violation)"),
                    )
                    + "\n<p>As this result is due to a rule violation, the challenge fee is not refundable.</p>\n"
                    "<p>If you have any objection, please contact us through <strong>1:1 Inquiry</strong> on our website.</p>",
                },
                "ko": {
                    "subject": "[Altos Funding] 챌린지 결과 안내 (MT4 {{ mt4_login }})",
                    "html": _H2 + "챌린지 결과 안내</h2>\n<p>{{ user_name }}님, 안녕하세요.</p>\n"
                    "<p>확인 결과, 아래 챌린지 계좌의 거래가 이용약관의 계좌 간 양방향(반대 방향) 거래 금지 규정을 위반한 것으로 확인되어 챌린지 결과가 불합격 처리되었습니다.</p>\n"
                    + _rows(
                        ("챌린지", "{{ challenge_name }}"), ("MT4 계좌", "{{ mt4_login }}"),
                        ("기간", "{{ start_date }} – {{ end_date }} (GMT)"), ("결과", "불합격 (계좌 간 양방향 거래 규정 위반)"),
                    )
                    + "\n<p>규정 위반에 따른 불합격이므로 참가비는 환불되지 않습니다.</p>\n"
                    "<p>이의가 있으시면 웹사이트의 <strong>1:1 문의</strong>로 연락해 주세요.</p>",
                },
            },
        },
    }
)

# 원화(KRW) 입금 승인·거절 (2026-12-05 4단계). 금액이 다르거나 기한이 지나 다시 계산한 경우도 실제 적립 값으로 안내한다.
DEFAULT_TEMPLATES.update(
    {
        "krw_deposit_confirmed": {
            "name": "원화 입금 승인",
            "description": "관리자가 원화(KRW) 입금을 확인·승인해 USDT를 충전했을 때",
            "variables": ["user_name", "request_no", "received_krw", "rate", "fee", "amount", "processed_at"],
            "locales": {
                "en": {
                    "subject": "[Altos Funding] Your KRW deposit is complete ({{ amount }} USDT)",
                    "html": _H2 + "KRW Deposit Successful</h2>\n<p>Dear {{ user_name }},</p>\n"
                    "<p>We have confirmed your KRW transfer and credited USDT to your wallet.</p>\n"
                    + _rows(
                        ("Request No", "{{ request_no }}"), ("KRW Received", "₩{{ received_krw }}"),
                        ("Exchange Rate", "1 USDT = ₩{{ rate }}"), ("Fee", "{{ fee }} USDT"),
                        ("Credited Amount", "{{ amount }} USDT"), ("Date", "{{ processed_at }}"),
                    )
                    + "\n<p>If the amount received was different from the amount shown, or the transfer arrived after the deadline, "
                    "the USDT was recalculated from the amount received and the exchange rate at the time we checked it.</p>\n"
                    "<p>You can check your deposit history in My Profile &gt; My Asset.</p>",
                },
                "ko": {
                    "subject": "[Altos Funding] 원화 입금 {{ amount }} USDT 충전이 완료되었습니다",
                    "html": _H2 + "원화 입금 완료</h2>\n<p>{{ user_name }}님, 안녕하세요.</p>\n"
                    "<p>보내 주신 원화 입금이 확인되어 USDT가 충전되었습니다.</p>\n"
                    + _rows(
                        ("신청 번호", "{{ request_no }}"), ("받은 금액", "{{ received_krw }}원"),
                        ("적용 환율", "1 USDT = {{ rate }}원"), ("수수료", "{{ fee }} USDT"),
                        ("충전 금액", "{{ amount }} USDT"), ("처리 일시", "{{ processed_at }}"),
                    )
                    + "\n<p>안내한 금액과 다르게 입금되었거나 송금 기한이 지나 입금된 경우, 실제 받은 금액과 확인 시점 환율로 다시 계산해 충전했습니다.</p>\n"
                    "<p>입금 내역은 My Profile &gt; My Asset에서 확인할 수 있습니다.</p>",
                },
            },
        },
        "krw_deposit_rejected": {
            "name": "원화 입금 거절",
            "description": "관리자가 원화(KRW) 입금 신청을 거절했을 때",
            "variables": ["user_name", "request_no", "amount", "krw_amount", "processed_at", "reason"],
            "locales": {
                "en": {
                    "subject": "[Altos Funding] Your KRW deposit request was rejected",
                    "html": _H2 + "KRW Deposit Rejected</h2>\n<p>Dear {{ user_name }},</p>\n"
                    "<p>Your KRW deposit request has been rejected.</p>\n"
                    + _rows(
                        ("Request No", "{{ request_no }}"), ("Requested Amount", "{{ amount }} USDT"),
                        ("Amount to Send", "₩{{ krw_amount }}"), ("Date", "{{ processed_at }}"),
                        ("Rejected Reason", "{{ reason }}"),
                    )
                    + "\n<p>If you have already sent the money, please contact us through <strong>1:1 Inquiry</strong> on our website.</p>",
                },
                "ko": {
                    "subject": "[Altos Funding] 원화 입금 신청이 거절되었습니다",
                    "html": _H2 + "원화 입금 거절</h2>\n<p>{{ user_name }}님, 안녕하세요.</p>\n"
                    "<p>원화 입금 신청이 거절되었습니다.</p>\n"
                    + _rows(
                        ("신청 번호", "{{ request_no }}"), ("신청 금액", "{{ amount }} USDT"),
                        ("입금 안내 금액", "{{ krw_amount }}원"), ("처리 일시", "{{ processed_at }}"),
                        ("거절 사유", "{{ reason }}"),
                    )
                    + "\n<p>이미 송금하셨다면 웹사이트의 <strong>1:1 문의</strong>로 연락해 주세요.</p>",
                },
            },
        },
    }
)

# 원화(KRW) 출금 승인(송금 완료)·반려 (2026-12-05 4단계). 계좌번호는 끝 4자리만 보여 준다.
DEFAULT_TEMPLATES.update(
    {
        "krw_withdrawal_confirmed": {
            "name": "원화 출금 완료",
            "description": "관리자가 회원 계좌로 원화(KRW)를 송금하고 출금을 승인했을 때",
            "variables": [
                "user_name", "request_no", "amount", "rate", "fee_krw", "payout_krw",
                "bank_name", "account_number", "account_holder", "sent_at",
            ],
            "locales": {
                "en": {
                    "subject": "[Altos Funding] Your KRW withdrawal has been sent (₩{{ payout_krw }})",
                    "html": _H2 + "KRW Withdrawal Completed</h2>\n<p>Dear {{ user_name }},</p>\n"
                    "<p>We have sent KRW to your bank account for your withdrawal request.</p>\n"
                    + _rows(
                        ("Request No", "{{ request_no }}"), ("Withdrawal Amount", "{{ amount }} USDT"),
                        ("Exchange Rate", "1 USDT = ₩{{ rate }}"), ("Fee", "₩{{ fee_krw }}"),
                        ("Amount Sent", "₩{{ payout_krw }}"),
                        ("Bank Account", "{{ bank_name }} {{ account_number }} ({{ account_holder }})"),
                        ("Sent At", "{{ sent_at }}"),
                    )
                    + "\n<p>Depending on your bank, it may take a little while to appear in your account.</p>\n"
                    "<p>You can check your withdrawal history in My Profile &gt; My Asset.</p>",
                },
                "ko": {
                    "subject": "[Altos Funding] 원화 출금 {{ payout_krw }}원 송금이 완료되었습니다",
                    "html": _H2 + "원화 출금 완료</h2>\n<p>{{ user_name }}님, 안녕하세요.</p>\n"
                    "<p>신청하신 원화 출금을 회원님의 계좌로 송금했습니다.</p>\n"
                    + _rows(
                        ("신청 번호", "{{ request_no }}"), ("출금 금액", "{{ amount }} USDT"),
                        ("적용 환율", "1 USDT = {{ rate }}원"), ("수수료", "{{ fee_krw }}원"),
                        ("송금 금액", "{{ payout_krw }}원"),
                        ("받는 계좌", "{{ bank_name }} {{ account_number }} ({{ account_holder }})"),
                        ("송금 일시", "{{ sent_at }}"),
                    )
                    + "\n<p>은행에 따라 계좌에 표시되기까지 시간이 조금 걸릴 수 있습니다.</p>\n"
                    "<p>출금 내역은 My Profile &gt; My Asset에서 확인할 수 있습니다.</p>",
                },
            },
        },
        "krw_withdrawal_rejected": {
            "name": "원화 출금 반려",
            "description": "관리자가 원화(KRW) 출금 신청을 반려해 USDT를 지갑으로 되돌렸을 때",
            "variables": ["user_name", "request_no", "amount", "payout_krw", "processed_at", "reason"],
            "locales": {
                "en": {
                    "subject": "[Altos Funding] Your KRW withdrawal request was rejected",
                    "html": _H2 + "KRW Withdrawal Rejected</h2>\n<p>Dear {{ user_name }},</p>\n"
                    "<p>Your KRW withdrawal request has been rejected, and the USDT has been returned to your wallet.</p>\n"
                    + _rows(
                        ("Request No", "{{ request_no }}"), ("Returned Amount", "{{ amount }} USDT"),
                        ("KRW Requested", "₩{{ payout_krw }}"), ("Date", "{{ processed_at }}"),
                        ("Rejected Reason", "{{ reason }}"),
                    )
                    + "\n<p>Please check your bank account details (only an account in your own name can be used) and request again. "
                    "If you have any questions, please contact us through <strong>1:1 Inquiry</strong> on our website.</p>",
                },
                "ko": {
                    "subject": "[Altos Funding] 원화 출금 신청이 반려되었습니다",
                    "html": _H2 + "원화 출금 반려</h2>\n<p>{{ user_name }}님, 안녕하세요.</p>\n"
                    "<p>원화 출금 신청이 반려되어 출금 금액(USDT)을 지갑으로 되돌려 드렸습니다.</p>\n"
                    + _rows(
                        ("신청 번호", "{{ request_no }}"), ("되돌린 금액", "{{ amount }} USDT"),
                        ("받을 예정이던 금액", "{{ payout_krw }}원"), ("처리 일시", "{{ processed_at }}"),
                        ("반려 사유", "{{ reason }}"),
                    )
                    + "\n<p>받는 계좌 정보(본인 명의 계좌만 가능)를 확인한 뒤 다시 신청해 주세요. "
                    "궁금한 점은 웹사이트의 <strong>1:1 문의</strong>로 연락해 주세요.</p>",
                },
            },
        },
    }
)

# 펀디드 출금 양방 거래 점검 (2026-12-14 사용자 결정): 소명 요청 (답은 1:1 문의). 관리자 판단 사유는 넣지 않는다.
DEFAULT_TEMPLATES.update(
    {
        "payout_hedge_info_request": {
            "name": "펀디드 출금 양방 거래 소명 요청",
            "description": "펀디드 수익 출금 신청의 양방 거래 점검에서 관리자가 소명을 요청하면 발송 (답변은 1:1 문의)",
            "variables": ["user_name", "mt4_login", "payout_id", "message"],
            "locales": {
                "en": {
                    "subject": "[Altos Funding] Request for clarification on your payout request (MT4 {{ mt4_login }})",
                    "html": _H2 + "Request for Clarification</h2>\n<p>Dear {{ user_name }},</p>\n"
                    "<p>While reviewing the payout request for the funded account below, we found trades that were opened in the opposite direction at almost the same time as trades in another funded account. "
                    "The payout request is on hold until the review is complete.</p>\n"
                    + _rows(("MT4 Login Account", "{{ mt4_login }}"), ("Payout Request No.", "{{ payout_id }}"))
                    + "\n<p><strong>What we would like you to explain</strong></p>\n" + _BOX + "{{ message|nl2br }}</div>\n"
                    "<p>Please reply through <strong>1:1 Inquiry</strong> on our website. We will let you know the result after reviewing your reply.</p>",
                },
                "ko": {
                    "subject": "[Altos Funding] 펀디드 출금 신청 확인을 위한 소명 요청 (MT4 {{ mt4_login }})",
                    "html": _H2 + "소명 요청 안내</h2>\n<p>{{ user_name }}님, 안녕하세요.</p>\n"
                    "<p>아래 펀디드 계좌의 수익 출금 신청을 확인하는 중에, 다른 펀디드 계좌와 거의 같은 시각에 반대 방향으로 진입한 거래가 확인되었습니다. "
                    "확인이 끝날 때까지 출금 처리가 보류됩니다.</p>\n"
                    + _rows(("MT4 계좌", "{{ mt4_login }}"), ("출금 신청 번호", "{{ payout_id }}"))
                    + "\n<p><strong>요청 내용</strong></p>\n" + _BOX + "{{ message|nl2br }}</div>\n"
                    "<p>웹사이트의 <strong>1:1 문의</strong>로 답변해 주세요. 답변 내용을 확인한 뒤 결과를 안내해 드립니다.</p>",
                },
            },
        },
    }
)

DEFAULT_TEMPLATES.update(
    {
        "challenge_order_refunded": {
            "name": "챌린지 계좌 발급 실패·환불 안내",
            "description": "챌린지 티켓 구매 후 MT4 계좌를 끝내 발급하지 못해 결제 금액을 지갑으로 환불했을 때 (주문의 발급이 모두 끝난 뒤)",
            "variables": ["user_name", "challenge_name", "quantity", "amount"],
            "locales": {
                "en": {
                    "subject": "[Altos Funding] Challenge account could not be issued - refunded",
                    "html": _H2 + "Challenge Account Not Issued</h2>\n<p>Dear {{ user_name }},</p>\n"
                    "<p>We were unable to issue the challenge account you purchased due to a problem while creating it. "
                    "The payment has been refunded to your wallet.</p>\n"
                    + _rows(
                        ("Challenge Type", "{{ challenge_name }}"),
                        ("Refunded Quantity", "{{ quantity }}"),
                        ("Refunded Amount", "{{ amount }} USDT"),
                    )
                    + "\n<p>We apologize for the inconvenience. You can purchase the challenge again, "
                    "or contact us through <strong>1:1 Inquiry</strong> on our website if you have any questions.</p>",
                },
                "ko": {
                    "subject": "[Altos Funding] 챌린지 계좌 발급 실패 및 환불 안내",
                    "html": _H2 + "챌린지 계좌 발급 실패 안내</h2>\n<p>{{ user_name }}님, 안녕하세요.</p>\n"
                    "<p>구매하신 챌린지 계좌를 만드는 중 문제가 생겨 계좌를 발급하지 못했습니다. "
                    "결제하신 금액은 지갑으로 환불되었습니다.</p>\n"
                    + _rows(
                        ("챌린지 유형", "{{ challenge_name }}"),
                        ("환불 수량", "{{ quantity }}"),
                        ("환불 금액", "{{ amount }} USDT"),
                    )
                    + "\n<p>불편을 드려 죄송합니다. 다시 구매하시거나, 궁금한 점은 웹사이트의 <strong>1:1 문의</strong>로 남겨 주세요.</p>",
                },
            },
        },
        "challenge_order_cancelled": {
            "name": "챌린지 주문 취소·환불 안내",
            "description": "관리자가 대회 시작 전 챌린지 주문(전체 또는 일부 계좌)을 취소하고 결제 금액을 지갑으로 환불했을 때",
            "variables": ["user_name", "order_id", "challenge_name", "quantity", "mt4_logins", "amount"],
            "locales": {
                "en": {
                    "subject": "[Altos Funding] Your challenge order has been cancelled and refunded",
                    "html": _H2 + "Challenge Order Cancelled</h2>\n<p>Dear {{ user_name }},</p>\n"
                    "<p>Your challenge order has been cancelled and the payment has been refunded to your wallet. "
                    "The cancelled account(s) can no longer be used.</p>\n"
                    + _rows(
                        ("Order Number", "{{ order_id }}"),
                        ("Challenge", "{{ challenge_name }}"),
                        ("Cancelled Quantity", "{{ quantity }}"),
                        ("MT4 Login Account", "{{ mt4_logins }}"),
                        ("Refunded Amount", "{{ amount }} USDT"),
                    )
                    + "\n<p>If you have any questions, please contact us through <strong>1:1 Inquiry</strong> on our website.</p>",
                },
                "ko": {
                    "subject": "[Altos Funding] 챌린지 주문 취소 및 환불 안내",
                    "html": _H2 + "챌린지 주문 취소 안내</h2>\n<p>{{ user_name }}님, 안녕하세요.</p>\n"
                    "<p>챌린지 주문이 취소되어 결제하신 금액이 지갑으로 환불되었습니다. "
                    "취소된 계좌는 더 이상 사용할 수 없습니다.</p>\n"
                    + _rows(
                        ("주문번호", "{{ order_id }}"),
                        ("챌린지", "{{ challenge_name }}"),
                        ("취소 수량", "{{ quantity }}"),
                        ("MT4 계좌", "{{ mt4_logins }}"),
                        ("환불 금액", "{{ amount }} USDT"),
                    )
                    + "\n<p>궁금한 점은 웹사이트의 <strong>1:1 문의</strong>로 남겨 주세요.</p>",
                },
            },
        },
    }
)

# 기존 서버에서 옮겨 온 템플릿(입출금·챌린지·KYC 등). 각 기능을 Core로 옮길 때 연결한다.
DEFAULT_TEMPLATES.update(LEGACY_TEMPLATES)

# 인증코드 목적 → 템플릿
VERIFICATION_TEMPLATE_IDS = {
    "SIGNUP": "email_verification_requested",
    "WITHDRAW_REQUEST": "withdraw_verification_code",
    "PARTNER_ACTIVATION": "partner_activation_code",
    "EMAIL_CHANGE": "email_change_code",
    "ACCOUNT_WITHDRAW": "account_withdraw_code",
}

# 코드가 꼭 보내야 하는 메일(인증·보안). 템플릿을 꺼 두어도 기본값으로 보낸다.
REQUIRED_TEMPLATE_IDS = frozenset(
    {
        "email_verification_requested",
        "withdraw_verification_code",
        "password_reset",
        "partner_activation_code",
        "email_change_code",
        "account_withdraw_code",
    }
)


def render_default(template_id: str, locale: str, variables: dict[str, Any]) -> RenderedEmail:
    locales = DEFAULT_TEMPLATES[template_id]["locales"]
    body = locales.get(lang(locale)) or locales[DEFAULT_LOCALE]
    return build(body["subject"], body["html"], lang(locale), variables)
