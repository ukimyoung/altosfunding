// 앱 내부 화면 이동에 필요한 메뉴, breadcrumb, URL-pageId 매핑을 한곳에서 관리합니다.
// routes.ts는 이 파일의 경로 목록을 가져와 React Router 설정만 구성합니다.

import {
  LayoutDashboard,
  Tag,
  Trophy,
  Users,
  Wallet,
  AlertTriangle,
  CreditCard,
  BarChart2,
  Gift,
  HelpCircle,
  MessageCircle,
  Star,
  Settings,
  Wallet2,
  Mail,
  Image,
  Bell,
  Ticket,
  MonitorSmartphone,
  Percent,
  CalendarClock,
  Ban,
  ListX,
  Handshake,
  Landmark,
  ShieldAlert,
  Network,
  Receipt,
  Workflow,
  Banknote,
  Coins,
  ShieldCheck,
  UserCog,
  ScrollText,
  OctagonAlert,
  Newspaper,
  Megaphone,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';

export type NavItem = {
  id: string;
  label: string;
  icon?: LucideIcon;
  external?: boolean;
  expandable?: boolean;
  children?: { id: string; label: string }[];
};

export type NavSection = { sectionLabel?: string; items: NavItem[] };

export const ROOT_ROUTE = '/';
export const LOGIN_ROUTE = '/login';
export const DEFAULT_PAGE_ID = 'dashboard';

export const NAV: NavSection[] = [
  { items: [{ id: 'dashboard', label: '대시보드', icon: LayoutDashboard }] },
  {
    // 2026-12-09 사용자 요청: '챌린지 관리' → '상품 관리', '데모 계정 관리'를 운영 관리에서 '상품 템플릿' 아래로 이동.
    sectionLabel: '상품 관리',
    items: [
      {
        id: 'product-template',
        label: '상품 템플릿',
        icon: Tag,
        expandable: true,
        children: [
          { id: 'challenge-product', label: '챌린지 상품' },
          { id: 'funded-product', label: '펀디드 상품' },
          { id: 'live-product', label: '라이브 상품' },
          { id: 'demo-product', label: '데모 상품' },
          { id: 'ruleset-management', label: '룰셋 관리' },
        ],
      },
      { id: 'demo-option-management', label: '데모 계정 관리', icon: MonitorSmartphone },
    ],
  },
  {
    sectionLabel: '대회',
    items: [
      { id: 'competition-list', label: '대회 목록', icon: Trophy },
      { id: 'competition-schedule', label: '스케줄 관리', icon: CalendarClock },
      { id: 'hedge-review', label: '양방향 거래 검토', icon: ShieldAlert },
      { id: 'leaderboard', label: 'Leaderboard', icon: Trophy, external: true },
    ],
  },
  {
    sectionLabel: '트레이더 관리',
    items: [
      { id: 'member-list', label: '회원 목록', icon: Users },
      { id: 'partner-members', label: '제휴사 회원', icon: Handshake },
      {
        id: 'account-mgmt',
        label: '계좌 관리',
        icon: Wallet,
        expandable: true,
        children: [
          { id: 'challenge-account', label: '챌린지 계좌관리' },
          { id: 'funded-account', label: '펀디드 계좌관리' },
          // 사용하지 않는 메뉴라 숨김 (2026-12-24 사용자 요청)
          // { id: 'live-account', label: '라이브 계좌관리' },
          { id: 'demo-account', label: '데모 계좌관리' },
        ],
      },
      { id: 'violations', label: '규정 위반 이력', icon: AlertTriangle },
    ],
  },
  {
    sectionLabel: '재무/정산',
    items: [
      { id: 'revenue', label: '매출 현황', icon: BarChart2 },
      { id: 'purchase-history', label: '전체구매/결제이력', icon: CreditCard },
      { id: 'transaction-history', label: '입출금 내역', icon: Wallet2 },
      { id: 'transaction-approval', label: '입출금 승인 관리', icon: Wallet2 },
      { id: 'funded-payout-history', label: '펀디드 출금이력', icon: Landmark },
      // { id: 'asset-settlement', label: '어셋현황 및 정산요청', icon: BarChart2 },
    ],
  },
  {
    // 2026-12-09 사용자 요청: '재무/정산 > 제휴 프로그램'을 대메뉴로 올림 (하위 5개 메뉴·경로·권한 그대로).
    sectionLabel: '제휴 프로그램',
    items: [
      { id: 'ib-partner-management', label: 'IB 파트너 관리', icon: Users },
      { id: 'affiliate-network', label: '네트워크 및 조직도 관리', icon: Network },
      { id: 'affiliate-commission-detail', label: '커미션 상세', icon: Receipt },
      { id: 'affiliate-commission-flow', label: '커미션 플로우', icon: Workflow },
      { id: 'affiliate-commission-rates', label: '커미션 비율 관리', icon: Percent },
    ],
  },
  {
    // 제휴사별 파트너 메뉴 (2026-12-07 사용자 결정). 화면은 '제휴 프로그램 > IB 파트너 관리·네트워크 및 조직도 관리'와 같다(그 제휴사 회원만).
    sectionLabel: '제휴 프로그램(파트너)',
    items: [
      {
        id: 'partner-10power',
        label: '파트너(10power)',
        icon: Handshake,
        expandable: true,
        children: [
          { id: 'partner-10power-ib', label: 'IB 파트너 관리' },
          { id: 'partner-10power-network', label: '네트워크 및 조직도 관리' },
        ],
      },
      {
        id: 'partner-xnsoft',
        label: '파트너(xnsoft)',
        icon: Handshake,
        expandable: true,
        children: [
          { id: 'partner-xnsoft-ib', label: 'IB 파트너 관리' },
          { id: 'partner-xnsoft-network', label: '네트워크 및 조직도 관리' },
        ],
      },
    ],
  },
  {
    // 2026-12-10 사용자 요청: '마케팅 관리'·'입출금 관리' 묶음 메뉴로 정리 (메뉴 id·경로·권한 키는 그대로).
    sectionLabel: '운영 관리',
    items: [
      { id: 'reward-referral', label: '리워드/래퍼럴 관리', icon: Gift },
      { id: 'inquiry', label: '문의하기', icon: MessageCircle },
      { id: 'notice-list', label: '공지사항', icon: Bell },
      {
        id: 'marketing-mgmt',
        label: '마케팅 관리',
        icon: Megaphone,
        expandable: true,
        children: [
          { id: 'marketing-popup', label: '마케팅 팝업 관리' },
          { id: 'coupon-management', label: '쿠폰 관리' },
          { id: 'marketing-rate-management', label: '마케팅 비율 관리' },
        ],
      },
      { id: 'faq', label: 'FAQ', icon: HelpCircle },
      { id: 'email-notification', label: '이메일/알림 관리', icon: Mail },
      { id: 'mt4-login-management', label: '계좌 관리', icon: Ban },
      {
        id: 'wallet-settings',
        label: '입출금 관리',
        icon: Banknote,
        expandable: true,
        children: [
          { id: 'krw-deposit-settings', label: '원화 입출금 설정' },
          { id: 'crypto-settings', label: '암호화폐 입출금 설정' },
          { id: 'wallet-reject-reasons', label: '입출금 반려 사유 관리' },
          { id: 'profit-split-settings', label: '수익 분배 / 출금 조건 설정' },
        ],
      },
      { id: 'news-calendar', label: '뉴스 발표 일정', icon: Newspaper },
      { id: 'emergency-maintenance', label: '긴급 점검', icon: OctagonAlert },
    ],
  },
  // 출시 시점 제외 faq, inquiry, review, promotions
  // {
  //   items: [
  //     { id: 'reviews', label: '사용자 후기', icon: Star },
  //     { id: 'promotions', label: '프로모션/쿠폰 관리', icon: Ticket },
  //   ],
  // },
  {
    sectionLabel: '시스템',
    items: [
      {
        id: 'system-settings',
        label: '시스템 설정',
        icon: Settings,
        expandable: true,
        children: [
          { id: 'supported-languages', label: '지원 언어 관리' },
          // '수익 분배 / 출금 수수료 설정'은 '운영 관리 > 이메일/알림 관리' 아래로 이동
          // { id: 'profit-split-settings', label: '수익 분배 / 출금 조건 설정' },
        ],
      },
      { id: 'admin-roles', label: '권한 관리', icon: ShieldCheck },
      { id: 'admin-accounts', label: '관리자 계정', icon: UserCog },
      { id: 'audit-logs', label: '감사 로그', icon: ScrollText },
    ],
  },
];

/**
 * 메뉴(화면) id → 그 화면을 여는 데 필요한 조회 권한.
 * 사이드바 메뉴·라우트 접근을 이 값과 /admin/me/permissions 로 정한다.
 * Core app/permissions.py RESOURCES의 menu_ids와 같아야 한다 (tests/test_rbac.py가 확인).
 */
export const PAGE_PERMISSION: Record<string, string> = {
  'dashboard': 'dashboard.view',
  'challenge-product': 'product.view',
  'funded-product': 'product.view',
  'live-product': 'product.view',
  'demo-product': 'product.view',
  'ruleset-management': 'ruleset.view',
  'competition-list': 'competition.view',
  'leaderboard': 'competition.view',
  'competition-schedule': 'schedule.view',
  'hedge-review': 'hedge_review.view',
  'member-list': 'member.view',
  'member-detail': 'member.view',
  'partner-members': 'partner_member.view',
  'challenge-account': 'trading_account.view',
  'funded-account': 'trading_account.view',
  'live-account': 'trading_account.view',
  'demo-account': 'trading_account.view',
  'violations': 'violation.view',
  'revenue': 'revenue.view',
  'purchase-history': 'order.view',
  'transaction-history': 'wallet_tx.view',
  'transaction-approval': 'wallet_tx.view',
  'funded-payout-history': 'payout.view',
  'ib-partner-management': 'ib_partner.view',
  'affiliate-network': 'ib_network.view',
  'affiliate-commission-detail': 'ib_commission.view',
  'affiliate-commission-flow': 'ib_commission.view',
  'affiliate-commission-rates': 'ib_rate.view',
  'marketing-rate-management': 'ib_rate.view',
  'partner-10power-ib': 'partner_10power_ib.view',
  'partner-10power-network': 'partner_10power_network.view',
  'partner-xnsoft-ib': 'partner_xnsoft_ib.view',
  'partner-xnsoft-network': 'partner_xnsoft_network.view',
  'notice-list': 'notice.view',
  'marketing-popup': 'popup.view',
  'reward-referral': 'reward.view',
  'coupon-management': 'coupon.view',
  'coupon-detail': 'coupon.view',
  'demo-option-management': 'demo_option.view',
  'inquiry': 'inquiry.view',
  'faq': 'faq.view',
  'email-notification': 'email.view',
  'mt4-login-management': 'mt4_login.view',
  'profit-split-settings': 'fee_setting.view',
  'krw-deposit-settings': 'krw_setting.view',
  'crypto-settings': 'crypto_setting.view',
  'wallet-reject-reasons': 'reject_reason.view',
  'news-calendar': 'news_calendar.view',
  'emergency-maintenance': 'emergency.view',
  'supported-languages': 'system.view',
  'admin-roles': 'admin_role.view',
  'admin-accounts': 'admin_account.view',
  'audit-logs': 'audit_log.view',
};

/** 내 권한으로 열 수 있는 화면인지. 표에 없는 화면(준비 중 화면 등)은 막지 않는다. */
export function canOpenPage(pageId: string, has: (key: string) => boolean) {
  const key = PAGE_PERMISSION[pageId];
  return !key || has(key);
}

export const BC: Record<string, { parts: string[] }> = {
  dashboard: { parts: ['홈', '대시보드'] },
  'product-template': { parts: ['상품 관리', '상품 템플릿'] },
  'challenge-product': { parts: ['상품 관리', '챌린지 상품'] },
  'funded-product': { parts: ['상품 관리', '펀디드 상품'] },
  'live-product': { parts: ['상품 관리', '라이브 상품'] },
  'demo-product': { parts: ['상품 관리', '데모 상품'] },
  'ruleset-management': { parts: ['상품 관리', '룰셋 관리'] },
  'demo-option-management': { parts: ['상품 관리', '데모 계정 관리'] },
  'competition-list': { parts: ['대회', '대회 목록'] },
  'competition-schedule': { parts: ['대회', '스케줄 관리'] },
  'hedge-review': { parts: ['대회', '양방향 거래 검토'] },
  leaderboard: { parts: ['대회', 'Leaderboard'] },
  'member-list': { parts: ['트레이더 관리', '회원 목록'] },
  'member-detail': { parts: ['트레이더 관리', '회원 목록', '회원 정보 상세'] },
  'partner-members': { parts: ['트레이더 관리', '제휴사 회원'] },
  'account-mgmt': { parts: ['트레이더 관리', '계좌 관리'] },
  'challenge-account': { parts: ['트레이더 관리', '챌린지 계좌 관리'] },
  'funded-account': { parts: ['트레이더 관리', '펀디드 계좌 관리'] },
  'live-account': { parts: ['트레이더 관리', '라이브 계좌 관리'] },
  'demo-account': { parts: ['트레이더 관리', '데모 계좌 관리'] },
  violations: { parts: ['트레이더 관리', '규정 위반 이력'] },
  revenue: { parts: ['재무/정산', '매출 현황'] },
  'purchase-history': { parts: ['재무/정산', '전체구매/결제이력'] },
  'transaction-history': { parts: ['재무/정산', '입출금 내역'] },
  'transaction-approval': { parts: ['재무/정산', '입출금 승인 관리'] },
  'funded-payout-history': { parts: ['재무/정산', '펀디드 출금이력'] },
  'ib-partner-management': { parts: ['제휴 프로그램', 'IB 파트너 관리'] },
  'affiliate-network': { parts: ['제휴 프로그램', '네트워크 및 조직도 관리'] },
  'affiliate-commission-detail': { parts: ['제휴 프로그램', '커미션 상세'] },
  'affiliate-commission-flow': { parts: ['제휴 프로그램', '커미션 플로우'] },
  'affiliate-commission-rates': { parts: ['제휴 프로그램', '커미션 비율 관리'] },
  // 'asset-settlement': { parts: ['재무/정산', '어셋현황 및 정산요청'] },
  'partner-10power': { parts: ['제휴 프로그램(파트너)', '파트너(10power)'] },
  'partner-10power-ib': { parts: ['제휴 프로그램(파트너)', '파트너(10power)', 'IB 파트너 관리'] },
  'partner-10power-network': { parts: ['제휴 프로그램(파트너)', '파트너(10power)', '네트워크 및 조직도 관리'] },
  'partner-xnsoft': { parts: ['제휴 프로그램(파트너)', '파트너(xnsoft)'] },
  'partner-xnsoft-ib': { parts: ['제휴 프로그램(파트너)', '파트너(xnsoft)', 'IB 파트너 관리'] },
  'partner-xnsoft-network': { parts: ['제휴 프로그램(파트너)', '파트너(xnsoft)', '네트워크 및 조직도 관리'] },
  'notice-list': { parts: ['운영 관리', '공지사항'] },
  'marketing-mgmt': { parts: ['운영 관리', '마케팅 관리'] },
  'wallet-settings': { parts: ['운영 관리', '입출금 관리'] },
  'marketing-popup': { parts: ['운영 관리', '마케팅 관리', '마케팅 팝업 관리'] },
  'reward-referral': { parts: ['운영 관리', '리워드/래퍼럴 관리'] },
  'coupon-management': { parts: ['운영 관리', '마케팅 관리', '쿠폰 관리'] },
  'coupon-detail': { parts: ['운영 관리', '마케팅 관리', '쿠폰 관리', '쿠폰 상세'] },
  inquiry: { parts: ['운영 관리', '문의하기'] },
  faq: { parts: ['운영 관리', 'FAQ'] },
  'email-notification': { parts: ['운영 관리', '이메일/알림 관리'] },
  'mt4-login-management': { parts: ['운영 관리', '계좌 관리'] },
  'profit-split-settings': { parts: ['운영 관리', '입출금 관리', '수익 분배 / 출금 조건 설정'] },
  'marketing-rate-management': { parts: ['운영 관리', '마케팅 관리', '마케팅 비율 관리'] },
  'krw-deposit-settings': { parts: ['운영 관리', '입출금 관리', '원화 입출금 설정'] },
  'crypto-settings': { parts: ['운영 관리', '입출금 관리', '암호화폐 입출금 설정'] },
  'wallet-reject-reasons': { parts: ['운영 관리', '입출금 관리', '입출금 반려 사유 관리'] },
  'news-calendar': { parts: ['운영 관리', '뉴스 발표 일정'] },
  'emergency-maintenance': { parts: ['운영 관리', '긴급 점검'] },
  // 출시 시점 제외 faq, inquiry, review, promotions
  // faq: { parts: ['지원', 'FAQ'] },
  // inquiry: { parts: ['지원', '1:1 문의'] },
  // reviews: { parts: ['지원', '사용자 후기'] },
  // promotions: { parts: ['지원', '프로모션/쿠폰 관리'] },
  'system-settings': { parts: ['시스템', '시스템 설정'] },
  'supported-languages': { parts: ['시스템', '시스템 설정', '지원 언어 관리'] },
  'admin-roles': { parts: ['시스템', '권한 관리'] },
  'admin-accounts': { parts: ['시스템', '관리자 계정'] },
  'audit-logs': { parts: ['시스템', '감사 로그'] },
  'my-security': { parts: ['내 계정', '보안 설정'] },
};

export const ROUTE_BY_PAGE_ID: Record<string, string> = {
  dashboard: '/dashboard',
  'product-template': '/product-template',
  'challenge-product': '/challenge-product',
  'funded-product': '/funded-product',
  'live-product': '/live-product',
  'demo-product': '/demo-product',
  'ruleset-management': '/ruleset-management',
  'competition-list': '/competition-list',
  'competition-schedule': '/competition-schedule',
  'hedge-review': '/hedge-review',
  leaderboard: '/leaderboard',
  'member-list': '/member-list',
  'member-detail': '/member-list/:memberId',
  'partner-members': '/partner-members',
  'challenge-account': '/challenge-account',
  'funded-account': '/funded-account',
  'live-account': '/live-account',
  'demo-account': '/demo-account',
  violations: '/violations',
  revenue: '/revenue',
  'purchase-history': '/purchase-history',
  'transaction-history': '/transaction-history',
  'transaction-approval': '/transaction-approval',
  'funded-payout-history': '/funded-payout-history',
  'ib-partner-management': '/affiliate/ib-partners',
  'affiliate-network': '/affiliate/network',
  'affiliate-commission-detail': '/affiliate/commissions',
  'affiliate-commission-flow': '/affiliate/commission-flow',
  'affiliate-commission-rates': '/affiliate/commission-rates',
  'asset-settlement': '/asset-settlement',
  'partner-10power-ib': '/partner/10power/ib-partners',
  'partner-10power-network': '/partner/10power/network',
  'partner-xnsoft-ib': '/partner/xnsoft/ib-partners',
  'partner-xnsoft-network': '/partner/xnsoft/network',
  'notice-list': '/notice-list',
  'marketing-popup': '/marketing-popup',
  'reward-referral': '/reward-referral',
  'coupon-management': '/coupon-management',
  'coupon-detail': '/coupon-management/:couponId',
  'demo-option-management': '/demo-option-management',
  inquiry: '/inquiry',
  faq: '/faq',
  'email-notification': '/email-notification',
  'mt4-login-management': '/mt4-login-management',
  'profit-split-settings': '/profit-split-settings',
  'marketing-rate-management': '/marketing-rate-management',
  'krw-deposit-settings': '/krw-deposit-settings',
  'crypto-settings': '/crypto-settings',
  'wallet-reject-reasons': '/wallet-reject-reasons',
  'news-calendar': '/news-calendar',
  'emergency-maintenance': '/emergency-maintenance',
  // 출시 시점 제외 faq, inquiry, review, promotions
  // faq: '/faq',
  // inquiry: '/inquiry',
  // reviews: '/reviews',
  // promotions: '/promotions',
  'system-settings': '/system-settings',
  'supported-languages': '/system-settings/supported-languages',
  'admin-roles': '/system/roles',
  'admin-accounts': '/system/admins',
  'audit-logs': '/system/audit-logs',
  // 모든 관리자가 쓰는 화면 (권한 표에 없음 → 막지 않음)
  'my-security': '/my-security',
};

export type PageId = keyof typeof ROUTE_BY_PAGE_ID;

export const DEFAULT_APP_ROUTE = ROUTE_BY_PAGE_ID[DEFAULT_PAGE_ID];

export const PAGE_ID_BY_ROUTE = Object.fromEntries(
  Object.entries(ROUTE_BY_PAGE_ID).map(([pageId, path]) => [path, pageId]),
) as Record<string, string>;

const MEMBER_DETAIL_ROUTE_RE = /^\/member-list\/([^/]+)$/;

export function getMemberDetailRoute(memberId: number | string) {
  return `/member-list/${encodeURIComponent(String(memberId))}`;
}

const COUPON_DETAIL_ROUTE_RE = /^\/coupon-management\/([^/]+)$/;

export function getCouponDetailRoute(couponId: number) {
  return `/coupon-management/${couponId}`;
}

export function getPageIdFromPath(pathname: string) {
  const normalized = pathname.replace(/\/+$/, '') || '/';
  if (MEMBER_DETAIL_ROUTE_RE.test(normalized)) return 'member-detail';
  if (COUPON_DETAIL_ROUTE_RE.test(normalized)) return 'coupon-detail';
  return PAGE_ID_BY_ROUTE[normalized] ?? DEFAULT_PAGE_ID;
}
