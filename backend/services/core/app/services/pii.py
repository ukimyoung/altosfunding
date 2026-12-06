"""회원 개인정보 가림 (RBAC 4단계, 권한 member_pii.view).

권한이 없는 관리자에게는 회원 목록·상세의 이메일·전화번호·주소·우편번호를 가려서 보낸다.
예: hong.gildong@gmail.com → ho***@gmail.com, +82-10-1234-5678 → +82-10-****-**78
입출금 승인 화면의 지갑 주소·은행 계좌는 송금에 필요하므로 가리지 않는다 (입출금 승인 권한으로 보호).
"""

import re

from app.permissions import P
from app.schemas.auth import UserOut
from app.services.rbac import AdminGrant

PII_FIELDS = ("phone", "address_line1", "address_line2", "zip_code")


def can_view(grant: AdminGrant) -> bool:
    return P.MEMBER_PII_VIEW.value in grant.permissions


def mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return email
    local, domain = email.split("@", 1)
    return f"{local[:2]}***@{domain}"


def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return phone
    digits = [i for i, ch in enumerate(phone) if ch.isdigit()]
    if len(digits) <= 4:
        return re.sub(r"\d", "*", phone)
    # 앞 국가·지역 번호(앞 4자리)와 끝 2자리만 남긴다
    keep = set(digits[:4]) | set(digits[-2:])
    return "".join(ch if (not ch.isdigit() or i in keep) else "*" for i, ch in enumerate(phone))


def mask_text(value: str | None) -> str | None:
    if not value:
        return value
    return value[:2] + "*" * min(max(len(value) - 2, 3), 12)


def mask_user(out: UserOut) -> UserOut:
    return out.model_copy(update={
        "email": mask_email(out.email),
        "phone": mask_phone(out.phone),
        "address_line1": mask_text(out.address_line1),
        "address_line2": mask_text(out.address_line2),
        "zip_code": mask_text(out.zip_code),
        "pii_masked": True,
    })


def apply(grant: AdminGrant, out: UserOut) -> UserOut:
    return out if can_view(grant) else mask_user(out)


def strip_update(grant: AdminGrant, data: dict) -> dict:
    """가린 값을 보고 저장하면 원래 값이 지워지므로, 권한이 없으면 개인정보 칸은 바꾸지 않는다."""
    if can_view(grant):
        return data
    return {k: v for k, v in data.items() if k not in PII_FIELDS}
