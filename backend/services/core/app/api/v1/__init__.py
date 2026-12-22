from fastapi import APIRouter

from app.api.v1.account import router as account_router
from app.api.v1.admin_accounts import router as admin_accounts_router
from app.api.v1.admin_violations import router as admin_violations_router
from app.api.v1.admin_affiliate import router as admin_affiliate_router
from app.api.v1.admin_crypto_settings import router as admin_crypto_settings_router
from app.api.v1.admin_partner_ib import router as admin_partner_ib_router
from app.api.v1.admin_partner_network import router as admin_partner_network_router
from app.api.v1.admin_hedge_reviews import router as admin_hedge_reviews_router
from app.api.v1.admin_partner_members import router as admin_partner_members_router
from app.api.v1.admin_rbac import router as admin_rbac_router
from app.api.v1.admin_users import router as admin_users_router
from app.api.v1.affiliate import router as affiliate_router
from app.api.v1.announcements import admin_router as admin_announcements_router
from app.api.v1.announcements import public_router as announcements_router
from app.api.v1.auth import router as auth_router
from app.api.v1.catalog import router as catalog_router
from app.api.v1.challenges import router as challenges_router
from app.api.v1.contacts import admin_router as admin_contacts_router
from app.api.v1.contacts import public_router as support_router
from app.api.v1.coupons import admin_router as admin_coupons_router
from app.api.v1.coupons import router as coupons_router
from app.api.v1.dashboard import router as admin_dashboard_router
from app.api.v1.email_logs import router as admin_email_logs_router
from app.api.v1.email_templates import router as admin_email_templates_router
from app.api.v1.faq import admin_router as admin_faq_router
from app.api.v1.faq import public_router as faq_router
from app.api.v1.files import router as files_router
from app.api.v1.google import router as google_router
from app.api.v1.krw_deposit import admin_router as admin_krw_deposit_router
from app.api.v1.krw_deposit import router as krw_deposit_router
from app.api.v1.krw_withdrawal import admin_router as admin_krw_withdrawal_router
from app.api.v1.krw_withdrawal import router as krw_withdrawal_router
from app.api.v1.kyc import router as kyc_router
from app.api.v1.manual_email import router as admin_manual_email_router
from app.api.v1.marketing_popups import admin_router as admin_marketing_popups_router
from app.api.v1.marketing_popups import public_router as marketing_popups_router
from app.api.v1.mt4_account_issued_history import (
    router as admin_mt4_account_issued_history_router,
)
from app.api.v1.newsletter import router as newsletter_router
from app.api.v1.admin_reject_reasons import admin_router as admin_reject_reasons_router
from app.api.v1.admin_news_calendar import admin_router as admin_news_calendar_router
from app.api.v1.orders import admin_router as admin_orders_router
from app.api.v1.orders import router as orders_router
from app.api.v1.payouts import router as payouts_router
from app.api.v1.public_feed import router as public_feed_router
from app.api.v1.rewards import admin_router as admin_rewards_router
from app.api.v1.rewards import router as rewards_router
from app.api.v1.service_control import admin_router as admin_service_control_router
from app.api.v1.service_control import router as service_control_router
from app.api.v1.system import router as admin_system_router
from app.api.v1.wallets import admin_router as admin_wallets_router
from app.api.v1.wallets import router as wallets_router

router = APIRouter(prefix="/api/v1")
router.include_router(auth_router)
router.include_router(account_router)
router.include_router(google_router)
router.include_router(admin_users_router)
router.include_router(admin_rbac_router)
router.include_router(catalog_router)
# 주문 경로(/challenges/orders/..., /admin/challenges/orders/...)가 회차 경로({challenge_id})보다 먼저 와야 한다.
router.include_router(orders_router)
router.include_router(admin_orders_router)
router.include_router(challenges_router)
router.include_router(kyc_router)
router.include_router(admin_announcements_router)
router.include_router(announcements_router)
router.include_router(rewards_router)
router.include_router(admin_rewards_router)
router.include_router(support_router)
router.include_router(faq_router)
router.include_router(admin_faq_router)
router.include_router(admin_contacts_router)
router.include_router(wallets_router)  # /accounts/my-asset — orders_router의 /accounts/{account_id}(UUID)와 겹치지 않음
router.include_router(admin_wallets_router)
router.include_router(admin_crypto_settings_router)
router.include_router(admin_reject_reasons_router)
router.include_router(admin_news_calendar_router)
router.include_router(admin_email_templates_router)
router.include_router(admin_email_logs_router)
router.include_router(admin_manual_email_router)
router.include_router(files_router)
router.include_router(admin_marketing_popups_router)
router.include_router(marketing_popups_router)
router.include_router(admin_coupons_router)
router.include_router(coupons_router)
router.include_router(newsletter_router)
router.include_router(admin_system_router)
router.include_router(service_control_router)
router.include_router(admin_service_control_router)
router.include_router(admin_dashboard_router)
router.include_router(admin_mt4_account_issued_history_router)
router.include_router(admin_affiliate_router)
router.include_router(admin_partner_network_router)
router.include_router(admin_partner_ib_router)
router.include_router(admin_partner_members_router)
router.include_router(affiliate_router)
router.include_router(admin_accounts_router)
router.include_router(admin_violations_router)
router.include_router(payouts_router)
router.include_router(public_feed_router)
router.include_router(admin_hedge_reviews_router)
router.include_router(admin_krw_deposit_router)
router.include_router(krw_deposit_router)
router.include_router(admin_krw_withdrawal_router)
router.include_router(krw_withdrawal_router)
