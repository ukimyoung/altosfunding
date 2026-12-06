// 시스템 > 관리자 계정 — 관리자 목록·지정·역할 변경·해제·2FA 초기화·강제 로그아웃·계정별 이력.
// Core: /api/v1/admin/admins(+candidates·{id}/role·revoke·reset-2fa·logout·history)
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { History, KeyRound, LogOut, Search, ShieldCheck, UserMinus, UserPlus } from 'lucide-react';
import { Toast } from '../../../components/shared/Toast';
import { apiErrorMessage, formatKst } from '../../../../api/affiliate';
import {
  changeAdminRole, getPermissionCatalog, grantAdmin, listAdmins, listRoles, runAdminAction, searchAdminCandidates,
} from '../../../../api/adminRbac';
import type { AdminAccount, AdminAccountAction, AdminCandidate, AdminRole } from '../../../../api/adminRbac';
import { useCan } from '../../../queries/permissions';
import { useMeQuery } from '../../../queries/profile';
import { Btn, Modal, PageHeader, Pill, ReasonModal, useRbacTheme } from './ui';
import { RoleHistoryTable } from './RolePermissionPage';

type ToastState = { message: string; type: 'success' | 'warning' } | null;

const ACTION_TEXT: Record<AdminAccountAction, { title: string; button: string; done: string; body: string }> = {
  revoke: { title: '관리자 해제', button: '해제', done: '관리자에서 해제했습니다.', body: '일반 회원으로 바뀌고 역할이 없어집니다. 로그인한 모든 기기에서 로그아웃됩니다.' },
  'reset-2fa': { title: '2FA 초기화', button: '초기화', done: '2FA를 초기화했습니다.', body: '2단계 인증 설정을 지웁니다. 다음 로그인 뒤 다시 설정해야 하며, 모든 기기에서 로그아웃됩니다.' },
  logout: { title: '강제 로그아웃', button: '로그아웃', done: '모든 기기에서 로그아웃시켰습니다.', body: '로그인한 모든 기기의 세션을 끊습니다.' },
};

export function AdminAccountPage() {
  const { t, card, field, th, td } = useRbacTheme();
  const { can } = useCan();
  const { data: profile } = useMeQuery();
  const queryClient = useQueryClient();
  const [toast, setToast] = useState<ToastState>(null);
  const showToast = useCallback((message: string, type: 'success' | 'warning' = 'success') => setToast({ message, type }), []);
  const [keyword, setKeyword] = useState('');
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [busy, setBusy] = useState(false);
  const [grantOpen, setGrantOpen] = useState(false);
  const [roleTarget, setRoleTarget] = useState<AdminAccount | null>(null);
  const [actionTarget, setActionTarget] = useState<{ admin: AdminAccount; action: AdminAccountAction } | null>(null);
  const [historyTarget, setHistoryTarget] = useState<AdminAccount | null>(null);

  useEffect(() => {
    const id = setTimeout(() => setSearch(keyword.trim()), 300);
    return () => clearTimeout(id);
  }, [keyword]);

  const adminsQuery = useQuery({ queryKey: ['admin', 'rbac', 'admins', search, roleFilter], queryFn: () => listAdmins({ keyword: search, role_id: roleFilter }) });
  // 역할 목록은 권한 관리 조회 권한이 있어야 받을 수 있다. 없으면 필터·선택 없이 목록만 보인다.
  const rolesQuery = useQuery({ queryKey: ['admin', 'rbac', 'roles'], queryFn: listRoles, enabled: can('admin_role.view') || can('admin_account.update') || can('admin_account.create'), retry: false });
  const catalogQuery = useQuery({ queryKey: ['admin', 'rbac', 'catalog'], queryFn: getPermissionCatalog, staleTime: Infinity, enabled: can('admin_role.view'), retry: false });
  const roles = useMemo(() => rolesQuery.data ?? [], [rolesQuery.data]);
  const admins = adminsQuery.data ?? [];

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ['admin', 'rbac'] });
  };
  const run = (job: Promise<unknown>, ok: string, close: () => void) => {
    setBusy(true);
    job
      .then(async () => { showToast(ok); close(); await refresh(); })
      .catch((e) => showToast(apiErrorMessage(e, '처리하지 못했습니다.'), 'warning'))
      .finally(() => setBusy(false));
  };

  const canExecute = can('admin_account.execute');
  const canUpdate = can('admin_account.update');

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: 'calc(100vh - 52px)', fontFamily: "'Noto Sans KR',sans-serif" }}>
      <PageHeader
        title="관리자 계정"
        description="백오피스를 쓰는 관리자와 역할을 관리합니다. 관리자 지정·역할 변경·해제를 하면 그 계정은 모든 기기에서 로그아웃되고, 다시 로그인하면 새 권한이 적용됩니다."
        actions={can('admin_account.create') ? <Btn onClick={() => setGrantOpen(true)}><UserPlus size={15} />관리자 지정</Btn> : undefined}
      />

      <div style={{ ...card, padding: '14px 18px', marginBottom: 16, display: 'flex', gap: 10, alignItems: 'center' }}>
        <div style={{ position: 'relative', width: 300 }}>
          <Search size={14} color={t.textHint} style={{ position: 'absolute', left: 11, top: 12 }} />
          <input value={keyword} onChange={(e) => setKeyword(e.target.value)} placeholder="이름·이메일 검색" style={{ ...field, paddingLeft: 32 }} />
        </div>
        {roles.length > 0 && (
          <select value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)} style={{ ...field, width: 180 }}>
            <option value="">전체 역할</option>
            {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
        )}
        <span style={{ marginLeft: 'auto', fontSize: 12, color: t.textSec }}>관리자 {admins.length}명</span>
      </div>

      <div style={{ ...card, padding: 0, overflow: 'hidden' }}>
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 980 }}>
            <thead>
              <tr>{['관리자', 'UID', '역할', '상태', '2FA', '마지막 로그인 (GMT+9)', ''].map((h, i) => <th key={i} style={{ ...th, padding: '12px 14px' }}>{h}</th>)}</tr>
            </thead>
            <tbody>
              {admins.map((a) => {
                const self = profile?.id === a.user_id;
                return (
                  <tr key={a.user_id}>
                    <td style={{ ...td, padding: '12px 14px' }}>
                      <div style={{ fontWeight: 600 }}>{a.name ?? '-'} {self && <Pill tone="accent" style={{ marginLeft: 4 }}>나</Pill>}</div>
                      <div style={{ color: t.textSec, marginTop: 2 }}>{a.email}</div>
                    </td>
                    <td style={{ ...td, padding: '12px 14px', fontFamily: "'DM Mono',monospace", color: t.textSec }}>{a.uid ?? '-'}</td>
                    <td style={{ ...td, padding: '12px 14px' }}>
                      {a.role ? (
                        <span style={{ display: 'inline-flex', gap: 4, alignItems: 'center' }}>
                          <Pill tone={a.role.is_system ? 'accent' : 'muted'}>{a.role.is_system && <ShieldCheck size={11} />}{a.role.name}</Pill>
                          {!a.role.is_active && <Pill tone="danger">역할 비활성</Pill>}
                        </span>
                      ) : <Pill tone="warn">역할 없음</Pill>}
                    </td>
                    <td style={{ ...td, padding: '12px 14px' }}><Pill tone={a.status === 'ACTIVE' ? 'ok' : 'danger'}>{a.status === 'ACTIVE' ? '활성' : a.status}</Pill></td>
                    <td style={{ ...td, padding: '12px 14px' }}><Pill tone={a.is_2fa_enabled ? 'ok' : 'warn'}>{a.is_2fa_enabled ? '사용' : '미설정'}</Pill></td>
                    <td style={{ ...td, padding: '12px 14px', color: t.textSec, whiteSpace: 'nowrap' }}>
                      {a.last_login_at ? formatKst(a.last_login_at) : '-'}
                      {a.last_login_ip && <div style={{ fontSize: 11, color: t.textHint, marginTop: 2 }}>{a.last_login_ip}</div>}
                    </td>
                    <td style={{ ...td, padding: '12px 14px' }}>
                      <div style={{ display: 'flex', gap: 4, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                        <Btn small kind="ghost" onClick={() => setHistoryTarget(a)} title="이 계정의 지정·변경 이력"><History size={13} />이력</Btn>
                        {!self && canUpdate && <Btn small kind="secondary" onClick={() => setRoleTarget(a)}>역할 변경</Btn>}
                        {!self && canExecute && (
                          <>
                            <Btn small kind="secondary" onClick={() => setActionTarget({ admin: a, action: 'logout' })} title="강제 로그아웃"><LogOut size={13} /></Btn>
                            <Btn small kind="secondary" onClick={() => setActionTarget({ admin: a, action: 'reset-2fa' })} title="2FA 초기화" disabled={!a.is_2fa_enabled}><KeyRound size={13} /></Btn>
                            <Btn small kind="danger" onClick={() => setActionTarget({ admin: a, action: 'revoke' })} title="관리자 해제"><UserMinus size={13} /></Btn>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
              {!adminsQuery.isLoading && admins.length === 0 && (
                <tr><td colSpan={7} style={{ ...td, textAlign: 'center', color: t.textHint, padding: 40 }}>관리자가 없습니다.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      <div style={{ fontSize: 11, color: t.textHint, marginTop: 10, lineHeight: 1.7 }}>
        내 계정과 나보다 권한이 많은 관리자는 바꿀 수 없고, 슈퍼관리자는 최소 1명이 남아야 합니다. 내가 가진 권한을 넘는 역할은 줄 수 없습니다.
      </div>

      {grantOpen && (
        <GrantModal roles={roles} busy={busy} onClose={() => setGrantOpen(false)}
          onSubmit={(v) => run(grantAdmin(v), '관리자로 지정했습니다.', () => setGrantOpen(false))} />
      )}
      {roleTarget && (
        <RoleChangeModal admin={roleTarget} roles={roles} busy={busy} onClose={() => setRoleTarget(null)}
          onSubmit={(v) => run(changeAdminRole(roleTarget.user_id, v), '역할을 바꿨습니다.', () => setRoleTarget(null))} />
      )}
      {actionTarget && (
        <ReasonModal title={ACTION_TEXT[actionTarget.action].title} confirmLabel={ACTION_TEXT[actionTarget.action].button}
          danger={actionTarget.action === 'revoke'} busy={busy} onClose={() => setActionTarget(null)}
          onConfirm={(reason) => run(runAdminAction(actionTarget.admin.user_id, actionTarget.action, reason), ACTION_TEXT[actionTarget.action].done, () => setActionTarget(null))}>
          <b style={{ color: t.text }}>{actionTarget.admin.name ?? actionTarget.admin.email}</b> ({actionTarget.admin.email})<br />
          {ACTION_TEXT[actionTarget.action].body}
        </ReasonModal>
      )}
      {historyTarget && (
        <Modal title={`${historyTarget.name ?? historyTarget.email} 계정 이력`} width={900} onClose={() => setHistoryTarget(null)}
          footer={<Btn kind="secondary" onClick={() => setHistoryTarget(null)}>닫기</Btn>}>
          <RoleHistoryTable userId={historyTarget.user_id} catalog={catalogQuery.data} />
        </Modal>
      )}
      {toast && <Toast message={toast.message} type={toast.type} dark={t.dark} onDone={() => setToast(null)} />}
    </div>
  );
}

function RoleSelect({ roles, value, onChange, exclude }: { roles: AdminRole[]; value: string; onChange: (v: string) => void; exclude?: string | null }) {
  const { field } = useRbacTheme();
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} style={field}>
      <option value="">역할 선택</option>
      {roles.filter((r) => r.is_active && r.id !== exclude).map((r) => (
        <option key={r.id} value={r.id}>{r.name}{r.description ? ` — ${r.description}` : ''}</option>
      ))}
    </select>
  );
}

function GrantModal({ roles, busy, onClose, onSubmit }: { roles: AdminRole[]; busy: boolean; onClose: () => void; onSubmit: (v: { user_id: string; role_id: string; reason: string }) => void }) {
  const { t, field, label } = useRbacTheme();
  const [keyword, setKeyword] = useState('');
  const [results, setResults] = useState<AdminCandidate[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [picked, setPicked] = useState<AdminCandidate | null>(null);
  const [roleId, setRoleId] = useState('');
  const [reason, setReason] = useState('');
  const doSearch = () => {
    if (keyword.trim().length < 2) return;
    setSearching(true);
    searchAdminCandidates(keyword.trim()).then(setResults).catch(() => setResults([])).finally(() => setSearching(false));
  };
  return (
    <Modal title="관리자 지정" width={520} onClose={() => !busy && onClose()}
      footer={
        <>
          <Btn kind="secondary" onClick={onClose} disabled={busy}>취소</Btn>
          <Btn disabled={busy || !picked || !roleId || !reason.trim()} onClick={() => picked && onSubmit({ user_id: picked.user_id, role_id: roleId, reason: reason.trim() })}>{busy ? '처리 중' : '지정'}</Btn>
        </>
      }>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div>
          <div style={label}>회원 찾기 <span style={{ color: t.danger }}>*</span></div>
          <div style={{ display: 'flex', gap: 6 }}>
            <input value={keyword} onChange={(e) => setKeyword(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && doSearch()} placeholder="이메일 또는 이름 (2자 이상)" style={field} />
            <Btn kind="secondary" onClick={doSearch} disabled={keyword.trim().length < 2 || searching}>검색</Btn>
          </div>
          <div style={{ fontSize: 11, color: t.textHint, marginTop: 4 }}>활성 상태의 일반 회원만 나옵니다 (제휴사 회원 제외). 먼저 웹에서 가입하거나 회원 목록에서 회원을 추가하세요.</div>
          {results && (
            <div style={{ marginTop: 8, border: `1px solid ${t.border}`, borderRadius: 8, maxHeight: 180, overflowY: 'auto' }}>
              {results.map((c) => (
                <button key={c.user_id} type="button" onClick={() => setPicked(c)}
                  style={{ width: '100%', textAlign: 'left', padding: '8px 12px', border: 'none', borderBottom: `1px solid ${t.border}`, cursor: 'pointer', background: picked?.user_id === c.user_id ? t.accentBg : 'transparent', fontFamily: 'inherit', fontSize: 12, color: t.text }}>
                  <b>{c.name ?? '-'}</b> <span style={{ color: t.textSec }}>{c.email}</span> <span style={{ color: t.textHint, fontFamily: "'DM Mono',monospace" }}>{c.uid}</span>
                </button>
              ))}
              {results.length === 0 && <div style={{ padding: 12, fontSize: 12, color: t.textHint }}>찾는 회원이 없습니다.</div>}
            </div>
          )}
          {picked && <div style={{ marginTop: 8, fontSize: 12, color: t.accent }}>선택: {picked.name ?? '-'} ({picked.email})</div>}
        </div>
        <div>
          <div style={label}>역할 <span style={{ color: t.danger }}>*</span></div>
          <RoleSelect roles={roles} value={roleId} onChange={setRoleId} />
        </div>
        <div>
          <div style={label}>사유 <span style={{ color: t.danger }}>*</span></div>
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={2} maxLength={500} placeholder="이력·감사 로그에 남습니다" style={{ ...field, height: 'auto', padding: '8px 12px', resize: 'vertical' }} />
        </div>
      </div>
    </Modal>
  );
}

function RoleChangeModal({ admin, roles, busy, onClose, onSubmit }: { admin: AdminAccount; roles: AdminRole[]; busy: boolean; onClose: () => void; onSubmit: (v: { role_id: string; reason: string }) => void }) {
  const { t, field, label } = useRbacTheme();
  const [roleId, setRoleId] = useState('');
  const [reason, setReason] = useState('');
  return (
    <Modal title="역할 변경" onClose={() => !busy && onClose()}
      footer={
        <>
          <Btn kind="secondary" onClick={onClose} disabled={busy}>취소</Btn>
          <Btn disabled={busy || !roleId || !reason.trim()} onClick={() => onSubmit({ role_id: roleId, reason: reason.trim() })}>{busy ? '처리 중' : '변경'}</Btn>
        </>
      }>
      <div style={{ fontSize: 13, color: t.textSec, marginBottom: 14, lineHeight: 1.7 }}>
        <b style={{ color: t.text }}>{admin.name ?? admin.email}</b> ({admin.email})<br />
        현재 역할: {admin.role?.name ?? '없음'} · 바꾸면 모든 기기에서 로그아웃됩니다.
      </div>
      <div style={{ marginBottom: 14 }}>
        <div style={label}>새 역할 <span style={{ color: t.danger }}>*</span></div>
        <RoleSelect roles={roles} value={roleId} onChange={setRoleId} exclude={admin.role?.id} />
      </div>
      <div style={label}>사유 <span style={{ color: t.danger }}>*</span></div>
      <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={2} maxLength={500} placeholder="이력·감사 로그에 남습니다" style={{ ...field, height: 'auto', padding: '8px 12px', resize: 'vertical' }} />
    </Modal>
  );
}
