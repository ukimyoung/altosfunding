import { useCallback, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { getMyPermissions } from '@/api/adminRbac';

export const myPermissionsQueryKey = ['admin', 'me', 'permissions'] as const;

/** 로그인한 관리자의 역할·권한 키 (/admin/me/permissions). 역할이 바뀌면 1분 안에 다시 받는다. */
export function useMyPermissionsQuery() {
  return useQuery({
    queryKey: myPermissionsQueryKey,
    queryFn: getMyPermissions,
    staleTime: 60_000,
    refetchInterval: 5 * 60_000,
    retry: false,
  });
}

/**
 * 권한 확인 훅. can('wallet_tx.approve')처럼 쓴다.
 * 권한을 아직 못 받았으면(ready=false) 모든 키가 false다.
 */
export function useCan() {
  const { data, isLoading, isError } = useMyPermissionsQuery();
  const keys = useMemo(() => new Set(data?.permissions ?? []), [data]);
  const can = useCallback((key: string) => keys.has(key), [keys]);
  const canAny = useCallback((list: string[]) => list.some((k) => keys.has(k)), [keys]);
  return { can, canAny, ready: Boolean(data), isLoading, isError, me: data ?? null };
}
