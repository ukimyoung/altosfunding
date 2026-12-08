import { useQuery } from '@tanstack/react-query';
import {
  getActiveMarketingPopups,
  type MarketingPopupLanguage,
  type MarketingPopupLocation,
} from '@/api/marketingPopups';

export const marketingPopupsQueryKey = ['marketing-popups', 'active'] as const;

export function useActiveMarketingPopupsQuery(
  location: MarketingPopupLocation,
  lang: MarketingPopupLanguage,
) {
  return useQuery({
    queryKey: [...marketingPopupsQueryKey, location, lang] as const,
    queryFn: () => getActiveMarketingPopups(location, lang),
    retry: false,
  });
}
