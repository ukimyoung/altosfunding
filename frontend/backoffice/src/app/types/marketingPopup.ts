export type DisplayLocation = "before_login" | "after_login";
export type PopupStatus = "active" | "inactive";
/** 언어: all=모든 언어, en·ko=사이트를 그 언어로 볼 때만 */
export type PopupLanguage = "all" | "en" | "ko";
/** 지금 상태: draft=종료(비공개), scheduled=게시 예정, active=웹에 보이는 중, expired=게시 기간 지남 */
export type PopupDisplayState = "draft" | "scheduled" | "active" | "expired";

export interface PopupBanner {
  id: string;
  title: string;
  imageUrl: string;
  landingUrl: string;
  locations: DisplayLocation[];
  status: PopupStatus;
  language: PopupLanguage;
  /** 게시 시작·종료 시각 (ISO, 없으면 제한 없음) */
  startAt: string | null;
  endAt: string | null;
  displayState: PopupDisplayState;
}

export type PopupBannerDraft = Omit<PopupBanner, "id" | "displayState">;

export interface PopupBannerSubmit extends PopupBannerDraft {
  imageFile: File | null;
}

export type MarketingPopupToastType = "success" | "warning";

export type MarketingPopupTheme = Record<string, string>;
