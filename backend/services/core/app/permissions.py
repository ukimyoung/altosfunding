"""백오피스 관리자 권한 키 목록 (RBAC, 2026-12-06 사용자 결정).

권한 하나 = '리소스.액션'. 이 파일이 권한 키의 유일한 원본이다.
- 마이그레이션(core.admin_permissions)에 같은 목록이 들어 있어야 한다 (tests/test_rbac.py가 비교).
- 관리자 API는 모두 이 목록의 키 하나를 require_perm으로 가져야 한다 (tests/test_rbac.py가 검사).
- 백오피스는 GET /admin/me/permissions로 받은 키로 메뉴·버튼을 보이거나 숨긴다.

액션 7가지: view(조회) · create(등록) · update(수정) · delete(삭제) · approve(승인·반려) ·
execute(되돌리기 어려운 운영 조작) · export(다운로드).
"""

from dataclasses import dataclass
from enum import StrEnum


class P(StrEnum):
    DASHBOARD_VIEW = "dashboard.view"

    # 챌린지 관리
    PRODUCT_VIEW = "product.view"
    PRODUCT_CREATE = "product.create"
    PRODUCT_UPDATE = "product.update"
    RULESET_VIEW = "ruleset.view"
    RULESET_CREATE = "ruleset.create"
    RULESET_UPDATE = "ruleset.update"

    # 대회
    COMPETITION_VIEW = "competition.view"
    COMPETITION_CREATE = "competition.create"
    COMPETITION_EXECUTE = "competition.execute"
    SCHEDULE_VIEW = "schedule.view"
    SCHEDULE_CREATE = "schedule.create"
    SCHEDULE_UPDATE = "schedule.update"
    SCHEDULE_DELETE = "schedule.delete"
    SCHEDULE_EXECUTE = "schedule.execute"
    HEDGE_REVIEW_VIEW = "hedge_review.view"
    HEDGE_REVIEW_UPDATE = "hedge_review.update"
    HEDGE_REVIEW_APPROVE = "hedge_review.approve"

    # 트레이더 관리
    MEMBER_VIEW = "member.view"
    MEMBER_CREATE = "member.create"
    MEMBER_UPDATE = "member.update"
    MEMBER_EXECUTE = "member.execute"
    MEMBER_EXPORT = "member.export"
    MEMBER_PII_VIEW = "member_pii.view"
    PARTNER_MEMBER_VIEW = "partner_member.view"
    PARTNER_MEMBER_CREATE = "partner_member.create"
    PARTNER_MEMBER_EXECUTE = "partner_member.execute"
    TRADING_ACCOUNT_VIEW = "trading_account.view"
    TRADING_ACCOUNT_EXECUTE = "trading_account.execute"
    VIOLATION_VIEW = "violation.view"

    # 재무/정산
    REVENUE_VIEW = "revenue.view"
    REVENUE_EXPORT = "revenue.export"
    ORDER_VIEW = "order.view"
    ORDER_EXECUTE = "order.execute"  # 대회 시작 전 주문 취소(환불)
    ORDER_EXPORT = "order.export"
    WALLET_TX_VIEW = "wallet_tx.view"
    WALLET_TX_APPROVE = "wallet_tx.approve"
    WALLET_TX_EXPORT = "wallet_tx.export"
    PAYOUT_VIEW = "payout.view"
    PAYOUT_APPROVE = "payout.approve"
    IB_PARTNER_VIEW = "ib_partner.view"
    IB_PARTNER_CREATE = "ib_partner.create"
    IB_PARTNER_UPDATE = "ib_partner.update"
    IB_NETWORK_VIEW = "ib_network.view"
    IB_NETWORK_UPDATE = "ib_network.update"
    IB_COMMISSION_VIEW = "ib_commission.view"
    IB_COMMISSION_EXPORT = "ib_commission.export"
    IB_RATE_VIEW = "ib_rate.view"
    IB_RATE_UPDATE = "ib_rate.update"

    # 제휴 프로그램(파트너): 제휴사별 메뉴 (2026-12-07 사용자 결정)
    PARTNER_10POWER_NETWORK_VIEW = "partner_10power_network.view"
    PARTNER_10POWER_NETWORK_UPDATE = "partner_10power_network.update"
    PARTNER_XNSOFT_NETWORK_VIEW = "partner_xnsoft_network.view"
    PARTNER_XNSOFT_NETWORK_UPDATE = "partner_xnsoft_network.update"
    PARTNER_10POWER_IB_VIEW = "partner_10power_ib.view"
    PARTNER_10POWER_IB_CREATE = "partner_10power_ib.create"
    PARTNER_10POWER_IB_UPDATE = "partner_10power_ib.update"
    PARTNER_XNSOFT_IB_VIEW = "partner_xnsoft_ib.view"
    PARTNER_XNSOFT_IB_CREATE = "partner_xnsoft_ib.create"
    PARTNER_XNSOFT_IB_UPDATE = "partner_xnsoft_ib.update"

    # 운영 관리
    NOTICE_VIEW = "notice.view"
    NOTICE_CREATE = "notice.create"
    NOTICE_UPDATE = "notice.update"
    NOTICE_DELETE = "notice.delete"
    POPUP_VIEW = "popup.view"
    POPUP_CREATE = "popup.create"
    POPUP_UPDATE = "popup.update"
    POPUP_DELETE = "popup.delete"
    REWARD_VIEW = "reward.view"
    REWARD_UPDATE = "reward.update"
    REWARD_APPROVE = "reward.approve"
    COUPON_VIEW = "coupon.view"
    COUPON_CREATE = "coupon.create"
    COUPON_UPDATE = "coupon.update"
    COUPON_DELETE = "coupon.delete"
    DEMO_OPTION_VIEW = "demo_option.view"
    DEMO_OPTION_UPDATE = "demo_option.update"
    INQUIRY_VIEW = "inquiry.view"
    INQUIRY_CREATE = "inquiry.create"
    INQUIRY_UPDATE = "inquiry.update"
    INQUIRY_DELETE = "inquiry.delete"
    FAQ_VIEW = "faq.view"
    FAQ_CREATE = "faq.create"
    FAQ_UPDATE = "faq.update"
    FAQ_DELETE = "faq.delete"
    EMAIL_VIEW = "email.view"
    EMAIL_CREATE = "email.create"
    EMAIL_UPDATE = "email.update"
    EMAIL_DELETE = "email.delete"
    EMAIL_EXECUTE = "email.execute"
    EMAIL_EXPORT = "email.export"
    MT4_LOGIN_VIEW = "mt4_login.view"
    MT4_LOGIN_CREATE = "mt4_login.create"
    MT4_LOGIN_DELETE = "mt4_login.delete"
    FEE_SETTING_VIEW = "fee_setting.view"
    FEE_SETTING_UPDATE = "fee_setting.update"
    KRW_SETTING_VIEW = "krw_setting.view"
    KRW_SETTING_UPDATE = "krw_setting.update"
    CRYPTO_SETTING_VIEW = "crypto_setting.view"
    CRYPTO_SETTING_UPDATE = "crypto_setting.update"
    REJECT_REASON_VIEW = "reject_reason.view"
    REJECT_REASON_UPDATE = "reject_reason.update"
    EMERGENCY_VIEW = "emergency.view"
    EMERGENCY_UPDATE = "emergency.update"
    NEWS_CALENDAR_VIEW = "news_calendar.view"
    NEWS_CALENDAR_UPDATE = "news_calendar.update"

    # 시스템
    SYSTEM_VIEW = "system.view"
    SYSTEM_UPDATE = "system.update"
    ADMIN_ROLE_VIEW = "admin_role.view"
    ADMIN_ROLE_CREATE = "admin_role.create"
    ADMIN_ROLE_UPDATE = "admin_role.update"
    ADMIN_ROLE_DELETE = "admin_role.delete"
    ADMIN_ACCOUNT_VIEW = "admin_account.view"
    ADMIN_ACCOUNT_CREATE = "admin_account.create"
    ADMIN_ACCOUNT_UPDATE = "admin_account.update"
    ADMIN_ACCOUNT_EXECUTE = "admin_account.execute"
    AUDIT_LOG_VIEW = "audit_log.view"
    AUDIT_LOG_EXPORT = "audit_log.export"


ACTIONS = ("view", "create", "update", "delete", "approve", "execute", "export")


@dataclass(frozen=True)
class Resource:
    key: str
    section: str  # 백오피스 사이드바 구역
    label: str  # Permission Matrix 행 이름
    menu_ids: tuple[str, ...]  # 백오피스 config/navigation.ts의 메뉴 id


# Permission Matrix의 행 순서 = 백오피스 사이드바 순서.
RESOURCES: tuple[Resource, ...] = (
    Resource("dashboard", "대시보드", "대시보드", ("dashboard",)),
    Resource("product", "상품 관리", "상품 템플릿", ("challenge-product", "funded-product", "live-product", "demo-product")),
    Resource("ruleset", "상품 관리", "룰셋 관리", ("ruleset-management",)),
    Resource("demo_option", "상품 관리", "데모 계정 관리", ("demo-option-management",)),
    Resource("competition", "대회", "대회 목록·Leaderboard", ("competition-list", "leaderboard")),
    Resource("schedule", "대회", "스케줄 관리(휴장일 포함)", ("competition-schedule",)),
    Resource("hedge_review", "대회", "양방향 거래 검토", ("hedge-review",)),
    Resource("member", "트레이더 관리", "회원 목록·상세", ("member-list", "member-detail")),
    Resource("member_pii", "트레이더 관리", "회원 개인정보 보기(이메일·전화·주소)", ()),
    Resource("partner_member", "트레이더 관리", "제휴사 회원", ("partner-members",)),
    Resource("trading_account", "트레이더 관리", "계좌 관리", ("challenge-account", "funded-account", "live-account", "demo-account")),
    Resource("violation", "트레이더 관리", "규정 위반 이력", ("violations",)),
    Resource("revenue", "재무/정산", "매출 현황", ("revenue",)),
    Resource("order", "재무/정산", "전체구매/결제이력", ("purchase-history",)),
    Resource("wallet_tx", "재무/정산", "입출금 내역·승인", ("transaction-history", "transaction-approval")),
    Resource("payout", "재무/정산", "펀디드 출금이력", ("funded-payout-history",)),
    Resource("ib_partner", "제휴 프로그램", "IB 파트너 관리", ("ib-partner-management",)),
    Resource("ib_network", "제휴 프로그램", "네트워크 및 조직도 관리", ("affiliate-network",)),
    Resource("ib_commission", "제휴 프로그램", "커미션 상세·플로우", ("affiliate-commission-detail", "affiliate-commission-flow")),
    Resource("ib_rate", "제휴 프로그램", "커미션 비율·마케팅 비율", ("affiliate-commission-rates", "marketing-rate-management")),
    Resource("partner_10power_ib", "제휴 프로그램(파트너)", "파트너(10power) · IB 파트너 관리", ("partner-10power-ib",)),
    Resource("partner_10power_network", "제휴 프로그램(파트너)", "파트너(10power) · 네트워크 및 조직도 관리", ("partner-10power-network",)),
    Resource("partner_xnsoft_ib", "제휴 프로그램(파트너)", "파트너(xnsoft) · IB 파트너 관리", ("partner-xnsoft-ib",)),
    Resource("partner_xnsoft_network", "제휴 프로그램(파트너)", "파트너(xnsoft) · 네트워크 및 조직도 관리", ("partner-xnsoft-network",)),
    Resource("reward", "운영 관리", "리워드/래퍼럴 관리", ("reward-referral",)),
    Resource("inquiry", "운영 관리", "문의하기", ("inquiry",)),
    Resource("notice", "운영 관리", "공지사항", ("notice-list",)),
    Resource("popup", "운영 관리", "마케팅 관리 · 마케팅 팝업 관리", ("marketing-popup",)),
    Resource("coupon", "운영 관리", "마케팅 관리 · 쿠폰 관리", ("coupon-management", "coupon-detail")),
    Resource("faq", "운영 관리", "FAQ", ("faq",)),
    Resource("email", "운영 관리", "이메일/알림 관리", ("email-notification",)),
    Resource("mt4_login", "운영 관리", "계좌 관리(MT4 번호)", ("mt4-login-management",)),
    Resource("krw_setting", "운영 관리", "입출금 관리 · 원화 입출금 설정", ("krw-deposit-settings",)),
    Resource("crypto_setting", "운영 관리", "입출금 관리 · 암호화폐 입출금 설정", ("crypto-settings",)),
    Resource("reject_reason", "운영 관리", "입출금 관리 · 입출금 반려 사유 관리", ("wallet-reject-reasons",)),
    Resource("fee_setting", "운영 관리", "입출금 관리 · 수익 분배 / 출금 조건 설정", ("profit-split-settings",)),
    Resource("emergency", "운영 관리", "긴급 점검(결제·입금·출금 차단)", ("emergency-maintenance",)),
    Resource("news_calendar", "운영 관리", "뉴스 발표 일정(펀디드 뉴스 거래 점검)", ("news-calendar",)),
    Resource("system", "시스템", "시스템 설정(지원 언어·Worker 상태)", ("supported-languages",)),
    Resource("admin_role", "시스템", "권한 관리", ("admin-roles",)),
    Resource("admin_account", "시스템", "관리자 계정", ("admin-accounts",)),
    Resource("audit_log", "시스템", "감사 로그", ("audit-logs",)),
)

RESOURCE_BY_KEY = {r.key: r for r in RESOURCES}

# 제휴 프로그램(파트너) 메뉴: 제휴사 코드(partner_members.site) → (조회, 수정) 권한
PARTNER_NETWORK_PERMS: dict[str, tuple[P, P]] = {
    "10power": (P.PARTNER_10POWER_NETWORK_VIEW, P.PARTNER_10POWER_NETWORK_UPDATE),
    "xnsoft": (P.PARTNER_XNSOFT_NETWORK_VIEW, P.PARTNER_XNSOFT_NETWORK_UPDATE),
}

# 제휴 프로그램(파트너) > IB 파트너 관리: 제휴사 코드 → {view, create, update} 권한
PARTNER_IB_PERMS: dict[str, dict[str, P]] = {
    "10power": {"view": P.PARTNER_10POWER_IB_VIEW, "create": P.PARTNER_10POWER_IB_CREATE, "update": P.PARTNER_10POWER_IB_UPDATE},
    "xnsoft": {"view": P.PARTNER_XNSOFT_IB_VIEW, "create": P.PARTNER_XNSOFT_IB_CREATE, "update": P.PARTNER_XNSOFT_IB_UPDATE},
}

# 돈·계정·권한에 직접 영향을 주는 권한 (Matrix에서 빨간 점, 3단계 이후 재인증 대상 후보)
SENSITIVE: frozenset[P] = frozenset(
    {
        P.MEMBER_EXECUTE,
        P.MEMBER_PII_VIEW,
        P.TRADING_ACCOUNT_EXECUTE,
        P.WALLET_TX_APPROVE,
        P.PAYOUT_APPROVE,
        P.HEDGE_REVIEW_APPROVE,
        P.REWARD_APPROVE,
        P.IB_NETWORK_UPDATE,
        P.IB_RATE_UPDATE,
        P.PARTNER_10POWER_NETWORK_UPDATE,
        P.PARTNER_XNSOFT_NETWORK_UPDATE,
        P.FEE_SETTING_UPDATE,
        P.KRW_SETTING_UPDATE,
        P.CRYPTO_SETTING_UPDATE,
        P.EMERGENCY_UPDATE,
        P.EMAIL_EXECUTE,
        P.ADMIN_ROLE_CREATE,
        P.ADMIN_ROLE_UPDATE,
        P.ADMIN_ROLE_DELETE,
        P.ADMIN_ACCOUNT_CREATE,
        P.ADMIN_ACCOUNT_UPDATE,
        P.ADMIN_ACCOUNT_EXECUTE,
    }
)

ALL_PERMISSIONS: frozenset[str] = frozenset(p.value for p in P)


def split(key: str) -> tuple[str, str]:
    resource, action = key.split(".", 1)
    return resource, action
