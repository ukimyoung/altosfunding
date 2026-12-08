/**
 * 대기 건수 주기 확인 간격 (입출금 승인·문의하기 공통).
 * 해당 화면에서는 30초, 다른 화면에서는 60초, 브라우저 탭이 안 보이면 2분.
 * 탭으로 돌아오면 refetchOnWindowFocus로 바로 한 번 확인한다.
 */
export const pendingWatchInterval = (fast: boolean) => () =>
  typeof document !== 'undefined' && document.hidden ? 120_000 : fast ? 30_000 : 60_000;

export const pendingWatchOptions = (fast: boolean) => ({
  refetchInterval: pendingWatchInterval(fast),
  refetchIntervalInBackground: true,
  refetchOnWindowFocus: true,
  retry: false,
});
