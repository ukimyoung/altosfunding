import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  listCryptoNetworks,
  listCryptoNetworksHistory,
  updateCryptoNetworks,
} from '@/api/cryptoSettings';
import type { CryptoNetwork, UpdateCryptoNetworksRequest } from '@/api/cryptoSettings';

export const cryptoSettingsQueryKeys = {
  all: ['admin', 'crypto-settings'] as const,
  networks: () => [...cryptoSettingsQueryKeys.all, 'networks'] as const,
  historyRoot: () => [...cryptoSettingsQueryKeys.all, 'history'] as const,
  history: (page: number, size: number) => [...cryptoSettingsQueryKeys.historyRoot(), page, size] as const,
};

export function useCryptoNetworksQuery() {
  return useQuery({
    queryKey: cryptoSettingsQueryKeys.networks(),
    queryFn: listCryptoNetworks,
  });
}

export function useCryptoNetworksHistoryQuery(page: number, size: number, enabled = true) {
  return useQuery({
    queryKey: cryptoSettingsQueryKeys.history(page, size),
    queryFn: () => listCryptoNetworksHistory({ page, size }),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useUpdateCryptoNetworksMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: UpdateCryptoNetworksRequest) => updateCryptoNetworks(payload),
    onSuccess: (data: CryptoNetwork[]) => {
      queryClient.setQueryData(cryptoSettingsQueryKeys.networks(), data);
      void queryClient.invalidateQueries({ queryKey: cryptoSettingsQueryKeys.historyRoot() });
    },
  });
}
