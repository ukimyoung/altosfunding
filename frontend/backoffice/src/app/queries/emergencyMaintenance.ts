import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  getEmergencySettings,
  listEmergencyHistory,
  updateEmergencySettings,
} from '@/api/emergencyMaintenance';
import type { EmergencySettings, UpdateEmergencySettingsRequest } from '@/api/emergencyMaintenance';

export const emergencyQueryKeys = {
  all: ['admin', 'emergency-maintenance'] as const,
  settings: () => [...emergencyQueryKeys.all, 'settings'] as const,
  historyRoot: () => [...emergencyQueryKeys.all, 'history'] as const,
  history: (page: number, size: number) => [...emergencyQueryKeys.historyRoot(), page, size] as const,
};

export function useEmergencySettingsQuery() {
  return useQuery({
    queryKey: emergencyQueryKeys.settings(),
    queryFn: getEmergencySettings,
    // 다른 관리자가 바꿨을 수 있으니 탭에 돌아오면 다시 읽는다
    refetchOnWindowFocus: true,
  });
}

export function useEmergencyHistoryQuery(page: number, size: number) {
  return useQuery({
    queryKey: emergencyQueryKeys.history(page, size),
    queryFn: () => listEmergencyHistory({ page, size }),
    placeholderData: keepPreviousData,
  });
}

export function useUpdateEmergencySettingsMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: UpdateEmergencySettingsRequest) => updateEmergencySettings(payload),
    onSuccess: (data: EmergencySettings) => {
      queryClient.setQueryData(emergencyQueryKeys.settings(), data);
      void queryClient.invalidateQueries({ queryKey: emergencyQueryKeys.historyRoot() });
    },
  });
}
