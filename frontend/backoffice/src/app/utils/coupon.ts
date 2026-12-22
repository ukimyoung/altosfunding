import axios from "axios";
import type { AdminCouponStatus, CouponTier, CouponUsageStatus } from "../../api/coupon";

export const COUPON_TIERS: { value: CouponTier; label: string }[] = [
  { value: "STARTER", label: "Starter" },
  { value: "PROFESSIONAL", label: "Professional" },
  { value: "ELITE", label: "Elite" },
  { value: "PRIME", label: "Prime" },
];
export const ALL_TIERS_LABEL = `전체 상품 (${COUPON_TIERS.map((tier) => tier.label).join(" / ")})`;

export const COUPON_STATUS_LABEL: Record<AdminCouponStatus, string> = {
  ACTIVE: "활성",
  INACTIVE: "비활성",
  EXPIRED: "기간만료",
  EXHAUSTED: "소진됨",
};

export const COUPON_STATUS_TONE: Record<AdminCouponStatus, ChipTone> = {
  ACTIVE: "green",
  INACTIVE: "gray",
  EXPIRED: "red",
  EXHAUSTED: "amber",
};

export const USAGE_STATUS_LABEL: Record<CouponUsageStatus, string> = {
  USED: "정상",
  PARTIAL_REFUND: "일부 환불",
  REFUNDED: "환불",
};

export const USAGE_STATUS_TONE: Record<CouponUsageStatus, ChipTone> = {
  USED: "green",
  PARTIAL_REFUND: "amber",
  REFUNDED: "gray",
};

export type ChipTone = "green" | "gray" | "red" | "amber";

/** 적용 대상 표시 (빈 배열 = 전체 상품) */
export function tierLabel(tiers: CouponTier[]) {
  if (tiers.length === 0) return "전체 상품";
  return COUPON_TIERS.filter((tier) => tiers.includes(tier.value)).map((tier) => tier.label).join(" / ");
}

/** 0.075 → "7.5%" */
export function formatRate(rate: number) {
  return `${toPercent(rate)}%`;
}

export function toPercent(rate: number) {
  return Number((rate * 100).toFixed(2));
}

export function formatUsd(value: number) {
  return `$${value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function formatDateTimeKST(isoString: string) {
  const kst = new Date(new Date(isoString).getTime() + 9 * 3600 * 1000);
  return kst.toISOString().slice(0, 16).replace("T", " ");
}

/** 자동 생성 코드: 회사 발행은 ALTOS, 파트너 발행은 파트너 이름(영문) + 숫자 2자리 */
export function generateCouponCode(partnerName: string | null) {
  const base = (partnerName ?? "").toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 10) || "ALTOS";
  return base + String(Math.floor(Math.random() * 90) + 10);
}

export function avatarChar(name: string) {
  return name.trim()[0]?.toUpperCase() ?? "?";
}

/** 서버가 준 한국어 오류 문구. 없으면 fallback. */
export function couponErrorMessage(error: unknown, fallback: string) {
  if (!axios.isAxiosError<{ message?: unknown }>(error)) return fallback;
  const message = error.response?.data?.message;
  return typeof message === "string" && message ? message : fallback;
}
