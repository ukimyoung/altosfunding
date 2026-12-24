/**
 * “어디로 이동할지의 URL 규칙”은 navigation.ts
 * “그 URL에서 뭘 렌더링할지”는 routes.ts
 * “언제 이동할지”는 각 페이지가 담당
 */

import { createElement } from 'react';
import { createBrowserRouter, Navigate } from 'react-router';
import App from './App';
import { DEFAULT_APP_ROUTE, LOGIN_ROUTE, ROOT_ROUTE, ROUTE_BY_PAGE_ID } from './config/navigation';
import Login from './pages/auth/Login';
import { AccountManagementPage } from './pages/accounts/AccountManagementPage';
import { MemberDetailPage } from './pages/members/MemberDetailPage';
import { MemberListPage } from './pages/members/MemberListPage';
import { PartnerMembersPage } from './pages/members/PartnerMembersPage';
import { PlaceholderPage } from './pages/PlaceholderPage';
import { DashboardPage } from './pages/dashboard/DashboardPage';
import { ViolationHistoryPage } from './pages/violations/ViolationHistoryPage';
import { ChallengeProductPage } from './pages/products/ChallengeProductPage';
import { FundedProductPage } from './pages/products/FundedProductPage';
import { LiveProductPage } from './pages/products/LiveProductPage';
import { DemoProductPage } from './pages/products/DemoProductPage';
import { RulesetManagementPage } from './pages/products/RulesetManagementPage';
// import { LiveAccountPage } from './pages/accounts/LiveAccountPage';
import { DemoAccountPage } from './pages/accounts/DemoAccountPage';
import { PurchaseHistoryPage } from './pages/purchases/PurchaseHistoryPage';
import { RevenuePage } from './pages/revenue/RevenuePage';
import { TransactionHistoryPage } from './pages/transactions/TransactionHistoryPage';
import { FundedPayoutHistoryPage } from './pages/payouts/FundedPayoutHistoryPage';
import { LeaderboardPage } from './pages/leaderboards/LeaderboardPage';
import { TransactionApprovalPage } from './pages/transactions/TransactionApprovalPage';
import { CompetitionListPage } from './pages/competitions/CompetitionListPage';
import { ScheduleManagementPage } from './pages/competitions/ScheduleManagementPage';
import { HedgeReviewPage } from './pages/hedge-reviews/HedgeReviewPage';
import { RewardReferralPage } from './pages/reward-referrals/RewardReferralPage';
import { CouponDetailPage } from './pages/coupons/CouponDetailPage';
import { CouponManagementPage } from './pages/coupons/CouponManagementPage';
import { DemoOptionsManagementPage } from './pages/demo-options/DemoOptionsManagementPage';
import { InquiryListPage } from './pages/inquiries/InquiryListPage';
import { FaqListPage } from './pages/faq/FaqListPage';
import { EmailNotificationPage } from './pages/email-notifications/EmailNotificationPage';
import { Mt4LoginManagementPage } from './pages/mt4-logins/Mt4LoginManagementPage';
import { NoticeListPage } from './pages/notice/NoticeListPage';
import { MarketingPopupPage } from './pages/marketing-popups/MarketingPopupPage';
import { ProfitSplitPage } from './pages/system/ProfitSplitPage';
import { SupportedLanguagesPage } from './pages/system/SupportedLanguagesPage';
import {
  AffiliateCommissionDetailPage,
  AffiliateCommissionFlowPage,
  AffiliateCommissionRatePage,
  AffiliateNetworkPage,
  Partner10powerIbPage,
  Partner10powerNetworkPage,
  PartnerXnsoftIbPage,
  PartnerXnsoftNetworkPage,
  IbPartnerManagementPage,
} from './pages/affiliate/AffiliatePages';
import { MarketingRatePage } from './pages/affiliate/MarketingRatePage';
import { KrwDepositSettingsPage } from './pages/system/KrwDepositSettingsPage';
import { CryptoSettingsPage } from './pages/system/CryptoSettingsPage';
import { EmergencyMaintenancePage } from './pages/system/EmergencyMaintenancePage';
import { RejectReasonsPage } from './pages/system/RejectReasonsPage';
import { NewsCalendarPage } from './pages/system/news/NewsCalendarPage';
import { RolePermissionPage } from './pages/system/rbac/RolePermissionPage';
import { AdminAccountPage } from './pages/system/rbac/AdminAccountPage';
import { AuditLogPage } from './pages/system/rbac/AuditLogPage';
import { MySecurityPage } from './pages/system/rbac/MySecurityPage';

function RedirectToLogin() {
  return createElement(Navigate, { to: LOGIN_ROUTE, replace: true });
}

function RedirectToDefaultAppRoute() {
  return createElement(Navigate, { to: DEFAULT_APP_ROUTE, replace: true });
}

function appPath(path: string) {
  return path.replace(/^\/+/, '');
}

const placeholderPageIds = [
  'product-template',
  'asset-settlement',
  // 출시 시점 제외 faq, inquiry, review, promotions
  // 'faq',
  // 'inquiry',
  // 'reviews',
  // 'promotions',
  'system-settings',
] as const;

export const router = createBrowserRouter([
  {
    path: ROOT_ROUTE,
    Component: RedirectToLogin,
  },
  {
    path: LOGIN_ROUTE,
    Component: Login,
  },
  {
    Component: App,
    children: [
      {
        path: appPath(ROUTE_BY_PAGE_ID.dashboard),
        Component: DashboardPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['challenge-product']),
        Component: ChallengeProductPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['funded-product']),
        Component: FundedProductPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['live-product']),
        Component: LiveProductPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['demo-product']),
        Component: DemoProductPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['ruleset-management']),
        Component: RulesetManagementPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['competition-list']),
        Component: CompetitionListPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['competition-schedule']),
        Component: ScheduleManagementPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['hedge-review']),
        Component: HedgeReviewPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['leaderboard']),
        Component: LeaderboardPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['member-list']),
        Component: MemberListPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['member-detail']),
        Component: MemberDetailPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['partner-members']),
        Component: PartnerMembersPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['challenge-account']),
        Component: AccountManagementPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['funded-account']),
        Component: AccountManagementPage,
      },
      // 라이브 계좌관리는 사용하지 않아 메뉴와 함께 숨김 (2026-12-24 사용자 요청)
      // {
      //   path: appPath(ROUTE_BY_PAGE_ID['live-account']),
      //   Component: LiveAccountPage,
      // },
      {
        path: appPath(ROUTE_BY_PAGE_ID['demo-account']),
        Component: DemoAccountPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID.violations),
        Component: ViolationHistoryPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID.revenue),
        Component: RevenuePage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['purchase-history']),
        Component: PurchaseHistoryPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['transaction-history']),
        Component: TransactionHistoryPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['transaction-approval']),
        Component: TransactionApprovalPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['funded-payout-history']),
        Component: FundedPayoutHistoryPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['ib-partner-management']),
        Component: IbPartnerManagementPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['affiliate-network']),
        Component: AffiliateNetworkPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['partner-10power-ib']),
        Component: Partner10powerIbPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['partner-xnsoft-ib']),
        Component: PartnerXnsoftIbPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['partner-10power-network']),
        Component: Partner10powerNetworkPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['partner-xnsoft-network']),
        Component: PartnerXnsoftNetworkPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['affiliate-commission-detail']),
        Component: AffiliateCommissionDetailPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['affiliate-commission-flow']),
        Component: AffiliateCommissionFlowPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['affiliate-commission-rates']),
        Component: AffiliateCommissionRatePage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['notice-list']),
        Component: NoticeListPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['marketing-popup']),
        Component: MarketingPopupPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['reward-referral']),
        Component: RewardReferralPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['coupon-management']),
        Component: CouponManagementPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['coupon-detail']),
        Component: CouponDetailPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['demo-option-management']),
        Component: DemoOptionsManagementPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID.inquiry),
        Component: InquiryListPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID.faq),
        Component: FaqListPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['email-notification']),
        Component: EmailNotificationPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['mt4-login-management']),
        Component: Mt4LoginManagementPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['supported-languages']),
        Component: SupportedLanguagesPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['profit-split-settings']),
        Component: ProfitSplitPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['marketing-rate-management']),
        Component: MarketingRatePage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['krw-deposit-settings']),
        Component: KrwDepositSettingsPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['crypto-settings']),
        Component: CryptoSettingsPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['wallet-reject-reasons']),
        Component: RejectReasonsPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['news-calendar']),
        Component: NewsCalendarPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['emergency-maintenance']),
        Component: EmergencyMaintenancePage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['admin-roles']),
        Component: RolePermissionPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['admin-accounts']),
        Component: AdminAccountPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['audit-logs']),
        Component: AuditLogPage,
      },
      {
        path: appPath(ROUTE_BY_PAGE_ID['my-security']),
        Component: MySecurityPage,
      },
      ...placeholderPageIds.map((pageId) => ({
        path: appPath(ROUTE_BY_PAGE_ID[pageId]),
        element: createElement(PlaceholderPage, { pageId }),
      })),
    ],
  },
  {
    path: '*',
    Component: RedirectToDefaultAppRoute,
  },
]);
