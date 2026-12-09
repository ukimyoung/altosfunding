import { useEffect, useState } from "react";
import { ArrowUpRight, ChevronDown, type LucideIcon } from "lucide-react";
import { NAV, canOpenPage } from "../../config/navigation";
import { tok, type Tok } from "../../theme/tokens";

// 사이드바 메뉴 글씨 색: 기본은 진한 글씨, 선택은 짙은 보라색(다크 모드는 어두운 배경에서 보이도록 밝은 보라).
const navText = (t: Tok) => t.text;
const navActive = (t: Tok) => (t.surface === "#ffffff" ? "#4C2FD0" : "#A99CFF");
const navActiveBg = (t: Tok) => (t.surface === "#ffffff" ? "rgba(76,47,208,0.10)" : "rgba(169,156,255,0.14)");

// 앱 좌측 고정 사이드바입니다.
// 메뉴 구조는 config/navigation.ts의 NAV 설정을 기준으로 렌더링합니다.

/** 메뉴 오른쪽 건수 배지 (0이면 안 그림, 100 이상은 99+) */
function CountBadge({ count }: { count?: number }) {
  if (!count || count <= 0) return null;
  return <span title={`대기 ${count}건`} style={{ minWidth: 20, height: 18, padding: "0 6px", borderRadius: 9, background: "#DC2626", color: "#fff", fontSize: 11, fontWeight: 700, lineHeight: "18px", textAlign: "center", flexShrink: 0, fontFamily: "'DM Sans',sans-serif" }}>{count > 99 ? "99+" : count}</span>;
}

function NavRow({ label, icon: Icon, isActive, expandable, external, isExpanded, badge, t, onClick }: { label: string; icon?: LucideIcon; isActive: boolean; expandable?: boolean; external?: boolean; isExpanded?: boolean; badge?: number; t: Tok; onClick: () => void }) {
  const [hov, setHov] = useState(false);
  return (
    <button onClick={onClick} onMouseEnter={() => setHov(true)} onMouseLeave={() => setHov(false)} style={{ width: "100%", display: "flex", alignItems: "center", gap: 8, padding: "7px 10px", borderRadius: 8, border: "none", cursor: "pointer", textAlign: "left", marginBottom: 1, transition: "background 0.1s", background: isActive ? navActiveBg(t) : hov ? t.surface2 : "transparent", color: isActive ? navActive(t) : navText(t) }}>
      {Icon && <Icon size={16} strokeWidth={isActive ? 2 : 1.75} />}
      <span style={{ flex: 1, fontSize: 14, fontWeight: isActive ? 600 : 400, wordBreak: "keep-all", fontFamily: "'Noto Sans KR','DM Sans',sans-serif", lineHeight: 1.4 }}>{label}</span>
      <CountBadge count={badge} />
      {external && <ArrowUpRight size={13} strokeWidth={1.75} style={{ opacity: 0.5 }} />}
      {expandable && <ChevronDown size={14} strokeWidth={1.75} style={{ transform: isExpanded ? "rotate(180deg)" : "rotate(0deg)", transition: "transform 0.18s" }} />}
    </button>
  );
}

function SubRow({ label, isActive, badge, t, onClick }: { label: string; isActive: boolean; badge?: number; t: Tok; onClick: () => void }) {
  const [hov, setHov] = useState(false);
  return (
    <button onClick={onClick} onMouseEnter={() => setHov(true)} onMouseLeave={() => setHov(false)} style={{ width: "100%", display: "flex", alignItems: "center", gap: 8, paddingLeft: 34, paddingRight: 10, paddingTop: 6, paddingBottom: 6, borderRadius: 8, border: "none", cursor: "pointer", textAlign: "left", marginBottom: 1, transition: "background 0.1s", background: isActive ? navActiveBg(t) : hov ? t.surface2 : "transparent", color: isActive ? navActive(t) : navText(t) }}>
      <span style={{ width: 5, height: 5, borderRadius: "50%", background: "currentColor", opacity: isActive ? 1 : 0.5, flexShrink: 0 }} />
      <span style={{ fontSize: 13, fontWeight: isActive ? 600 : 400, wordBreak: "keep-all", fontFamily: "'Noto Sans KR',sans-serif", lineHeight: 1.4, flex: 1 }}>{label}</span>
      <CountBadge count={badge} />
    </button>
  );
}

export function Sidebar({ activeId, onSelect, dark, can, badges }: { activeId: string; onSelect: (id: string) => void; dark: boolean; can: ((key: string) => boolean) | null; badges?: Record<string, number> }) {
  const t = tok(dark);
  // 내 권한으로 열 수 있는 메뉴만 남긴다. 권한을 받기 전(can=null)에는 메뉴를 그리지 않는다.
  const nav = NAV.map((section) => ({
    ...section,
    items: section.items
      .map((item) => (item.children ? { ...item, children: item.children.filter((c) => can != null && canOpenPage(c.id, can)) } : item))
      .filter((item) => (item.children ? item.children.length > 0 : can != null && canOpenPage(item.id, can))),
  })).filter((section) => section.items.length > 0);
  const productActive = activeId === "challenge-product" || activeId === "funded-product" || activeId === "live-product" || activeId === "demo-product" || activeId === "ruleset-management";
  const accountActive = activeId === "challenge-account" || activeId === "funded-account" || activeId === "live-account" || activeId === "demo-account";
  const systemSettingsActive = activeId === "supported-languages";
  const marketingActive = activeId === "marketing-popup" || activeId === "coupon-management" || activeId === "marketing-rate-management";
  const walletSettingsActive = activeId === "krw-deposit-settings" || activeId === "crypto-settings" || activeId === "wallet-reject-reasons" || activeId === "profit-split-settings";
  const partner10Active = activeId === "partner-10power-network" || activeId === "partner-10power-ib";
  const partnerXnActive = activeId === "partner-xnsoft-network" || activeId === "partner-xnsoft-ib";
  const [expanded, setExpanded] = useState<Record<string, boolean>>({
    "partner-10power": partner10Active,
    "partner-xnsoft": partnerXnActive,
    "product-template": productActive,
    "account-mgmt": accountActive,
    "system-settings": systemSettingsActive,
    "marketing-mgmt": marketingActive,
    "wallet-settings": walletSettingsActive,
  });
  useEffect(() => {
    if (productActive) {
      setExpanded((p) => ({ ...p, "product-template": true }));
    }
    if (accountActive) {
      setExpanded((p) => ({ ...p, "account-mgmt": true }));
    }
    if (systemSettingsActive) {
      setExpanded((p) => ({ ...p, "system-settings": true }));
    }
    if (marketingActive) {
      setExpanded((p) => ({ ...p, "marketing-mgmt": true }));
    }
    if (walletSettingsActive) {
      setExpanded((p) => ({ ...p, "wallet-settings": true }));
    }
    if (partner10Active) {
      setExpanded((p) => ({ ...p, "partner-10power": true }));
    }
    if (partnerXnActive) {
      setExpanded((p) => ({ ...p, "partner-xnsoft": true }));
    }
  }, [accountActive, marketingActive, walletSettingsActive, partner10Active, partnerXnActive, productActive, systemSettingsActive]);
  const toggle = (id: string) => setExpanded((p) => ({ ...p, [id]: !p[id] }));
  return (
    <aside style={{ width: 220, minHeight: "100vh", backgroundColor: t.sidebarBg, borderRight: `1px solid ${t.border}`, position: "fixed", top: 0, left: 0, bottom: 0, zIndex: 40, display: "flex", flexDirection: "column", overflowY: "auto", scrollbarWidth: "none", fontFamily: "'DM Sans','Noto Sans KR',sans-serif" }}>
      <div style={{ padding: "20px 18px 16px", borderBottom: `1px solid ${t.border}`, display: "flex", alignItems: "center", gap: 10, flexShrink: 0 }}>
        <div style={{ width: 32, height: 32, borderRadius: 8, background: "#7C6AF7", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
          <span style={{ color: "#fff", fontWeight: 700, fontSize: 16, lineHeight: 1, fontFamily: "'DM Sans',sans-serif" }}>A</span>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 1 }}>
          <span style={{ fontSize: 13, fontWeight: 600, color: t.text, lineHeight: 1.3, letterSpacing: "-0.01em" }}>Altos Funding</span>
          <span style={{ fontSize: 10, fontWeight: 400, color: t.textHint, lineHeight: 1.3, fontFamily: "'Noto Sans KR',sans-serif" }}>관리자 콘솔</span>
        </div>
      </div>
      <nav style={{ padding: 10, flex: 1 }}>
        {nav.map((section, si) => (
          <div key={si} style={{ marginBottom: 2 }}>
            {section.sectionLabel && <div style={{ fontSize: 14, fontWeight: 600, color: t.text, letterSpacing: "0.02em", textTransform: "uppercase", padding: "14px 8px 6px", fontFamily: "'Noto Sans KR','DM Sans',sans-serif" }}>{section.sectionLabel}</div>}
            {!section.sectionLabel && si > 0 && <div style={{ height: 1, background: t.border, margin: "8px 0" }} />}
            {section.items.map((item) => {
              const childActive = item.children?.some((c) => c.id === activeId) ?? false;
              const isActive = activeId === item.id || (activeId === "member-detail" && item.id === "member-list");
              const isExp = expanded[item.id];
              return (
                <div key={item.id}>
                  <NavRow label={item.label} icon={item.icon} isActive={isActive || (!item.expandable && childActive)} expandable={item.expandable} external={item.external} isExpanded={isExp} badge={badges?.[item.id]} t={t} onClick={() => item.expandable ? toggle(item.id) : onSelect(item.id)} />
                  {item.expandable && isExp && item.children?.map((child) => (
                    <SubRow key={child.id} label={child.label} isActive={activeId === child.id} badge={badges?.[child.id]} t={t} onClick={() => onSelect(child.id)} />
                  ))}
                </div>
              );
            })}
          </div>
        ))}
      </nav>
    </aside>
  );
}
