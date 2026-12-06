import type { ReactNode } from 'react';
import { useCan } from '../queries/permissions';

/**
 * 권한이 있을 때만 children을 그린다. 버튼·메뉴·탭을 숨길 때 쓴다.
 *   <Can perm="wallet_tx.approve"><button>승인</button></Can>
 * any를 주면 그중 하나만 있어도 보인다. fallback은 권한이 없을 때 대신 그릴 것.
 */
export function Can({ perm, any, fallback = null, children }: { perm?: string; any?: string[]; fallback?: ReactNode; children: ReactNode }) {
  const { can, canAny } = useCan();
  const allowed = (perm ? can(perm) : true) && (any ? canAny(any) : true);
  return <>{allowed ? children : fallback}</>;
}
