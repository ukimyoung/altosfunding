import { useEffect, useMemo, useState } from "react";
import { Navigate, Outlet, useLocation, useNavigate } from "react-router";
import { ShieldOff } from "lucide-react";
import { DEFAULT_APP_ROUTE, DEFAULT_PAGE_ID, NAV, ROUTE_BY_PAGE_ID, canOpenPage, getPageIdFromPath } from "./config/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { myPermissionsQueryKey, useCan } from "./queries/permissions";
import { usePendingWalletWatchQuery } from "./queries/wallet";
import { useContactsSummaryWatchQuery } from "./queries/contacts";
import { ReauthDialog } from "./auth/ReauthDialog";
import { MySecurityPage } from "./pages/system/rbac/MySecurityPage";
import { Header } from "./components/layout/Header";
import { Sidebar } from "./components/layout/Sidebar";
import { AppShellProvider } from "./layouts/AppShell";
import { tok, type Tok } from "./theme/tokens";

const BASE_TITLE = "Altos Funding Admin";

/** 사이드바 순서대로 내 권한으로 열 수 있는 첫 화면 */
function firstAllowedPage(has: (key: string) => boolean) {
  for (const section of NAV) {
    for (const item of section.items) {
      const ids = item.children ? item.children.map((c) => c.id) : [item.id];
      const found = ids.find((id) => ROUTE_BY_PAGE_ID[id] && canOpenPage(id, has));
      if (found) return found;
    }
  }
  return null;
}

function NoAccess({ t, title, message }: { t: Tok; title: string; message: string }) {
  return (
    <div style={{ padding: 32, minHeight: "calc(100vh - 52px)", display: "flex", alignItems: "center", justifyContent: "center" }}>
      <div style={{ textAlign: "center", maxWidth: 420, fontFamily: "'Noto Sans KR',sans-serif" }}>
        <div style={{ width: 52, height: 52, borderRadius: 14, margin: "0 auto 16px", background: t.accentBg, color: t.accent, display: "flex", alignItems: "center", justifyContent: "center" }}>
          <ShieldOff size={24} />
        </div>
        <div style={{ fontSize: 17, fontWeight: 600, color: t.text, marginBottom: 8 }}>{title}</div>
        <div style={{ fontSize: 13, color: t.textSec, lineHeight: 1.7 }}>{message}</div>
      </div>
    </div>
  );
}

export default function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const pageId = getPageIdFromPath(location.pathname);
  const navId = pageId === "member-detail" ? "member-list" : pageId === "coupon-detail" ? "coupon-management" : pageId;
  const [dark, setDark] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  useEffect(() => {
    window.scrollTo({ top: 0, left: 0 });
  }, [location.pathname]);

  const t = tok(dark);
  const perms = useCan();
  const queryClient = useQueryClient();
  // Core가 403 admin_2fa_required를 주면 권한 정보를 다시 받아 2FA 설정 화면으로 바꾼다.
  useEffect(() => {
    const onRequired = () => void queryClient.invalidateQueries({ queryKey: myPermissionsQueryKey });
    window.addEventListener("admin-2fa-required", onRequired);
    return () => window.removeEventListener("admin-2fa-required", onRequired);
  }, [queryClient]);
  const needs2fa = Boolean(perms.me?.two_factor_required && !perms.me.two_factor_enabled);

  // 입출금 승인 대기 건수: 사이드 메뉴 배지와 브라우저 탭 제목에 보인다 (입출금 조회 권한이 있을 때만).
  const canWatchWallet = perms.ready && !needs2fa && perms.can("wallet_tx.view");
  const { data: walletPending } = usePendingWalletWatchQuery({
    enabled: canWatchWallet,
    fast: navId === "transaction-approval",
  });
  const walletPendingCount = canWatchWallet ? walletPending?.pending_count ?? 0 : 0;
  // 미답변 문의(접수+처리중) 건수: '문의하기' 메뉴 배지 (문의 조회 권한이 있을 때만).
  const canWatchInquiry = perms.ready && !needs2fa && perms.can("inquiry.view");
  const { data: inquirySummary } = useContactsSummaryWatchQuery({
    enabled: canWatchInquiry,
    fast: navId === "inquiry",
  });
  const inquiryUnansweredCount = canWatchInquiry ? inquirySummary?.unanswered_count ?? 0 : 0;
  // 탭 제목에는 입출금 대기 + 미답변 문의를 합쳐 보인다.
  const titleCount = walletPendingCount + inquiryUnansweredCount;
  useEffect(() => {
    document.title = titleCount > 0 ? `(${titleCount}) ${BASE_TITLE}` : BASE_TITLE;
  }, [titleCount]);
  const navBadges = useMemo(
    () => ({ "transaction-approval": walletPendingCount, inquiry: inquiryUnansweredCount }),
    [walletPendingCount, inquiryUnansweredCount],
  );
  const appShell = useMemo(() => ({
    dark,
  }), [dark]);

  const handleNavSelect = (id: string) => {
    navigate(ROUTE_BY_PAGE_ID[id] ?? DEFAULT_APP_ROUTE);
  };

  // 화면 접근: 권한을 받기 전에는 그리지 않고, 권한 밖 화면은 안내만 보인다 (서버도 enforce 모드에서 막는다).
  const renderPage = () => {
    if (!perms.ready) {
      if (perms.isError) {
        return <NoAccess t={t} title="권한 정보를 불러오지 못했습니다" message="잠시 뒤 새로 고침해 주세요. 계속되면 슈퍼관리자에게 문의하세요." />;
      }
      return null;
    }
    if (needs2fa) {
      return <MySecurityPage forced />;
    }
    if (pageId === "my-security") {
      return <Outlet />;
    }
    if (perms.me && perms.me.permissions.length === 0) {
      return <NoAccess t={t} title="역할이 지정되지 않았습니다" message="이 계정에는 관리자 역할이 없어 볼 수 있는 메뉴가 없습니다. 슈퍼관리자에게 '시스템 > 관리자 계정'에서 역할을 지정해 달라고 요청하세요." />;
    }
    if (!canOpenPage(pageId, perms.can)) {
      const first = pageId === DEFAULT_PAGE_ID ? firstAllowedPage(perms.can) : null;
      if (first) return <Navigate to={ROUTE_BY_PAGE_ID[first]} replace />;
      return <NoAccess t={t} title="이 화면을 볼 권한이 없습니다" message="필요한 권한이 내 역할에 없습니다. 권한이 필요하면 슈퍼관리자에게 요청하세요." />;
    }
    return <Outlet />;
  };

  return (
    <AppShellProvider value={appShell}>
      <div style={{ minHeight: "100vh", backgroundColor: t.pageBg, fontFamily: "'DM Sans','Noto Sans KR',sans-serif" }}>
        <Sidebar activeId={navId} onSelect={handleNavSelect} dark={dark} can={perms.ready ? (needs2fa ? () => false : perms.can) : null} badges={navBadges} />
        <Header pageId={pageId} dark={dark} onToggleDark={() => setDark((d) => !d)} />
        <main style={{ marginLeft: 220, paddingTop: 52, minHeight: "100vh" }}>
          {renderPage()}
        </main>
        <ReauthDialog dark={dark} />
      </div>
    </AppShellProvider>
  );
}
