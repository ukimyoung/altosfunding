import { useCallback, useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { SERVICE_PAUSED_EVENT } from '@/api/axios';
import { getServiceStatus } from '@/api/serviceStatus';
import type { ServiceFeature } from '@/api/serviceStatus';
import { useLocale } from '@/app/i18n/LocaleContext';

export const serviceStatusQueryKey = ['service-status'] as const;

const FEATURE_KEY = {
  purchase: 'purchase_enabled',
  deposit: 'deposit_enabled',
  withdraw: 'withdraw_enabled',
} as const;

/**
 * 긴급 점검 상태. 서버 부담을 줄이려고 주기 확인은 하지 않는다 (2026-12-09 사용자 결정).
 * 화면에 들어올 때, 다른 탭에서 돌아올 때, 버튼을 누를 때(check), 서버가 service_paused로 거절했을 때만 다시 읽는다.
 * 읽지 못하면 막지 않는다 (서버가 다시 검사한다).
 */
export function useServiceStatus(feature: ServiceFeature) {
  const { locale } = useLocale();
  const query = useQuery({
    queryKey: serviceStatusQueryKey,
    queryFn: getServiceStatus,
    staleTime: 0,
    refetchOnMount: 'always',
    refetchOnWindowFocus: 'always',
    refetchInterval: false,
    retry: false,
  });
  const { refetch } = query;

  useEffect(() => {
    const onPaused = () => void refetch();
    window.addEventListener(SERVICE_PAUSED_EVENT, onPaused);
    return () => window.removeEventListener(SERVICE_PAUSED_EVENT, onPaused);
  }, [refetch]);

  const data = query.data;
  const paused = data ? !data[FEATURE_KEY[feature]] : false;
  const message = data ? (locale === 'ko' ? data.message_ko : data.message_en) : '';

  /** 버튼을 누를 때 최신 상태를 읽는다. 열려 있으면 true. */
  const check = useCallback(async () => {
    const result = await refetch();
    if (!result.data) return true;
    return Boolean(result.data[FEATURE_KEY[feature]]);
  }, [refetch, feature]);

  return { paused, message, check };
}
