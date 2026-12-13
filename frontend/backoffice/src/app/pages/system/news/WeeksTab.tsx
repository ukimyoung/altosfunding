// 뉴스 발표 일정 > 주간 일정: Forex Factory 파일 올리기(미리보기→적용), 주별 확인, 그 주 일정 보기·수정·추가
import { useEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties } from 'react';
import { CheckCircle2, ExternalLink, History, Pencil, Plus, Upload } from 'lucide-react';
import { apiErrorMessage, formatKst, kstLocalToIso } from '../../../../api/affiliate';
import type { ImportAction, ImportResult, NewsEvent, NewsEventType, NewsWeek } from '../../../../api/newsCalendar';
import {
  useApplyNewsCalendarMutation,
  useConfirmNewsWeekMutation,
  useCreateNewsEventMutation,
  useNewsEventHistoryQuery,
  useNewsEventsQuery,
  useNewsEventTypesQuery,
  useNewsWeeksQuery,
  usePreviewNewsCalendarMutation,
  useUnconfirmNewsWeekMutation,
  useUpdateNewsEventMutation,
} from '../../../queries/newsCalendar';
import {
  EmptyRow, Label, Modal, Pill, ReasonField, ReasonModal, SCOPE_LABEL, buttonStyle, cardStyle, inputStyle, isoToKstLocal,
  kstShort, newYorkTime, shortDate, tdStyle, thStyle,
} from './shared';
import type { Theme, ToastState } from './shared';

const FF_JSON_URL = 'https://nfs.faireconomy.media/ff_calendar_thisweek.json';
const FF_XML_URL = 'https://nfs.faireconomy.media/ff_calendar_thisweek.xml';

const ACTION_LABEL: Record<ImportAction, string> = {
  NEW: '추가',
  TIME_CHANGED: '변경',
  UNCHANGED: '그대로',
  RESTORED: '다시 생김',
  CANCELLED: '취소',
  KEPT_MANUAL: '관리자 수정 유지',
};

const addDays = (date: string, days: number) => {
  const d = new Date(`${date}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
};

/** 오늘(뉴욕 시간)이 속한 주의 일요일 */
const currentWeekStart = () => {
  const ny = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit', weekday: 'short' })
    .formatToParts(new Date());
  const get = (type: string) => ny.find((p) => p.type === type)?.value ?? '';
  const today = `${get('year')}-${get('month')}-${get('day')}`;
  return addDays(today, -['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].indexOf(get('weekday')));
};

function actionPill(t: Theme, action: ImportAction) {
  const map: Record<ImportAction, [string, string]> = {
    NEW: [t.success, t.successBg],
    TIME_CHANGED: [t.warnText, t.warnBg],
    RESTORED: [t.accent, t.accentBg],
    CANCELLED: [t.danger, t.dangerBg],
    KEPT_MANUAL: [t.accent, t.accentBg],
    UNCHANGED: [t.textHint, t.surface2],
  };
  const [color, bg] = map[action];
  return <Pill color={color} bg={bg}>{ACTION_LABEL[action]}</Pill>;
}

function restrictedPill(t: Theme, restricted: boolean) {
  return restricted ? <Pill color={t.danger} bg={t.dangerBg}>제한 대상</Pill> : <Pill color={t.textHint} bg={t.surface2}>참고용</Pill>;
}

// ---------------------------------------------------------------- 파일 미리보기·적용

function PreviewModal({ t, file, result, applying, onClose, onApply }: {
  t: Theme;
  file: File;
  result: ImportResult;
  applying: boolean;
  onClose: () => void;
  onApply: () => void;
}) {
  const [all, setAll] = useState(false);
  const shown = all ? result.items : result.items.filter((i) => i.restricted || i.action !== 'UNCHANGED');
  const changes = result.counts.NEW + result.counts.TIME_CHANGED + result.counts.RESTORED + result.counts.CANCELLED;
  const summary: [string, number][] = [
    ['추가', result.counts.NEW],
    ['변경', result.counts.TIME_CHANGED],
    ['다시 생김', result.counts.RESTORED],
    ['취소', result.counts.CANCELLED],
    ['관리자 수정 유지', result.counts.KEPT_MANUAL],
    ['그대로', result.counts.UNCHANGED],
  ];
  const td = tdStyle(t);
  return (
    <Modal
      t={t}
      width={980}
      title={`파일 미리보기 · ${shortDate(result.week_start)} ~ ${shortDate(result.week_end)} (뉴욕 기준 주)`}
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} style={buttonStyle(t, 'ghost')}>취소</button>
          <button type="button" disabled={applying} onClick={onApply} style={buttonStyle(t, 'primary', applying)}>
            {applying ? '반영 중' : changes ? '이대로 반영' : '반영 (바뀐 것 없음)'}
          </button>
        </>
      }
    >
      <div style={{ fontSize: 12, color: t.textSec, marginBottom: 14, lineHeight: 1.7 }}>
        {file.name} · {result.file_format} · 전체 {result.total_rows}행 중 제한 대상 {result.restricted_rows}건, 참고용(High) {result.reference_rows}건을 저장합니다.
        나머지(대상 지표가 아니고 중요도가 High가 아닌 이벤트)는 저장하지 않습니다.
        {result.skipped_rows > 0 && ` 날짜를 읽을 수 없는 ${result.skipped_rows}행은 뺐습니다.`}
      </div>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 14 }}>
        {summary.map(([label, n]) => (
          <div key={label} style={{ padding: '8px 14px', borderRadius: 8, background: t.surface2, fontSize: 12, color: t.textSec }}>
            {label} <b style={{ color: t.text, marginLeft: 4 }}>{n}</b>
          </div>
        ))}
      </div>
      {result.unconfirms_week && (
        <div style={{ padding: '10px 14px', borderRadius: 8, background: t.warnBg, color: t.warnText, fontSize: 12, marginBottom: 14 }}>
          이 주는 이미 확인을 마쳤는데 제한 대상 일정이 바뀝니다. 반영하면 확인이 풀리니 다시 확인해 주세요.
        </div>
      )}
      <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: t.textSec, marginBottom: 8, cursor: 'pointer' }}>
        <input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} style={{ accentColor: t.accent }} />
        바뀌지 않는 참고용 일정도 보기
      </label>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ background: t.surface2 }}>
            {['반영', '구분', '대상 지표', '통화', 'Forex Factory 이름', '발표 시각 (KST)', '뉴욕', '중요도'].map((h) => (
              <th key={h} style={thStyle(t)}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.map((i, index) => (
            <tr key={`${i.country}-${i.title}-${i.scheduled_at}-${index}`}>
              <td style={td}>{actionPill(t, i.action)}</td>
              <td style={td}>{restrictedPill(t, i.restricted)}</td>
              <td style={{ ...td, color: t.text }}>{i.event_type_name ?? '-'}</td>
              <td style={td}>{i.country}</td>
              <td style={td}>{i.title}</td>
              <td style={{ ...td, fontFamily: "'DM Mono', monospace", whiteSpace: 'nowrap' }}>
                {i.time_unknown ? `${kstShort(i.scheduled_at).slice(0, 9)} 시각 미정` : kstShort(i.scheduled_at)}
                {i.previous_scheduled_at && (
                  <div style={{ color: t.textHint, textDecoration: 'line-through' }}>{kstShort(i.previous_scheduled_at)}</div>
                )}
              </td>
              <td style={{ ...td, fontFamily: "'DM Mono', monospace" }}>{i.time_unknown ? '-' : newYorkTime(i.scheduled_at)}</td>
              <td style={td}>{i.impact ?? '-'}</td>
            </tr>
          ))}
          {shown.length === 0 && <EmptyRow t={t} colSpan={8}>바뀌는 일정이 없습니다.</EmptyRow>}
        </tbody>
      </table>
    </Modal>
  );
}

function UploadCard({ t, canUpdate, onToast }: { t: Theme; canUpdate: boolean; onToast: (toast: ToastState) => void }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const preview = usePreviewNewsCalendarMutation();
  const apply = useApplyNewsCalendarMutation();
  const [file, setFile] = useState<File | null>(null);

  const pick = (picked: File | undefined) => {
    if (!picked) return;
    setFile(picked);
    preview.mutate(picked, {
      onError: (error) => {
        setFile(null);
        onToast({ message: apiErrorMessage(error, '파일을 읽지 못했습니다.'), type: 'warning' });
      },
    });
  };
  const close = () => {
    setFile(null);
    preview.reset();
    if (inputRef.current) inputRef.current.value = '';
  };
  const confirm = () => {
    if (!file) return;
    apply.mutate(file, {
      onSuccess: (r) => {
        close();
        onToast({ message: `${shortDate(r.week_start)} 주 일정을 반영했습니다. 확인을 눌러 주세요.`, type: 'success' });
      },
      onError: (error) => onToast({ message: apiErrorMessage(error, '반영에 실패했습니다.'), type: 'warning' }),
    });
  };

  const link: CSSProperties = { color: t.accent, textDecoration: 'none', display: 'inline-flex', alignItems: 'center', gap: 3 };
  return (
    <div style={{ ...cardStyle(t), display: 'flex', justifyContent: 'space-between', gap: 24, alignItems: 'center' }}>
      <div style={{ fontSize: 12, color: t.textSec, lineHeight: 1.8 }}>
        <div style={{ fontSize: 14, fontWeight: 600, color: t.text, marginBottom: 6 }}>Forex Factory 주간 파일 올리기</div>
        1. 매주 월요일 아침(한국 시간)에{' '}
        <a href={FF_JSON_URL} target="_blank" rel="noreferrer" style={link}>이번 주 JSON <ExternalLink size={11} /></a>
        {' '}(또는 <a href={FF_XML_URL} target="_blank" rel="noreferrer" style={link}>XML <ExternalLink size={11} /></a>) 파일을 저장합니다.
        {' '}Forex Factory는 '다음 주' 파일을 주지 않아서, 새 주 파일이 나오는 뉴욕 시간 일요일 이후에 받아야 합니다.
        <br />
        2. 저장한 파일을 올려 미리보기로 바뀌는 내용을 본 뒤 반영합니다. 같은 주 파일을 다시 올리면 바뀐 시각만 고칩니다.
        <br />
        3. 아래 표에서 그 주 일정을 공식 발표 일정과 대조하고 <b style={{ color: t.text }}>확인</b>을 누릅니다.
      </div>
      {canUpdate && (
        <>
          <input ref={inputRef} type="file" accept=".json,.xml,application/json,text/xml" style={{ display: 'none' }} onChange={(e) => pick(e.target.files?.[0])} />
          <button type="button" disabled={preview.isPending} onClick={() => inputRef.current?.click()} style={buttonStyle(t, 'primary', preview.isPending)}>
            <Upload size={14} /> {preview.isPending ? '읽는 중' : '파일 올리기'}
          </button>
        </>
      )}
      {file && preview.data && (
        <PreviewModal t={t} file={file} result={preview.data} applying={apply.isPending} onClose={close} onApply={confirm} />
      )}
    </div>
  );
}

// ---------------------------------------------------------------- 주별 확인

function WeeksCard({ t, weeks, selected, onSelect, canUpdate, onToast, loading }: {
  t: Theme;
  weeks: NewsWeek[];
  selected: string;
  onSelect: (week: string) => void;
  canUpdate: boolean;
  onToast: (toast: ToastState) => void;
  loading: boolean;
}) {
  const confirm = useConfirmNewsWeekMutation();
  const unconfirm = useUnconfirmNewsWeekMutation();
  const [unconfirming, setUnconfirming] = useState<string | null>(null);
  const thisWeek = currentWeekStart();
  const td = tdStyle(t);

  const doConfirm = (week: string) =>
    confirm.mutate(
      { weekStart: week },
      {
        onSuccess: () => onToast({ message: `${shortDate(week)} 주 일정을 확인했습니다.`, type: 'success' }),
        onError: (error) => onToast({ message: apiErrorMessage(error, '확인에 실패했습니다.'), type: 'warning' }),
      },
    );

  return (
    <div style={cardStyle(t)}>
      <div style={{ fontSize: 14, fontWeight: 600, color: t.text, marginBottom: 4 }}>주별 상태</div>
      <div style={{ fontSize: 12, color: t.textSec, marginBottom: 14 }}>
        주는 Forex Factory와 같이 뉴욕 시간 일요일~토요일입니다. 행을 누르면 아래에 그 주 일정이 보입니다.
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ background: t.surface2 }}>
            {['주 (뉴욕 기준)', '제한 대상 발표', '마지막 파일 반영', '확인', ''].map((h) => (
              <th key={h} style={thStyle(t)}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {weeks.map((w) => {
            const past = w.week_start <= thisWeek;
            const active = w.week_start === selected;
            return (
              <tr
                key={w.week_start}
                onClick={() => onSelect(w.week_start)}
                style={{ cursor: 'pointer', background: active ? t.accentBg : undefined }}
              >
                <td style={{ ...td, color: t.text, fontWeight: active ? 600 : 400, whiteSpace: 'nowrap' }}>
                  {shortDate(w.week_start)} ~ {shortDate(w.week_end)}
                  {w.week_start === thisWeek && <span style={{ marginLeft: 8 }}><Pill color={t.accent} bg={t.accentBg}>이번 주</Pill></span>}
                </td>
                <td style={td}>{w.last_import_id || w.restricted_events ? `${w.restricted_events}건` : '-'}</td>
                <td style={{ ...td, whiteSpace: 'nowrap' }}>{w.last_imported_at ? formatKst(w.last_imported_at) : '파일 없음'}</td>
                <td style={td}>
                  {w.confirmed_at ? (
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                      <Pill color={t.success} bg={t.successBg}>확인 완료</Pill>
                      <span style={{ color: t.textHint }}>{formatKst(w.confirmed_at)} · {w.confirmed_by_email ?? '-'}</span>
                    </span>
                  ) : past ? (
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                      <Pill color={t.warnText} bg={t.warnBg}>미확인</Pill>
                      {w.note && <span style={{ color: t.textHint }}>{w.note}</span>}
                    </span>
                  ) : (
                    <span style={{ color: t.textHint }}>-</span>
                  )}
                </td>
                <td style={{ ...td, textAlign: 'right' }} onClick={(e) => e.stopPropagation()}>
                  {canUpdate && !w.confirmed_at && (w.last_import_id || w.restricted_events > 0) && (
                    <button type="button" disabled={confirm.isPending} onClick={() => doConfirm(w.week_start)} style={buttonStyle(t, 'primary', confirm.isPending, true)}>
                      <CheckCircle2 size={13} /> 확인
                    </button>
                  )}
                  {canUpdate && w.confirmed_at && (
                    <button type="button" onClick={() => setUnconfirming(w.week_start)} style={buttonStyle(t, 'outline', false, true)}>
                      확인 취소
                    </button>
                  )}
                </td>
              </tr>
            );
          })}
          {!loading && weeks.length === 0 && <EmptyRow t={t} colSpan={5}>주 목록이 없습니다.</EmptyRow>}
        </tbody>
      </table>
      {unconfirming && (
        <ReasonModal
          t={t}
          title={`${shortDate(unconfirming)} 주 확인 취소`}
          description="확인을 취소하면 이 주는 '미확인'으로 돌아갑니다. 일정을 고친 뒤 다시 확인해 주세요."
          confirmLabel="확인 취소"
          saving={unconfirm.isPending}
          onClose={() => setUnconfirming(null)}
          onConfirm={(reason) =>
            unconfirm.mutate(
              { weekStart: unconfirming, reason },
              {
                onSuccess: () => {
                  setUnconfirming(null);
                  onToast({ message: '확인을 취소했습니다.', type: 'success' });
                },
                onError: (error) => onToast({ message: apiErrorMessage(error, '확인 취소에 실패했습니다.'), type: 'warning' }),
              },
            )
          }
        />
      )}
    </div>
  );
}

// ---------------------------------------------------------------- 일정 수정·추가·이력

function EventEditModal({ t, event, types, onClose, onToast }: {
  t: Theme;
  event: NewsEvent | null; // null = 새로 추가
  types: NewsEventType[];
  onClose: () => void;
  onToast: (toast: ToastState) => void;
}) {
  const create = useCreateNewsEventMutation();
  const update = useUpdateNewsEventMutation();
  const [typeId, setTypeId] = useState<string>(event?.event_type_id ? String(event.event_type_id) : '');
  const [when, setWhen] = useState(event ? isoToKstLocal(event.scheduled_at) : '');
  const [status, setStatus] = useState<'SCHEDULED' | 'CANCELLED'>(event?.status ?? 'SCHEDULED');
  const [reason, setReason] = useState('');
  const saving = create.isPending || update.isPending;
  const changed = event
    ? String(event.event_type_id ?? '') !== typeId || isoToKstLocal(event.scheduled_at) !== when || event.status !== status
    : Boolean(typeId && when);
  const disabled = saving || !changed || !reason.trim() || !when || (!event && !typeId);

  const done = (message: string) => {
    onClose();
    onToast({ message, type: 'success' });
  };
  const fail = (error: unknown) => onToast({ message: apiErrorMessage(error, '저장에 실패했습니다.'), type: 'warning' });

  const save = () => {
    const iso = kstLocalToIso(when) as string;
    if (!event) {
      create.mutate({ event_type_id: Number(typeId), scheduled_at: iso, reason: reason.trim() }, { onSuccess: () => done('일정을 추가했습니다.'), onError: fail });
      return;
    }
    update.mutate(
      {
        id: event.id,
        reason: reason.trim(),
        ...(isoToKstLocal(event.scheduled_at) !== when ? { scheduled_at: iso } : {}),
        ...(event.status !== status ? { status } : {}),
        ...(String(event.event_type_id ?? '') !== typeId ? { event_type_id: typeId ? Number(typeId) : null } : {}),
      },
      { onSuccess: () => done('일정을 수정했습니다.'), onError: fail },
    );
  };

  const activeTypes = types.filter((ty) => ty.is_active || String(ty.id) === typeId);
  return (
    <Modal
      t={t}
      title={event ? '일정 수정' : '일정 직접 추가'}
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} style={buttonStyle(t, 'ghost')}>취소</button>
          <button type="button" disabled={disabled} onClick={save} style={buttonStyle(t, 'primary', disabled)}>{saving ? '저장 중' : '저장'}</button>
        </>
      }
    >
      {event && (
        <div style={{ fontSize: 12, color: t.textSec, marginBottom: 14, lineHeight: 1.7 }}>
          {event.country} · {event.title} ({event.source === 'ADMIN' ? '직접 추가' : 'Forex Factory'})
          <br />
          수정한 일정은 같은 주 파일을 다시 올려도 바뀌지 않습니다.
        </div>
      )}
      <div style={{ marginBottom: 14 }}>
        <Label t={t} required={!event}>대상 지표</Label>
        <select value={typeId} onChange={(e) => setTypeId(e.target.value)} style={inputStyle(t)}>
          {event && <option value="">연결 안 함 (참고용)</option>}
          {!event && <option value="">선택</option>}
          {activeTypes.map((ty) => (
            <option key={ty.id} value={ty.id}>[{ty.scope_code}] {ty.name_ko}</option>
          ))}
        </select>
      </div>
      <div style={{ marginBottom: 14 }}>
        <Label t={t} required>발표 시각 (한국 시간)</Label>
        <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} style={inputStyle(t)} />
        {when && (
          <div style={{ fontSize: 11, color: t.textHint, marginTop: 4 }}>
            뉴욕 {newYorkTime(kstLocalToIso(when) as string)} · UTC {(kstLocalToIso(when) as string).slice(11, 16)}
          </div>
        )}
      </div>
      {event && (
        <div style={{ marginBottom: 14 }}>
          <Label t={t}>상태</Label>
          <select value={status} onChange={(e) => setStatus(e.target.value as 'SCHEDULED' | 'CANCELLED')} style={inputStyle(t)}>
            <option value="SCHEDULED">예정</option>
            <option value="CANCELLED">취소 (점검에서 뺌)</option>
          </select>
        </div>
      )}
      <ReasonField t={t} value={reason} onChange={setReason} placeholder="예: 통계청 공지로 발표 시각 변경" />
    </Modal>
  );
}

const HISTORY_LABEL: Record<string, string> = {
  CREATED: '생성', TIME_CHANGED: '시각 변경', UPDATED: '수정', CANCELLED: '취소', RESTORED: '다시 예정',
};

function EventHistoryModal({ t, event, onClose }: { t: Theme; event: NewsEvent; onClose: () => void }) {
  const query = useNewsEventHistoryQuery(event.id);
  const td = tdStyle(t);
  const when = (v: unknown) => (typeof v === 'string' ? kstShort(v) : '-');
  return (
    <Modal t={t} width={820} title={`일정 변경 이력 · ${event.country} ${event.title}`} onClose={onClose}>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ background: t.surface2 }}>
            {['일시 (KST)', '처리', '발표 시각 (KST)', '상태', '처리자', '사유'].map((h) => <th key={h} style={thStyle(t)}>{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {(query.data ?? []).map((h) => (
            <tr key={h.id}>
              <td style={{ ...td, whiteSpace: 'nowrap', fontFamily: "'DM Mono', monospace" }}>{formatKst(h.changed_at)}</td>
              <td style={td}>{HISTORY_LABEL[h.action] ?? h.action}{h.import_id ? ' (파일)' : ''}</td>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>
                {h.before && h.before.scheduled_at !== h.after?.scheduled_at && (
                  <span style={{ color: t.textHint, textDecoration: 'line-through', marginRight: 6 }}>{when(h.before.scheduled_at)}</span>
                )}
                {when(h.after?.scheduled_at)}
              </td>
              <td style={td}>{h.after?.status === 'CANCELLED' ? '취소' : '예정'}</td>
              <td style={td}>{h.admin_email ?? '-'}</td>
              <td style={td}>{h.reason ?? '-'}</td>
            </tr>
          ))}
          {query.isLoading && <EmptyRow t={t} colSpan={6}>불러오는 중입니다.</EmptyRow>}
        </tbody>
      </table>
    </Modal>
  );
}

function WeekEventsCard({ t, week, canUpdate, onToast }: { t: Theme; week: NewsWeek | undefined; canUpdate: boolean; onToast: (toast: ToastState) => void }) {
  const [showReference, setShowReference] = useState(false);
  const [showCancelled, setShowCancelled] = useState(false);
  const [editing, setEditing] = useState<NewsEvent | null | 'new'>(null);
  const [history, setHistory] = useState<NewsEvent | null>(null);
  const types = useNewsEventTypesQuery();
  const params = useMemo(
    () => ({
      // 주 경계(뉴욕 자정)를 넉넉히 감싸 받아 오고 week_start로 거른다
      date_from: `${week ? addDays(week.week_start, -1) : '2000-01-01'}T00:00:00Z`,
      date_to: `${week ? addDays(week.week_start, 8) : '2000-01-02'}T00:00:00Z`,
      restricted_only: !showReference,
      include_cancelled: showCancelled,
      size: 500,
    }),
    [week, showReference, showCancelled],
  );
  const query = useNewsEventsQuery(params, Boolean(week));
  const rows = (query.data?.items ?? []).filter((e) => e.week_start === week?.week_start);
  const td = tdStyle(t);

  if (!week) return null;
  return (
    <div style={cardStyle(t)}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 12 }}>
        <div>
          <div style={{ fontSize: 14, fontWeight: 600, color: t.text }}>
            {shortDate(week.week_start)} ~ {shortDate(week.week_end)} 일정
          </div>
          <div style={{ fontSize: 12, color: t.textSec, marginTop: 4 }}>
            시각은 한국 시간이고, 옆에 Forex Factory 화면과 대조할 수 있게 뉴욕 시간을 함께 적었습니다.
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: t.textSec, cursor: 'pointer' }}>
            <input type="checkbox" checked={showReference} onChange={(e) => setShowReference(e.target.checked)} style={{ accentColor: t.accent }} />
            참고용 포함
          </label>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: t.textSec, cursor: 'pointer' }}>
            <input type="checkbox" checked={showCancelled} onChange={(e) => setShowCancelled(e.target.checked)} style={{ accentColor: t.accent }} />
            취소 포함
          </label>
          {canUpdate && (
            <button type="button" onClick={() => setEditing('new')} style={buttonStyle(t, 'ghost')}>
              <Plus size={14} /> 일정 직접 추가
            </button>
          )}
        </div>
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ background: t.surface2 }}>
            {['발표 시각 (KST)', '뉴욕', '제한 범위', '대상 지표', 'Forex Factory 이름', '중요도', '출처', '상태', ''].map((h) => (
              <th key={h} style={thStyle(t)}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((e) => (
            <tr key={e.id} style={{ opacity: e.status === 'CANCELLED' ? 0.5 : 1 }}>
              <td style={{ ...td, color: t.text, fontFamily: "'DM Mono', monospace", whiteSpace: 'nowrap' }}>
                {e.time_unknown ? `${kstShort(e.scheduled_at).slice(0, 9)} 시각 미정` : kstShort(e.scheduled_at)}
              </td>
              <td style={{ ...td, fontFamily: "'DM Mono', monospace" }}>{e.time_unknown ? '-' : newYorkTime(e.scheduled_at)}</td>
              <td style={td}>{e.restricted && e.scope_code ? `${e.scope_code} · ${SCOPE_LABEL[e.scope_code] ?? ''}` : restrictedPill(t, false)}</td>
              <td style={{ ...td, color: t.text }}>{e.event_type_name ?? '-'}</td>
              <td style={td}>{e.country} · {e.title}</td>
              <td style={td}>{e.impact ?? '-'}</td>
              <td style={td}>
                {e.source === 'ADMIN' ? '직접 추가' : 'Forex Factory'}
                {e.manual_override && e.source !== 'ADMIN' && <span style={{ color: t.accent }}> · 수정함</span>}
              </td>
              <td style={td}>
                {e.status === 'CANCELLED' ? <Pill color={t.danger} bg={t.dangerBg}>취소</Pill> : e.time_unknown ? <Pill color={t.warnText} bg={t.warnBg}>시각 미정</Pill> : '예정'}
              </td>
              <td style={{ ...td, textAlign: 'right', whiteSpace: 'nowrap' }}>
                <span style={{ display: 'inline-flex', gap: 4 }}>
                  {canUpdate && (
                    <button type="button" title="수정" onClick={() => setEditing(e)} style={buttonStyle(t, 'outline', false, true)}>
                      <Pencil size={12} /> 수정
                    </button>
                  )}
                  <button type="button" title="이력" onClick={() => setHistory(e)} style={buttonStyle(t, 'outline', false, true)}>
                    <History size={12} />
                  </button>
                </span>
              </td>
            </tr>
          ))}
          {!query.isLoading && rows.length === 0 && (
            <EmptyRow t={t} colSpan={9}>이 주에 저장된 일정이 없습니다. Forex Factory 파일을 올려 주세요.</EmptyRow>
          )}
          {query.isLoading && <EmptyRow t={t} colSpan={9}>불러오는 중입니다.</EmptyRow>}
        </tbody>
      </table>
      {editing && (
        <EventEditModal
          t={t}
          event={editing === 'new' ? null : editing}
          types={types.data ?? []}
          onClose={() => setEditing(null)}
          onToast={onToast}
        />
      )}
      {history && <EventHistoryModal t={t} event={history} onClose={() => setHistory(null)} />}
    </div>
  );
}

export function WeeksTab({ t, canUpdate, onToast }: { t: Theme; canUpdate: boolean; onToast: (toast: ToastState) => void }) {
  const thisWeek = currentWeekStart();
  const weeksQuery = useNewsWeeksQuery(addDays(thisWeek, -7 * 8), addDays(thisWeek, 7));
  const weeks = weeksQuery.data ?? [];
  const [selected, setSelected] = useState(thisWeek);
  useEffect(() => {
    if (weeks.length && !weeks.some((w) => w.week_start === selected)) setSelected(weeks[0].week_start);
  }, [weeks, selected]);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <UploadCard t={t} canUpdate={canUpdate} onToast={onToast} />
      <WeeksCard t={t} weeks={weeks} selected={selected} onSelect={setSelected} canUpdate={canUpdate} onToast={onToast} loading={weeksQuery.isLoading} />
      <WeekEventsCard t={t} week={weeks.find((w) => w.week_start === selected)} canUpdate={canUpdate} onToast={onToast} />
    </div>
  );
}
