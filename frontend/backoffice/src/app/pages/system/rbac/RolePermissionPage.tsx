// 시스템 > 권한 관리 — 역할 목록 + Permission Matrix(역할별 권한 체크) + 변경 이력.
// Core: /api/v1/admin/permissions·roles·roles/{id}/permissions·roles/{id}/history
import { Fragment, useCallback, useEffect, useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Copy, Lock, Pencil, Plus, RotateCcw, Save, ShieldCheck, Trash2, TriangleAlert } from 'lucide-react';
import axios from 'axios';
import { Toast } from '../../../components/shared/Toast';
import { apiErrorMessage, formatKst } from '../../../../api/affiliate';
import {
  HISTORY_EVENT_LABEL, createRole, deleteRole, getPermissionCatalog, getRole, listRoleHistory, listRoles,
  saveRolePermissions, updateRole,
} from '../../../../api/adminRbac';
import type { AdminRole, PermissionCatalog, RoleHistoryItem } from '../../../../api/adminRbac';
import { useCan } from '../../../queries/permissions';
import { Btn, Modal, PageHeader, Pager, Pill, ReasonModal, personLabel, useRbacTheme } from './ui';

type ToastState = { message: string; type: 'success' | 'warning' } | null;

const rolesKey = ['admin', 'rbac', 'roles'] as const;

/** 권한 키 → '회원 목록·상세 · 조회' 같은 화면 문구 */
export function usePermissionLabels(catalog: PermissionCatalog | undefined) {
  return useMemo(() => {
    const map = new Map<string, { label: string; sensitive: boolean }>();
    if (!catalog) return map;
    const actions = new Map(catalog.actions.map((a) => [a.key, a.label]));
    for (const r of catalog.resources) {
      for (const p of r.permissions) map.set(p.key, { label: `${r.label} · ${actions.get(p.action) ?? p.action}`, sensitive: p.sensitive });
    }
    return map;
  }, [catalog]);
}

export function RolePermissionPage() {
  const { t, card } = useRbacTheme();
  const { can, me } = useCan();
  const queryClient = useQueryClient();
  const [toast, setToast] = useState<ToastState>(null);
  const showToast = useCallback((message: string, type: 'success' | 'warning' = 'success') => setToast({ message, type }), []);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tab, setTab] = useState<'matrix' | 'history'>('matrix');
  const [createOpen, setCreateOpen] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const catalogQuery = useQuery({ queryKey: ['admin', 'rbac', 'catalog'], queryFn: getPermissionCatalog, staleTime: Infinity });
  const rolesQuery = useQuery({ queryKey: rolesKey, queryFn: listRoles });
  const roles = useMemo(() => rolesQuery.data ?? [], [rolesQuery.data]);

  useEffect(() => {
    if (!selectedId && roles.length) setSelectedId(roles[0].id);
    if (selectedId && rolesQuery.isSuccess && !roles.some((r) => r.id === selectedId)) setSelectedId(roles[0]?.id ?? null);
  }, [roles, rolesQuery.isSuccess, selectedId]);

  const roleQuery = useQuery({ queryKey: [...rolesKey, 'detail', selectedId], queryFn: () => getRole(selectedId as string), enabled: !!selectedId });
  const role = roleQuery.data;

  const refresh = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: rolesKey });
    await queryClient.invalidateQueries({ queryKey: ['admin', 'rbac', 'history'] });
  }, [queryClient]);

  const ownRole = !!role && me?.role?.id === role.id;
  const locked = !!role && (role.is_system || ownRole);
  const lockReason = !role ? '' : role.is_system ? '슈퍼관리자 역할은 모든 권한을 가지며 바꿀 수 없습니다.' : ownRole ? '내가 속한 역할은 내가 바꿀 수 없습니다. 다른 슈퍼관리자에게 요청하세요.' : '';

  const run = (job: Promise<unknown>, ok: string, after?: () => void) => {
    setBusy(true);
    job
      .then(async () => { showToast(ok); after?.(); await refresh(); })
      .catch((e) => showToast(apiErrorMessage(e, '처리하지 못했습니다.'), 'warning'))
      .finally(() => setBusy(false));
  };

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: 'calc(100vh - 52px)', fontFamily: "'Noto Sans KR',sans-serif" }}>
      <PageHeader
        title="권한 관리"
        description="역할마다 볼 수 있는 메뉴와 할 수 있는 작업을 정합니다. 관리자는 역할 하나를 가지며, 역할 권한을 바꾸면 그 역할의 모든 관리자에게 바로 적용됩니다."
        actions={can('admin_role.create') ? <Btn onClick={() => setCreateOpen(true)}><Plus size={15} />역할 추가</Btn> : undefined}
      />
      {me?.mode === 'shadow' && (
        <div style={{ ...card, padding: '12px 16px', marginBottom: 16, background: t.warnBg, border: 'none', color: t.warn, fontSize: 12, display: 'flex', gap: 8, alignItems: 'center' }}>
          <TriangleAlert size={15} />
          지금은 점검 모드(shadow)입니다. 메뉴는 권한대로 보이지만, 서버는 권한 밖 요청을 아직 막지 않고 감사 로그에 '권한 밖(기록만)'으로 남깁니다.
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: '280px 1fr', gap: 20, alignItems: 'start' }}>
        <div style={{ ...card, padding: 10 }}>
          {roles.map((r) => {
            const active = r.id === selectedId;
            return (
              <button key={r.id} type="button" onClick={() => { setSelectedId(r.id); setTab('matrix'); }}
                style={{ width: '100%', textAlign: 'left', padding: '11px 12px', borderRadius: 10, border: 'none', cursor: 'pointer', marginBottom: 2, background: active ? t.accentBg : 'transparent', fontFamily: 'inherit' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span style={{ flex: 1, fontSize: 13, fontWeight: 600, color: active ? t.accent : t.text }}>{r.name}</span>
                  {r.is_system && <Lock size={12} color={t.textHint} />}
                  {!r.is_active && <Pill tone="muted">비활성</Pill>}
                </div>
                <div style={{ fontSize: 11, color: t.textHint, marginTop: 3 }}>관리자 {r.admin_count}명{me?.role?.id === r.id ? ' · 내 역할' : ''}</div>
              </button>
            );
          })}
          {rolesQuery.isLoading && <div style={{ padding: 16, fontSize: 12, color: t.textHint }}>불러오는 중</div>}
        </div>

        <div style={card}>
          {role ? (
            <>
              <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12, marginBottom: 16 }}>
                <div style={{ width: 38, height: 38, borderRadius: 10, background: t.accentBg, color: t.accent, display: 'flex', alignItems: 'center', justifyContent: 'center' }}><ShieldCheck size={18} /></div>
                <div style={{ flex: 1 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span style={{ fontSize: 17, fontWeight: 600, color: t.text }}>{role.name}</span>
                    {role.is_system && <Pill tone="accent"><Lock size={10} />시스템 역할</Pill>}
                    {!role.is_active && <Pill tone="danger">비활성</Pill>}
                  </div>
                  <div style={{ fontSize: 12, color: t.textSec, marginTop: 4 }}>{role.description || '설명 없음'}</div>
                  <div style={{ fontSize: 11, color: t.textHint, marginTop: 4 }}>
                    관리자 {role.admin_count}명 · 권한 {role.permissions?.length ?? 0}개 · v{role.version}
                    {role.updated_at ? ` · 마지막 변경 ${formatKst(role.updated_at)} ${role.updated_by ? personLabel(role.updated_by) : ''}` : ''}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 6 }}>
                  {can('admin_role.update') && !locked && <Btn small kind="secondary" onClick={() => setEditOpen(true)}><Pencil size={13} />정보 수정</Btn>}
                  {can('admin_role.delete') && !locked && (
                    <Btn small kind="danger" onClick={() => setDeleteOpen(true)} disabled={role.admin_count > 0}
                      title={role.admin_count > 0 ? '이 역할을 가진 관리자가 있어 삭제할 수 없습니다.' : undefined}><Trash2 size={13} />삭제</Btn>
                  )}
                </div>
              </div>

              <div style={{ display: 'flex', gap: 4, borderBottom: `1px solid ${t.border}`, marginBottom: 16 }}>
                {([['matrix', '권한 설정'], ['history', '변경 이력']] as const).map(([k, l]) => (
                  <button key={k} type="button" onClick={() => setTab(k)} style={{ padding: '8px 14px', border: 'none', background: 'transparent', cursor: 'pointer', fontSize: 13, fontWeight: tab === k ? 600 : 400, color: tab === k ? t.accent : t.textSec, borderBottom: `2px solid ${tab === k ? t.accent : 'transparent'}`, marginBottom: -1, fontFamily: 'inherit' }}>{l}</button>
                ))}
              </div>

              {tab === 'matrix' && catalogQuery.data && (
                <PermissionMatrix
                  key={`${role.id}:${role.version}`}
                  role={role}
                  catalog={catalogQuery.data}
                  editable={can('admin_role.update') && !locked}
                  lockReason={can('admin_role.update') ? lockReason : '권한을 바꾸려면 권한 관리 수정 권한이 필요합니다.'}
                  myKeys={me?.permissions ?? []}
                  onSaved={async (msg) => { showToast(msg); await refresh(); }}
                  onError={(msg) => showToast(msg, 'warning')}
                />
              )}
              {tab === 'history' && <RoleHistoryTable roleId={role.id} catalog={catalogQuery.data} />}
            </>
          ) : (
            <div style={{ padding: 40, textAlign: 'center', fontSize: 13, color: t.textHint }}>{rolesQuery.isLoading ? '불러오는 중' : '역할을 선택하세요.'}</div>
          )}
        </div>
      </div>

      {createOpen && (
        <RoleFormModal
          mode="create"
          roles={roles}
          busy={busy}
          onClose={() => setCreateOpen(false)}
          onSubmit={(v) => {
            setBusy(true);
            createRole({ name: v.name, description: v.description || null, copy_from: v.copyFrom || null, permissions: v.copyFrom ? undefined : [], reason: v.reason })
              .then(async (created) => { showToast('역할을 추가했습니다.'); setCreateOpen(false); await refresh(); setSelectedId(created.id); })
              .catch((e) => showToast(apiErrorMessage(e, '역할을 추가하지 못했습니다.'), 'warning'))
              .finally(() => setBusy(false));
          }}
        />
      )}
      {editOpen && role && (
        <RoleFormModal
          mode="edit"
          role={role}
          roles={roles}
          busy={busy}
          onClose={() => setEditOpen(false)}
          onSubmit={(v) => run(
            updateRole(role.id, { name: v.name, description: v.description || null, is_active: v.isActive, version: role.version, reason: v.reason }),
            '역할 정보를 저장했습니다.', () => setEditOpen(false),
          )}
        />
      )}
      {deleteOpen && role && (
        <ReasonModal title="역할 삭제" confirmLabel="삭제" danger busy={busy} onClose={() => setDeleteOpen(false)}
          onConfirm={(reason) => run(deleteRole(role.id, reason), '역할을 삭제했습니다.', () => { setDeleteOpen(false); setSelectedId(null); })}>
          <b style={{ color: t.text }}>{role.name}</b> 역할을 삭제합니다. 삭제한 역할은 되돌릴 수 없고, 변경 이력에는 남습니다.
        </ReasonModal>
      )}
      {toast && <Toast message={toast.message} type={toast.type} dark={t.dark} onDone={() => setToast(null)} />}
    </div>
  );
}

function PermissionMatrix({
  role, catalog, editable, lockReason, myKeys, onSaved, onError,
}: {
  role: AdminRole; catalog: PermissionCatalog; editable: boolean; lockReason: string; myKeys: string[];
  onSaved: (msg: string) => void; onError: (msg: string) => void;
}) {
  const { t, th, td } = useRbacTheme();
  const original = useMemo(() => new Set(role.permissions ?? []), [role.permissions]);
  const [keys, setKeys] = useState<Set<string>>(() => new Set(role.permissions ?? []));
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const mine = useMemo(() => new Set(myKeys), [myKeys]);
  const labels = usePermissionLabels(catalog);

  const added = [...keys].filter((k) => !original.has(k)).sort();
  const removed = [...original].filter((k) => !keys.has(k)).sort();
  const dirty = added.length + removed.length > 0;

  // 조회 없이 다른 작업은 할 수 없다: 다른 칸을 켜면 조회도 켜고, 조회를 끄면 그 줄을 모두 끈다.
  const toggle = (resource: string, key: string, action: string) => {
    setKeys((prev) => {
      const next = new Set(prev);
      const view = `${resource}.view`;
      if (next.has(key)) {
        next.delete(key);
        if (action === 'view') for (const k of [...next]) if (k.startsWith(`${resource}.`) && mine.has(k)) next.delete(k);
      } else {
        next.add(key);
        if (action !== 'view' && mine.has(view)) next.add(view);
      }
      return next;
    });
  };
  const toggleRow = (resourceKeys: string[], on: boolean) => {
    setKeys((prev) => {
      const next = new Set(prev);
      for (const k of resourceKeys) if (mine.has(k)) (on ? next.add(k) : next.delete(k));
      return next;
    });
  };

  const save = (reason: string) => {
    setSaving(true);
    saveRolePermissions(role.id, { permissions: [...keys], version: role.version, reason })
      .then((res) => { setConfirmOpen(false); onSaved(`권한을 저장했습니다. (추가 ${res.added.length}개, 제거 ${res.removed.length}개)`); })
      .catch((e) => {
        if (axios.isAxiosError(e) && e.response?.status === 409) {
          setConfirmOpen(false);
          onSaved('다른 관리자가 먼저 바꿨습니다. 최신 내용으로 다시 불러왔습니다.');
          return;
        }
        onError(apiErrorMessage(e, '권한을 저장하지 못했습니다.'));
      })
      .finally(() => setSaving(false));
  };

  const sections: { section: string; resources: PermissionCatalog['resources'] }[] = [];
  for (const r of catalog.resources) {
    const last = sections[sections.length - 1];
    if (last && last.section === r.section) last.resources.push(r);
    else sections.push({ section: r.section, resources: [r] });
  }
  const sensitiveAdded = added.filter((k) => labels.get(k)?.sensitive);

  return (
    <div>
      {!editable && lockReason && (
        <div style={{ padding: '10px 12px', borderRadius: 9, background: t.surface2, color: t.textSec, fontSize: 12, marginBottom: 12, display: 'flex', gap: 8, alignItems: 'center' }}>
          <Lock size={13} />{lockReason}
        </div>
      )}
      <div style={{ display: 'flex', gap: 14, fontSize: 11, color: t.textHint, marginBottom: 10, alignItems: 'center' }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}><span style={{ width: 8, height: 8, borderRadius: 2, background: t.danger }} />민감 권한(돈·개인정보·권한 관리)</span>
        <span>· 다른 작업을 켜면 조회가 함께 켜집니다</span>
        <span>· 내가 가지지 않은 권한은 바꿀 수 없습니다</span>
      </div>
      <div style={{ overflow: 'auto', maxHeight: 'calc(100vh - 380px)', border: `1px solid ${t.border}`, borderRadius: 10 }}>
        <table style={{ width: '100%', borderCollapse: 'separate', borderSpacing: 0, minWidth: 820 }}>
          <thead style={{ position: 'sticky', top: 0, zIndex: 1 }}>
            <tr>
              <th style={{ ...th, width: 260 }}>메뉴 / 기능</th>
              {catalog.actions.map((a) => <th key={a.key} style={{ ...th, textAlign: 'center', width: 76 }}>{a.label}</th>)}
              <th style={{ ...th, textAlign: 'center', width: 60 }}>전체</th>
            </tr>
          </thead>
          <tbody>
            {sections.map((s) => (
              <Fragment key={s.section}>
                <tr><td colSpan={catalog.actions.length + 2} style={{ ...td, padding: '8px 12px', fontSize: 11, fontWeight: 700, color: t.textSec, background: t.surface2 }}>{s.section}</td></tr>
                {s.resources.map((r) => {
                  const rowKeys = r.permissions.map((p) => p.key);
                  const allOn = rowKeys.every((k) => keys.has(k));
                  const rowEditable = editable && rowKeys.some((k) => mine.has(k));
                  return (
                    <tr key={r.key}>
                      <td style={{ ...td, fontWeight: 500 }}>{r.label}</td>
                      {catalog.actions.map((a) => {
                        const p = r.permissions.find((x) => x.action === a.key);
                        if (!p) return <td key={a.key} style={{ ...td, textAlign: 'center', color: t.textHint }}>–</td>;
                        const on = keys.has(p.key);
                        const changed = on !== original.has(p.key);
                        const cellEditable = editable && mine.has(p.key);
                        return (
                          <td key={a.key} style={{ ...td, textAlign: 'center', background: changed ? t.accentBg : undefined }}>
                            <label title={labels.get(p.key)?.label} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, cursor: cellEditable ? 'pointer' : 'not-allowed' }}>
                              <input type="checkbox" checked={on} disabled={!cellEditable} onChange={() => toggle(r.key, p.key, a.key)}
                                style={{ width: 15, height: 15, accentColor: p.sensitive ? t.danger : t.accent, cursor: 'inherit' }} />
                              {p.sensitive && <span style={{ width: 6, height: 6, borderRadius: 2, background: t.danger }} />}
                            </label>
                          </td>
                        );
                      })}
                      <td style={{ ...td, textAlign: 'center' }}>
                        <input type="checkbox" checked={allOn} disabled={!rowEditable} onChange={() => toggleRow(rowKeys, !allOn)}
                          style={{ width: 15, height: 15, accentColor: t.accent, cursor: rowEditable ? 'pointer' : 'not-allowed' }} />
                      </td>
                    </tr>
                  );
                })}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
      {editable && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 14 }}>
          <span style={{ flex: 1, fontSize: 12, color: dirty ? t.accent : t.textHint }}>
            {dirty ? `저장하지 않은 변경: 추가 ${added.length}개, 제거 ${removed.length}개` : '바뀐 내용이 없습니다.'}
          </span>
          <Btn kind="secondary" disabled={!dirty} onClick={() => setKeys(new Set(original))}><RotateCcw size={14} />되돌리기</Btn>
          <Btn disabled={!dirty} onClick={() => setConfirmOpen(true)}><Save size={14} />저장</Btn>
        </div>
      )}
      {confirmOpen && (
        <ReasonModal title={`'${role.name}' 권한 저장`} confirmLabel="저장" busy={saving} onClose={() => setConfirmOpen(false)} onConfirm={save}>
          <div>이 역할의 관리자 <b style={{ color: t.text }}>{role.admin_count}명</b>에게 바로 적용됩니다.</div>
          <ChangeList title="추가" color={t.ok} keys={added} labels={labels} />
          <ChangeList title="제거" color={t.danger} keys={removed} labels={labels} />
          {sensitiveAdded.length > 0 && (
            <div style={{ marginTop: 10, padding: '8px 10px', borderRadius: 8, background: t.dangerBg, color: t.danger, fontSize: 12 }}>
              민감 권한 {sensitiveAdded.length}개를 추가합니다. 꼭 필요한지 확인하세요.
            </div>
          )}
        </ReasonModal>
      )}
    </div>
  );
}

function ChangeList({ title, color, keys, labels }: { title: string; color: string; keys: string[]; labels: Map<string, { label: string; sensitive: boolean }> }) {
  if (!keys.length) return null;
  return (
    <div style={{ marginTop: 10 }}>
      <div style={{ fontSize: 12, fontWeight: 600, color }}>{title} {keys.length}개</div>
      <ul style={{ margin: '4px 0 0', paddingLeft: 18, fontSize: 12, maxHeight: 120, overflowY: 'auto' }}>
        {keys.map((k) => <li key={k}>{labels.get(k)?.label ?? k}{labels.get(k)?.sensitive ? ' ⚠' : ''}</li>)}
      </ul>
    </div>
  );
}

export function RoleHistoryTable({ roleId, userId, catalog }: { roleId?: string; userId?: string; catalog?: PermissionCatalog }) {
  const { t, th, td } = useRbacTheme();
  const [page, setPage] = useState(1);
  const labels = usePermissionLabels(catalog);
  const query = useQuery({
    queryKey: ['admin', 'rbac', 'history', roleId ?? null, userId ?? null, page],
    queryFn: () => listRoleHistory({ role_id: roleId, user_id: userId, page, size: 20 }),
  });
  const items = query.data?.items ?? [];
  return (
    <div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 720 }}>
          <thead><tr>{['시각 (GMT+9)', '구분', '내용', '변경자', '사유'].map((h) => <th key={h} style={th}>{h}</th>)}</tr></thead>
          <tbody>
            {items.map((h) => (
              <tr key={h.id}>
                <td style={{ ...td, whiteSpace: 'nowrap', color: t.textSec }}>{formatKst(h.created_at)}</td>
                <td style={{ ...td, whiteSpace: 'nowrap' }}><Pill tone={h.event.includes('DELETED') || h.event.includes('REVOKED') ? 'danger' : 'accent'}>{HISTORY_EVENT_LABEL[h.event] ?? h.event}</Pill></td>
                <td style={{ ...td, maxWidth: 420 }}><HistoryDetail item={h} labels={labels} /></td>
                <td style={{ ...td, color: t.textSec, whiteSpace: 'nowrap' }}>{personLabel(h.actor)}</td>
                <td style={{ ...td, color: t.textSec, maxWidth: 240 }}>{h.reason}</td>
              </tr>
            ))}
            {!query.isLoading && items.length === 0 && (
              <tr><td colSpan={5} style={{ ...td, textAlign: 'center', color: t.textHint, padding: 32 }}>변경 이력이 없습니다.</td></tr>
            )}
          </tbody>
        </table>
      </div>
      {query.data && query.data.pages > 1 && <Pager page={page} pages={query.data.pages} total={query.data.total} onPage={setPage} />}
    </div>
  );
}

function HistoryDetail({ item, labels }: { item: RoleHistoryItem; labels: Map<string, { label: string; sensitive: boolean }> }) {
  const { t } = useRbacTheme();
  const name = (k: string) => labels.get(k)?.label ?? k;
  const lines: string[] = [];
  if (item.target_user) lines.push(`대상: ${personLabel(item.target_user)}`);
  if (item.event === 'ADMIN_ROLE_CHANGED') lines.push(`역할: ${String(item.before?.role ?? '없음')} → ${String(item.after?.role ?? '-')}`);
  else if (item.role_name) lines.push(`역할: ${item.role_name}`);
  if (item.event === 'ROLE_UPDATED' && item.before && item.after) {
    for (const f of ['name', 'description', 'is_active'] as const) {
      if (item.before[f] !== item.after[f]) {
        const fmt = (v: unknown) => (f === 'is_active' ? (v ? '활성' : '비활성') : String(v ?? '-'));
        lines.push(`${f === 'name' ? '이름' : f === 'description' ? '설명' : '상태'}: ${fmt(item.before[f])} → ${fmt(item.after[f])}`);
      }
    }
  }
  const showKeys = item.event === 'ROLE_PERMISSIONS';
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
      {lines.map((l) => <span key={l}>{l}</span>)}
      {showKeys && (item.added?.length ?? 0) > 0 && <span style={{ color: t.ok }}>+ {item.added!.map(name).join(', ')}</span>}
      {showKeys && (item.removed?.length ?? 0) > 0 && <span style={{ color: t.danger }}>− {item.removed!.map(name).join(', ')}</span>}
      {item.event === 'ROLE_CREATED' && <span style={{ color: t.textSec }}>권한 {item.added?.length ?? 0}개로 시작</span>}
    </div>
  );
}

function RoleFormModal({
  mode, role, roles, busy, onClose, onSubmit,
}: {
  mode: 'create' | 'edit'; role?: AdminRole; roles: AdminRole[]; busy: boolean; onClose: () => void;
  onSubmit: (v: { name: string; description: string; copyFrom: string; isActive: boolean; reason: string }) => void;
}) {
  const { t, field, label } = useRbacTheme();
  const [name, setName] = useState(role?.name ?? '');
  const [description, setDescription] = useState(role?.description ?? '');
  const [copyFrom, setCopyFrom] = useState('');
  const [isActive, setIsActive] = useState(role?.is_active ?? true);
  const [reason, setReason] = useState('');
  const valid = name.trim() && reason.trim();
  return (
    <Modal
      title={mode === 'create' ? '역할 추가' : '역할 정보 수정'}
      onClose={() => !busy && onClose()}
      footer={
        <>
          <Btn kind="secondary" onClick={onClose} disabled={busy}>취소</Btn>
          <Btn disabled={busy || !valid} onClick={() => onSubmit({ name: name.trim(), description: description.trim(), copyFrom, isActive, reason: reason.trim() })}>{busy ? '처리 중' : '저장'}</Btn>
        </>
      }
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div>
          <div style={label}>역할 이름 <span style={{ color: t.danger }}>*</span></div>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={50} placeholder="예: 정산 담당" style={field} />
        </div>
        <div>
          <div style={label}>설명</div>
          <input value={description} onChange={(e) => setDescription(e.target.value)} maxLength={200} placeholder="이 역할이 하는 일" style={field} />
        </div>
        {mode === 'create' && (
          <div>
            <div style={label}><Copy size={11} style={{ verticalAlign: -1 }} /> 권한 복사</div>
            <select value={copyFrom} onChange={(e) => setCopyFrom(e.target.value)} style={field}>
              <option value="">빈 역할로 시작</option>
              {roles.filter((r) => !r.is_system).map((r) => <option key={r.id} value={r.id}>{r.name}의 권한 복사</option>)}
            </select>
            <div style={{ fontSize: 11, color: t.textHint, marginTop: 4 }}>만든 뒤 권한 설정에서 바꿀 수 있습니다.</div>
          </div>
        )}
        {mode === 'edit' && (
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, color: t.text, cursor: 'pointer' }}>
            <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} style={{ accentColor: t.accent }} />
            활성 (끄면 이 역할의 관리자는 모든 권한을 잃습니다)
          </label>
        )}
        <div>
          <div style={label}>사유 <span style={{ color: t.danger }}>*</span></div>
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={2} maxLength={500} placeholder="이력·감사 로그에 남습니다" style={{ ...field, height: 'auto', padding: '8px 12px', resize: 'vertical' }} />
        </div>
      </div>
    </Modal>
  );
}

