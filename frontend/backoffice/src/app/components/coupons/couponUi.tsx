import type { CSSProperties, ReactNode } from "react";
import type { ChipTone } from "../../utils/coupon";

export const FONT = "'Inter','DM Sans','Noto Sans KR',sans-serif";
export const ACCENT = "#7C6AF7";

export function couponTokens(dark: boolean) {
  return {
    surface:  dark ? "#0F1829" : "#ffffff",
    surface2: dark ? "#1A2035" : "#F4F5F7",
    surface3: dark ? "#232C44" : "#E8EAF0",
    border:   dark ? "rgba(255,255,255,0.08)" : "rgba(0,0,0,0.09)",
    border2:  dark ? "rgba(255,255,255,0.14)" : "rgba(0,0,0,0.14)",
    text:     dark ? "#E8EAF0" : "#1A1A1A",
    textSec:  dark ? "#A3A7BD" : "#4A4A58",
    textHint: dark ? "#8B8FA8" : "#6B6B78",
    pageBg:   dark ? "#0A0F1E" : "#F4F5F7",
    link:     dark ? "#A99CFF" : "#5A46DC",
    danger:   dark ? "#F87171" : "#C81E1E",
    success:  dark ? "#4ADE80" : "#147A38",
    accentBg: "rgba(124,106,247,0.12)",
    accentBd: "rgba(124,106,247,0.35)",
  };
}
export type CouponTokens = ReturnType<typeof couponTokens>;

const CHIP: Record<ChipTone, { light: [string, string]; dark: [string, string] }> = {
  green: { light: ["#E3F5E9", "#147A38"], dark: ["rgba(34,197,94,0.16)", "#4ADE80"] },
  gray:  { light: ["#ECECEF", "#55555F"], dark: ["rgba(161,161,170,0.16)", "#C4C4CC"] },
  red:   { light: ["#FBE6E6", "#B91C1C"], dark: ["rgba(239,68,68,0.16)", "#F87171"] },
  amber: { light: ["#FCEFD9", "#92500A"], dark: ["rgba(245,158,11,0.16)", "#FBBF24"] },
};

export function Chip({ tone, dark, children }: { tone: ChipTone; dark: boolean; children: ReactNode }) {
  const [background, color] = CHIP[tone][dark ? "dark" : "light"];
  return (
    <span style={{ fontSize: 12, fontWeight: 700, padding: "3px 10px", borderRadius: 12, background, color, whiteSpace: "nowrap" }}>
      {children}
    </span>
  );
}

export function usageBarColor(percent: number) {
  return percent >= 90 ? "#DC2626" : percent >= 60 ? "#D97706" : ACCENT;
}

export function StatCard({ t, label, value, caption, color, children }: {
  t: CouponTokens; label: string; value: ReactNode; caption: string; color?: string; children?: ReactNode;
}) {
  return (
    <div style={{ flex: "1 1 220px", background: t.surface, border: `1px solid ${t.border2}`, borderRadius: 12, padding: "16px 20px" }}>
      <div style={{ fontSize: 12, fontWeight: 600, color: t.textSec }}>{label}</div>
      <div style={{ fontSize: 26, fontWeight: 700, color: color ?? t.text, marginTop: 6 }}>{value}</div>
      {children}
      <div style={{ fontSize: 12, color: t.textHint, marginTop: 2 }}>{caption}</div>
    </div>
  );
}

export function inputStyle(t: CouponTokens): CSSProperties {
  return {
    height: 40, padding: "0 12px", borderRadius: 8, border: `1px solid ${t.border2}`, background: t.surface2,
    color: t.text, fontSize: 13, fontFamily: FONT, boxSizing: "border-box",
  };
}

export function buttonStyle(t: CouponTokens, primary = false): CSSProperties {
  return {
    height: 40, padding: "0 16px", borderRadius: 8, fontSize: 13, fontWeight: 600, fontFamily: FONT, cursor: "pointer",
    whiteSpace: "nowrap", border: primary ? "none" : `1px solid ${t.border2}`,
    background: primary ? ACCENT : t.surface, color: primary ? "#fff" : t.textSec,
  };
}

export function thStyle(t: CouponTokens): CSSProperties {
  return {
    padding: "11px 14px", fontSize: 12, fontWeight: 700, color: t.textSec, textAlign: "left", whiteSpace: "nowrap",
    background: t.surface3, borderBottom: `1px solid ${t.border2}`,
  };
}

export function tdStyle(t: CouponTokens): CSSProperties {
  return { padding: "12px 14px", fontSize: 13, color: t.text, borderBottom: `1px solid ${t.border}`, verticalAlign: "middle" };
}

export function Pager({ t, page, pages, onChange }: { t: CouponTokens; page: number; pages: number; onChange: (page: number) => void }) {
  const style = (disabled: boolean): CSSProperties => ({
    ...buttonStyle(t), padding: "0 14px", opacity: disabled ? 0.45 : 1, cursor: disabled ? "default" : "pointer",
  });
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: t.text }}>
      <button type="button" aria-label="이전 페이지" disabled={page <= 1} onClick={() => onChange(page - 1)} style={style(page <= 1)}>이전</button>
      <span>{page} / {pages}</span>
      <button type="button" aria-label="다음 페이지" disabled={page >= pages} onClick={() => onChange(page + 1)} style={style(page >= pages)}>다음</button>
    </div>
  );
}
