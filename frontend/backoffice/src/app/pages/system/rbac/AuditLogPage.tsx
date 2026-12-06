// 시스템 > 감사 로그 — 관리자 작업 기록 (변경 요청·다운로드·회원 상세 조회·권한 거부).
// 3개월이 지난 기록은 Worker가 보관 테이블로 옮기며 '보관 기록'에서 조회한다 (삭제하지 않음).
// Core: GET /api/v1/admin/audit-logs
import { useEffect, useMemo, useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Archive, Search } from 'lucide-react';
import { formatKst } from '../../../../api/affiliate';
import { AUDIT_RESULT_LABEL, getPermissionCatalog, listAdmins, listAuditLogs } from '../../../../api/adminRbac';
import type { AuditLogItem } from '../../../../api/adminRbac';
import { useCan } from '../../../queries/permissions';
import { Btn, Modal, PageHeader, Pager, Pill, personLabel, useRbacTheme } from './ui';
import { usePermissionLabels } from './RolePermissionPage';

const RESULT_TONE: Record<string, 'ok' | 'danger' | 'warn' | 'muted'> = { ALLOWED: 'ok', DENIED: 'danger', WOULD_DENY: 'warn', ERROR: 'danger' };

/** 'YYYY-MM-DD'(KST) → 그날 0시 KST ISO. next면 다음 날 0시 */
const kstDay = (d: string, next = false) => {
  if (!d) return undefined;
  const base = new Date(`${d}T00:00:00+09:00`);
  if (next) base.setUTCDate(base.getUTCDate() + 1);
  return base.toISOString();
};

export function AuditLogPage() {
  const { t, card, field, th, td } = useRbacTheme();
  const { can } = useCan();
  const [archived, setArchived] = useState(false);
  const [result, setResult] = useState('');
  const [permission, setPermission] = useState('');
  const [actorId, setActorId] = useState('');
  const [keywordInput, setKeywordInput] = useState('');
  const [keyword, setKeyword] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<AuditLogItem | null>(null);

  useEffect(() => {
    const id = setTimeout(() => setKeyword(keywordInput.trim()), 300);
    return () => clearTimeout(id);
  }, [keywordInput]);
  useEffect(() => setPage(1), [archived, result, permission, actorId, keyword, dateFrom, dateTo]);

  const catalogQuery = useQuery({ queryKey: ['admin', 'rbac', 'catalog'], queryFn: getPermissionCatalog, staleTime: Infinity, enabled: can('admin_role.view'), retry: false });
  const adminsQuery = useQuery({ queryKey: ['admin', 'rbac', 'admins', '', ''], queryFn: () => listAdmins(), enabled: can('admin_account.view'), retry: false });
  const labels = usePermissionLabels(catalogQuery.data);
  const params = { archived, result, permission, actor_id: actorId, keyword, date_from: kstDay(dateFrom), date_to: kstDay(dateTo, true), page, size: 50 };
  const logsQuery = useQuery({ queryKey: ['admin', 'rbac', 'audit-logs', params], queryFn: () => listAuditLogs(params), placeholderData: keepPreviousData });
  const items = logsQuery.data?.items ?? [];

  const resourceOptions = useMemo(() => catalogQuery.data?.resources.map((r) => ({ value: `${r.key}.`, label: `${r.section} · ${r.label}` })) ?? [], [catalogQuery.data]);

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: 'calc(100vh - 52px)', fontFamily: "'Noto Sans KR',sans-serif" }}>
      <PageHeader
        title="감사 로그"
        description="관리자가 바꾸거나 실행한 작업, 다운로드, 회원 상세 조회, 권한 밖 요청을 기록합니다. 기록은 수정·삭제할 수 없고, 3개월이 지나면 보관 기록으로 옮겨집니다."
      />

      <div style={{ ...card, padding: '14px 18px', marginBottom: 16, display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', borderRadius: 8, border: `1px solid ${t.border2}`, overflow: 'hidden' }}>
          {[false, true].map((v) => (
            <button key={String(v)} type="button" onClick={() => setArchived(v)}
              style={{ height: 36, padding: '0 14px', border: 'none', cursor: 'pointer', fontSize: 12, fontWeight: 600, fontFamily: 'inherit', background: archived === v ? t.accent : t.surface, color: archived === v ? '#fff' : t.textSec, display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              {v && <Archive size={13} />}{v ? '보관 기록 (3개월 지남)' : '최근 3개월'}
            </button>
          ))}
        </div>
        <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} style={{ ...field, width: 140 }} title="시작일 (GMT+9)" />
        <span style={{ color: t.textHint }}>~</span>
        <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} style={{ ...field, width: 140 }} title="종료일 (GMT+9)" />
        <select value={result} onChange={(e) => setResult(e.target.value)} style={{ ...field, width: 150 }}>
          <option value="">전체 결과</option>
          {Object.entries(AUDIT_RESULT_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        {resourceOptions.length > 0 && (
          <select value={permission} onChange={(e) => setPermission(e.target.value)} style={{ ...field, width: 220 }}>
            <option value="">전체 메뉴</option>
            {resourceOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        )}
        {(adminsQuery.data?.length ?? 0) > 0 && (
          <select value={actorId} onChange={(e) => setActorId(e.target.value)} style={{ ...field, width: 200 }}>
            <option value="">전체 관리자</option>
            {adminsQuery.data!.map((a) => <option key={a.user_id} value={a.user_id}>{a.name ?? a.email}</option>)}
          </select>
        )}
        <div style={{ position: 'relative', width: 240 }}>
          <Search size={14} color={t.textHint} style={{ position: 'absolute', left: 11, top: 12 }} />
          <input value={keywordInput} onChange={(e) => setKeywordInput(e.target.value)} placeholder="경로·대상 ID·IP 검색" style={{ ...field, paddingLeft: 32 }} />
        </div>
      </div>

      <div style={{ ...card, padding: '4px 0 14px' }}>
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 1080 }}>
            <thead>
              <tr>{['시각 (GMT+9)', '관리자', '작업(권한)', '요청', '대상', '결과', 'IP'].map((h) => <th key={h} style={{ ...th, padding: '12px 14px' }}>{h}</th>)}</tr>
            </thead>
            <tbody>
              {items.map((r) => (
                <tr key={r.id} onClick={() => setDetail(r)} style={{ cursor: 'pointer' }}>
                  <td style={{ ...td, padding: '10px 14px', whiteSpace: 'nowrap', color: t.textSec }}>{formatKst(r.created_at, true)}</td>
                  <td style={{ ...td, padding: '10px 14px' }}>
                    <div>{r.actor ? (r.actor.name ?? r.actor.email) : '-'}</div>
                    {r.role_name && <div style={{ fontSize: 11, color: t.textHint, marginTop: 2 }}>{r.role_name}</div>}
                  </td>
                  <td style={{ ...td, padding: '10px 14px', maxWidth: 240 }}>
                    <div>{r.permission_key ? (labels.get(r.permission_key)?.label ?? r.permission_key) : '-'}</div>
                    {r.permission_key && labels.size > 0 && <div style={{ fontSize: 11, color: t.textHint, fontFamily: "'DM Mono',monospace", marginTop: 2 }}>{r.permission_key}</div>}
                  </td>
                  <td style={{ ...td, padding: '10px 14px', fontFamily: "'DM Mono',monospace", fontSize: 11, maxWidth: 320, wordBreak: 'break-all' }}>
                    <b style={{ color: r.method === 'GET' ? t.textSec : t.accent }}>{r.method}</b> {r.path}
                  </td>
                  <td style={{ ...td, padding: '10px 14px', fontSize: 11, color: t.textSec, maxWidth: 160, wordBreak: 'break-all' }}>{r.target_type ? `${r.target_type} ${r.target_id ?? ''}` : (r.target_id ?? '-')}</td>
                  <td style={{ ...td, padding: '10px 14px', whiteSpace: 'nowrap' }}>
                    <Pill tone={RESULT_TONE[r.result] ?? 'muted'}>{AUDIT_RESULT_LABEL[r.result] ?? r.result}</Pill>
                    {r.status_code != null && <span style={{ fontSize: 11, color: t.textHint, marginLeft: 6 }}>{r.status_code}</span>}
                  </td>
                  <td style={{ ...td, padding: '10px 14px', fontSize: 11, color: t.textSec, whiteSpace: 'nowrap' }}>{r.ip ?? '-'}</td>
                </tr>
              ))}
              {!logsQuery.isLoading && items.length === 0 && (
                <tr><td colSpan={7} style={{ ...td, textAlign: 'center', color: t.textHint, padding: 40 }}>기록이 없습니다.</td></tr>
              )}
            </tbody>
          </table>
        </div>
        {logsQuery.data && <div style={{ padding: '0 18px' }}><Pager page={page} pages={logsQuery.data.pages} total={logsQuery.data.total} onPage={setPage} /></div>}
      </div>

      {detail && (
        <Modal title={`감사 로그 #${detail.id}`} width={640} onClose={() => setDetail(null)} footer={<Btn kind="secondary" onClick={() => setDetail(null)}>닫기</Btn>}>
          <div style={{ display: 'grid', gridTemplateColumns: '110px 1fr', rowGap: 8, columnGap: 12, fontSize: 12, color: t.text }}>
            {([
              ['시각', `${formatKst(detail.created_at, true)} (GMT+9)`],
              ['관리자', personLabel(detail.actor)],
              ['역할', detail.role_name ?? '-'],
              ['권한', detail.permission_key ? `${labels.get(detail.permission_key)?.label ?? ''} ${detail.permission_key}` : '-'],
              ['요청', `${detail.method} ${detail.path}`],
              ['대상', detail.target_type ? `${detail.target_type} ${detail.target_id ?? ''}` : (detail.target_id ?? '-')],
              ['결과', `${AUDIT_RESULT_LABEL[detail.result] ?? detail.result}${detail.status_code != null ? ` (HTTP ${detail.status_code})` : ''} · 모드 ${detail.mode}`],
              ['IP', detail.ip ?? '-'],
              ['브라우저', detail.user_agent ?? '-'],
            ] as const).map(([k, v]) => (
              <div key={k} style={{ display: 'contents' }}>
                <span style={{ color: t.textSec }}>{k}</span>
                <span style={{ wordBreak: 'break-all' }}>{v}</span>
              </div>
            ))}
          </div>
          {detail.detail && (
            <pre style={{ marginTop: 14, padding: 12, borderRadius: 8, background: t.surface2, color: t.text, fontSize: 11, maxHeight: 240, overflow: 'auto', whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}>
              {JSON.stringify(detail.detail, null, 2)}
            </pre>
          )}
        </Modal>
      )}
    </div>
  );
}
