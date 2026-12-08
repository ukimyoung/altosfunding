import api from './axios';

export type MarketingPopupLocation = 'BEFORE_LOGIN' | 'AFTER_LOGIN';

export type MarketingPopupLanguage = 'en' | 'ko';

export type MarketingPopup = {
  id: number;
  title: string;
  image_url: string;
  landing_url: string;
  exposure_location: MarketingPopupLocation;
  status: 'PUBLISHED' | string;
  display_order: number;
  created_at: string;
  updated_at: string;
};

// 서버는 게시 중이고, 노출 위치·언어가 맞고(또는 '전체'), 지금이 게시 기간 안인 팝업만 준다.
export const getActiveMarketingPopups = async (
  location: MarketingPopupLocation,
  lang: MarketingPopupLanguage,
) => {
  const response = await api.get<MarketingPopup[]>('/v1/marketing-popups/active', {
    params: { location, lang },
  });

  return response.data;
};
