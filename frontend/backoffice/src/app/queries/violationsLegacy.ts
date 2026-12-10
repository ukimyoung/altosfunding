// (미사용) 기존 서버 /v1/admin/violation-accounts용 규정 위반 이력 화면. Core에는 이 API가 없다.
// 2026-12-10 재설계(ViolationHistoryPage, Core /admin/violation-history)로 교체. 삭제하지 않고 남겨 둔다.
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { listViolationAccounts } from '@/api/violationLegacy';
import type { ListViolationAccountsParams } from '@/api/violationLegacy';

export const legacyViolationQueryKeys = {
  all: ['admin', 'violations-legacy'] as const,
  list: (params: ListViolationAccountsParams) =>
    [...legacyViolationQueryKeys.all, 'list', params] as const,
};

export function useListViolationAccountsQuery(params: ListViolationAccountsParams) {
  return useQuery({
    queryKey: legacyViolationQueryKeys.list(params),
    queryFn: () => listViolationAccounts(params),
    placeholderData: keepPreviousData,
  });
}
