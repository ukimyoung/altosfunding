// 뉴스 발표 일정 > 대상 지표 · 종목 매핑 · 올리기 기록 탭
import { useMemo, useState } from 'react';
import { Pencil, Plus, Trash2, X } from 'lucide-react';
import { apiErrorMessage, formatKst } from '../../../../api/affiliate';
import type { NewsAlias, NewsCategory, NewsEventType, NewsSymbol } from '../../../../api/newsCalendar';
import {
  useDeleteNewsSymbolMutation,
  useNewsEventTypesQuery,
  useNewsImportsQuery,
  useNewsSymbolsQuery,
  useSaveNewsEventTypeMutation,
  useSaveNewsSymbolMutation,
} from '../../../queries/newsCalendar';
import {
  CATEGORY_LABEL, EmptyRow, Label, Modal, Pager, Pill, SCOPE_LABEL, buttonStyle, cardStyle, inputStyle, shortDate, tdStyle, thStyle,
} from './shared';
import type { Theme, ToastState } from './shared';

type TabProps = { t: Theme; canUpdate: boolean; onToast: (toast: ToastState) => void };

const SCOPE_CODES = ['USD', 'EUR', 'GBP', 'CAD', 'AUD', 'NZD', 'CHF', 'OIL'];
const COUNTRY_CODES = ['USD', 'EUR', 'GBP', 'CAD', 'AUD', 'NZD', 'CHF', 'JPY', 'CNY'];

// ---------------------------------------------------------------- 대상 지표

function EventTypeModal({ t, type, onClose, onToast }: { t: Theme; type: NewsEventType | null; onClose: () => void; onToast: TabProps['onToast'] }) {
  const save = useSaveNewsEventTypeMutation();
  const [code, setCode] = useState(type?.code ?? '');
  const [scope, setScope] = useState(type?.scope_code ?? 'USD');
  const [nameKo, setNameKo] = useState(type?.name_ko ?? '');
  const [nameEn, setNameEn] = useState(type?.name_en ?? '');
  const [category, setCategory] = useState<NewsCategory>(type?.category ?? 'OTHER');
  const [sort, setSort] = useState(String(type?.sort ?? 100));
  const [aliases, setAliases] = useState<NewsAlias[]>(type?.aliases.map(({ country, title }) => ({ country, title })) ?? [{ country: 'USD', title: '' }]);
  const cleanAliases = aliases.map((a) => ({ country: a.country.trim().toUpperCase(), title: a.title.trim() })).filter((a) => a.country && a.title);
  const disabled = save.isPending || !nameKo.trim() || !nameEn.trim() || (!type && !/^[A-Z0-9_]{2,40}$/.test(code)) || cleanAliases.length === 0;

  const submit = () =>
    save.mutate(
      {
        id: type?.id ?? null,
        payload: {
          ...(type ? {} : { code }),
          scope_code: scope,
          name_ko: nameKo.trim(),
          name_en: nameEn.trim(),
          category,
          sort: Number(sort) || 0,
          aliases: cleanAliases,
        },
      },
      {
        onSuccess: () => {
          onClose();
          onToast({ message: '대상 지표를 저장했습니다.', type: 'success' });
        },
        onError: (error) => onToast({ message: apiErrorMessage(error, '저장에 실패했습니다.'), type: 'warning' }),
      },
    );

  const field = { marginBottom: 14 };
  return (
    <Modal
      t={t}
      width={620}
      title={type ? `대상 지표 수정 · ${type.code}` : '대상 지표 추가'}
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} style={buttonStyle(t, 'ghost')}>취소</button>
          <button type="button" disabled={disabled} onClick={submit} style={buttonStyle(t, 'primary', disabled)}>{save.isPending ? '저장 중' : '저장'}</button>
        </>
      }
    >
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
        <div style={field}>
          <Label t={t} required={!type}>코드</Label>
          <input value={code} disabled={Boolean(type)} onChange={(e) => setCode(e.target.value.toUpperCase())} placeholder="예: US_NFP" style={{ ...inputStyle(t), opacity: type ? 0.6 : 1 }} />
        </div>
        <div style={field}>
          <Label t={t} required>제한 범위</Label>
          <select value={scope} onChange={(e) => setScope(e.target.value)} style={inputStyle(t)}>
            {SCOPE_CODES.map((c) => <option key={c} value={c}>{c} · {SCOPE_LABEL[c]}</option>)}
          </select>
        </div>
        <div style={field}>
          <Label t={t} required>이름 (한국어)</Label>
          <input value={nameKo} onChange={(e) => setNameKo(e.target.value)} style={inputStyle(t)} />
        </div>
        <div style={field}>
          <Label t={t} required>이름 (영어)</Label>
          <input value={nameEn} onChange={(e) => setNameEn(e.target.value)} style={inputStyle(t)} />
        </div>
        <div style={field}>
          <Label t={t}>분류</Label>
          <select value={category} onChange={(e) => setCategory(e.target.value as NewsCategory)} style={inputStyle(t)}>
            {Object.entries(CATEGORY_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </div>
        <div style={field}>
          <Label t={t}>표시 순서</Label>
          <input type="number" value={sort} onChange={(e) => setSort(e.target.value)} style={inputStyle(t)} />
        </div>
      </div>
      <Label t={t} required>Forex Factory 이름 (통화 + 이벤트 이름, 파일과 글자가 같아야 연결됩니다)</Label>
      {aliases.map((a, index) => (
        <div key={index} style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
          <select
            value={a.country}
            onChange={(e) => setAliases(aliases.map((x, i) => (i === index ? { ...x, country: e.target.value } : x)))}
            style={{ ...inputStyle(t), width: 100 }}
          >
            {COUNTRY_CODES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <input
            value={a.title}
            onChange={(e) => setAliases(aliases.map((x, i) => (i === index ? { ...x, title: e.target.value } : x)))}
            placeholder="예: Non-Farm Employment Change"
            style={inputStyle(t)}
          />
          <button type="button" onClick={() => setAliases(aliases.filter((_, i) => i !== index))} style={buttonStyle(t, 'outline')} title="빼기">
            <X size={13} />
          </button>
        </div>
      ))}
      <button type="button" onClick={() => setAliases([...aliases, { country: scope === 'OIL' ? 'USD' : scope, title: '' }])} style={buttonStyle(t, 'ghost', false, true)}>
        <Plus size={13} /> 이름 추가
      </button>
    </Modal>
  );
}

export function EventTypesTab({ t, canUpdate, onToast }: TabProps) {
  const query = useNewsEventTypesQuery();
  const save = useSaveNewsEventTypeMutation();
  const [editing, setEditing] = useState<NewsEventType | 'new' | null>(null);
  const [scope, setScope] = useState('ALL');
  const rows = (query.data ?? []).filter((ty) => scope === 'ALL' || ty.scope_code === scope);
  const td = tdStyle(t);

  const toggle = (ty: NewsEventType) =>
    save.mutate(
      { id: ty.id, payload: { is_active: !ty.is_active } },
      {
        onSuccess: () => onToast({ message: ty.is_active ? '점검 대상에서 뺐습니다.' : '점검 대상으로 켰습니다.', type: 'success' }),
        onError: (error) => onToast({ message: apiErrorMessage(error, '저장에 실패했습니다.'), type: 'warning' }),
      },
    );

  return (
    <div style={cardStyle(t)}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 14 }}>
        <div style={{ fontSize: 12, color: t.textSec, lineHeight: 1.7 }}>
          여기 있는 지표의 발표 시각 전후에 같은 범위 종목을 체결하면 펀디드 출금 점검에 걸립니다.
          <br />
          '사용'을 끄면 이미 저장된 일정도 점검에서 빠지고 참고용으로 보입니다.
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <select value={scope} onChange={(e) => setScope(e.target.value)} style={{ ...inputStyle(t), width: 150 }}>
            <option value="ALL">전체 범위</option>
            {SCOPE_CODES.map((c) => <option key={c} value={c}>{c} · {SCOPE_LABEL[c]}</option>)}
          </select>
          {canUpdate && (
            <button type="button" onClick={() => setEditing('new')} style={buttonStyle(t, 'primary')}>
              <Plus size={14} /> 지표 추가
            </button>
          )}
        </div>
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ background: t.surface2 }}>
            {['범위', '지표', '분류', 'Forex Factory 이름', '사용', ''].map((h) => <th key={h} style={thStyle(t)}>{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((ty) => (
            <tr key={ty.id} style={{ opacity: ty.is_active ? 1 : 0.55 }}>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>{ty.scope_code}</td>
              <td style={td}>
                <div style={{ color: t.text, fontWeight: 500 }}>{ty.name_ko}</div>
                <div style={{ color: t.textHint, fontSize: 11 }}>{ty.code} · {ty.name_en}</div>
              </td>
              <td style={td}>{CATEGORY_LABEL[ty.category] ?? ty.category}</td>
              <td style={td}>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                  {ty.aliases.map((a) => (
                    <span key={a.id} style={{ padding: '2px 8px', borderRadius: 6, background: t.surface2, fontSize: 11 }}>{a.country} · {a.title}</span>
                  ))}
                </div>
              </td>
              <td style={td}>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, cursor: canUpdate ? 'pointer' : 'default' }}>
                  <input type="checkbox" checked={ty.is_active} disabled={!canUpdate || save.isPending} onChange={() => toggle(ty)} style={{ accentColor: t.accent }} />
                  {ty.is_active ? '사용' : '안 함'}
                </label>
              </td>
              <td style={{ ...td, textAlign: 'right' }}>
                {canUpdate && (
                  <button type="button" onClick={() => setEditing(ty)} style={buttonStyle(t, 'outline', false, true)}>
                    <Pencil size={12} /> 수정
                  </button>
                )}
              </td>
            </tr>
          ))}
          {query.isLoading && <EmptyRow t={t} colSpan={6}>불러오는 중입니다.</EmptyRow>}
        </tbody>
      </table>
      {editing && <EventTypeModal t={t} type={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onToast={onToast} />}
    </div>
  );
}

// ---------------------------------------------------------------- 종목 매핑

function SymbolModal({ t, symbol, initialBase, onClose, onToast }: {
  t: Theme;
  symbol: NewsSymbol | null;
  initialBase?: string;
  onClose: () => void;
  onToast: TabProps['onToast'];
}) {
  const save = useSaveNewsSymbolMutation();
  const [base, setBase] = useState(symbol?.symbol_base ?? initialBase ?? '');
  const [scopes, setScopes] = useState<string[]>(symbol?.scope_codes ?? []);
  const [note, setNote] = useState(symbol?.note ?? '');
  const cleanBase = base.trim().split('.')[0].toUpperCase();
  const disabled = save.isPending || !cleanBase;

  const submit = () =>
    save.mutate(
      { symbol: cleanBase, scope_codes: SCOPE_CODES.filter((c) => scopes.includes(c)), note: note.trim() || null },
      {
        onSuccess: () => {
          onClose();
          onToast({ message: `${cleanBase} 매핑을 저장했습니다.`, type: 'success' });
        },
        onError: (error) => onToast({ message: apiErrorMessage(error, '저장에 실패했습니다.'), type: 'warning' }),
      },
    );

  return (
    <Modal
      t={t}
      title={symbol ? `종목 매핑 수정 · ${symbol.symbol_base}` : '종목 추가'}
      onClose={onClose}
      footer={
        <>
          <button type="button" onClick={onClose} style={buttonStyle(t, 'ghost')}>취소</button>
          <button type="button" disabled={disabled} onClick={submit} style={buttonStyle(t, 'primary', disabled)}>{save.isPending ? '저장 중' : '저장'}</button>
        </>
      }
    >
      <div style={{ marginBottom: 14 }}>
        <Label t={t} required>종목 (접미사 빼고)</Label>
        <input value={base} disabled={Boolean(symbol)} onChange={(e) => setBase(e.target.value)} placeholder="예: EURUSD" style={{ ...inputStyle(t), opacity: symbol ? 0.6 : 1 }} />
        {!symbol && base.includes('.') && <div style={{ fontSize: 11, color: t.textHint, marginTop: 4 }}>'.' 뒤는 빼고 {cleanBase}로 저장합니다.</div>}
      </div>
      <Label t={t}>제한 범위 (하나도 고르지 않으면 뉴스 점검을 하지 않습니다)</Label>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 8, marginBottom: 14 }}>
        {SCOPE_CODES.map((c) => (
          <label key={c} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12, color: t.textSec, cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={scopes.includes(c)}
              onChange={(e) => setScopes(e.target.checked ? [...scopes, c] : scopes.filter((x) => x !== c))}
              style={{ accentColor: t.accent }}
            />
            {c}
          </label>
        ))}
      </div>
      <Label t={t}>메모</Label>
      <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} style={inputStyle(t)} />
    </Modal>
  );
}

export function SymbolsTab({ t, canUpdate, onToast }: TabProps) {
  const query = useNewsSymbolsQuery();
  const remove = useDeleteNewsSymbolMutation();
  const [editing, setEditing] = useState<{ symbol: NewsSymbol | null; base?: string } | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const items = query.data?.items ?? [];
  const unmapped = query.data?.unmapped ?? [];
  const td = tdStyle(t);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {unmapped.length > 0 && (
        <div style={{ ...cardStyle(t), background: t.warnBg, borderColor: 'transparent' }}>
          <div style={{ fontSize: 13, fontWeight: 600, color: t.warnText, marginBottom: 8 }}>
            펀디드 계좌가 거래했는데 매핑이 없는 종목 {unmapped.length}개
          </div>
          <div style={{ fontSize: 12, color: t.textSec, marginBottom: 10 }}>매핑이 없으면 뉴스 점검을 하지 않습니다. 범위가 없는 종목이면 범위를 비운 채 저장해 두세요.</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {unmapped.map((u) => (
              <button
                key={u.symbol_base}
                type="button"
                disabled={!canUpdate}
                onClick={() => setEditing({ symbol: null, base: u.symbol_base })}
                style={buttonStyle(t, 'outline', !canUpdate, true)}
              >
                {u.symbol_base} · {u.trade_count}건 {canUpdate && <Plus size={12} />}
              </button>
            ))}
          </div>
        </div>
      )}
      <div style={cardStyle(t)}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 14 }}>
          <div style={{ fontSize: 12, color: t.textSec, lineHeight: 1.7 }}>
            종목은 '.' 앞부분으로 봅니다 (EURUSD.ao → EURUSD). 한 종목이 여러 범위에 걸리면 그 범위 지표 발표 때 모두 점검합니다.
          </div>
          {canUpdate && (
            <button type="button" onClick={() => setEditing({ symbol: null })} style={buttonStyle(t, 'primary')}>
              <Plus size={14} /> 종목 추가
            </button>
          )}
        </div>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr style={{ background: t.surface2 }}>
              {['종목', '제한 범위', '메모', '마지막 수정', ''].map((h) => <th key={h} style={thStyle(t)}>{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {items.map((s) => (
              <tr key={s.symbol_base}>
                <td style={{ ...td, color: t.text, fontWeight: 500, fontFamily: "'DM Mono', monospace" }}>{s.symbol_base}</td>
                <td style={td}>
                  {s.scope_codes.length ? (
                    <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
                      {s.scope_codes.map((c) => <Pill key={c} color={t.accent} bg={t.accentBg}>{c}</Pill>)}
                    </div>
                  ) : (
                    <span style={{ color: t.textHint }}>없음 (점검 안 함)</span>
                  )}
                </td>
                <td style={td}>{s.note ?? '-'}</td>
                <td style={{ ...td, whiteSpace: 'nowrap' }}>{formatKst(s.updated_at)}{s.updated_by_email ? ` · ${s.updated_by_email}` : ''}</td>
                <td style={{ ...td, textAlign: 'right', whiteSpace: 'nowrap' }}>
                  {canUpdate && (
                    <span style={{ display: 'inline-flex', gap: 4 }}>
                      <button type="button" onClick={() => setEditing({ symbol: s })} style={buttonStyle(t, 'outline', false, true)}>
                        <Pencil size={12} /> 수정
                      </button>
                      <button type="button" title="삭제" onClick={() => setDeleting(s.symbol_base)} style={buttonStyle(t, 'outline', false, true)}>
                        <Trash2 size={12} />
                      </button>
                    </span>
                  )}
                </td>
              </tr>
            ))}
            {query.isLoading && <EmptyRow t={t} colSpan={5}>불러오는 중입니다.</EmptyRow>}
          </tbody>
        </table>
      </div>
      {editing && <SymbolModal t={t} symbol={editing.symbol} initialBase={editing.base} onClose={() => setEditing(null)} onToast={onToast} />}
      {deleting && (
        <Modal
          t={t}
          title={`${deleting} 매핑 삭제`}
          onClose={() => setDeleting(null)}
          footer={
            <>
              <button type="button" onClick={() => setDeleting(null)} style={buttonStyle(t, 'ghost')}>취소</button>
              <button
                type="button"
                disabled={remove.isPending}
                onClick={() =>
                  remove.mutate(deleting, {
                    onSuccess: () => {
                      setDeleting(null);
                      onToast({ message: '매핑을 삭제했습니다.', type: 'success' });
                    },
                    onError: (error) => onToast({ message: apiErrorMessage(error, '삭제에 실패했습니다.'), type: 'warning' }),
                  })
                }
                style={buttonStyle(t, 'danger', remove.isPending)}
              >
                삭제
              </button>
            </>
          }
        >
          <div style={{ fontSize: 13, color: t.textSec, lineHeight: 1.7 }}>
            삭제하면 이 종목은 '매핑 없음'이 되어 뉴스 점검을 하지 않습니다. 범위만 바꾸려면 수정을 쓰세요.
          </div>
        </Modal>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- 올리기 기록

export function ImportsTab({ t }: { t: Theme }) {
  const [page, setPage] = useState(1);
  const query = useNewsImportsQuery(page);
  const rows = query.data?.items ?? [];
  const td = tdStyle(t);
  const header = useMemo(() => ['올린 시각 (KST)', '파일', '주 (뉴욕 기준)', '저장', '추가', '변경', '다시 생김', '취소', '수정 유지', '올린 사람'], []);
  return (
    <div style={cardStyle(t)}>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ background: t.surface2 }}>{header.map((h) => <th key={h} style={thStyle(t)}>{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td style={{ ...td, whiteSpace: 'nowrap', fontFamily: "'DM Mono', monospace" }}>{formatKst(r.created_at)}</td>
              <td style={td}>{r.file_name ?? '-'} <span style={{ color: t.textHint }}>({r.file_format})</span></td>
              <td style={{ ...td, whiteSpace: 'nowrap' }}>{shortDate(r.week_start)} 주</td>
              <td style={td}>제한 {r.restricted_rows} · 참고 {r.reference_rows}</td>
              <td style={td}>{r.inserted}</td>
              <td style={td}>{r.updated}</td>
              <td style={td}>{r.restored}</td>
              <td style={td}>{r.cancelled}</td>
              <td style={td}>{r.kept_manual}</td>
              <td style={td}>{r.uploaded_by_email ?? '-'}</td>
            </tr>
          ))}
          {!query.isLoading && rows.length === 0 && <EmptyRow t={t} colSpan={10}>아직 올린 파일이 없습니다.</EmptyRow>}
        </tbody>
      </table>
      <Pager t={t} page={page} pages={query.data?.pages ?? 1} onChange={setPage} />
    </div>
  );
}
