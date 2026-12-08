import { useEffect, useMemo, useState } from 'react';
import { useAppShell } from '../../layouts/AppShell';
import { buildPaginationItems } from '../../components/shared/DataTable';
import { Toast } from '../../components/shared/Toast';
import { hasAtMostDecimals } from '../../utils/decimal';
import {
  usePayoutRulesQuery,
  useProfitSplitHistoryQuery,
  useProfitSplitSettingsQuery,
  useUpdatePayoutRulesMutation,
  useUpdateProfitSplitSettingsMutation,
} from '../../queries/payoutSettings';

type ToastType = 'success' | 'warning';

const HISTORY_PER_PAGE = 10;

export function ProfitSplitPage() {
  const { dark } = useAppShell();
  const { data: profitSplitSettings } = useProfitSplitSettingsQuery();
  const updateProfitSplitSettings = useUpdateProfitSplitSettingsMutation();
  const { data: payoutRules } = usePayoutRulesQuery();
  const updatePayoutRules = useUpdatePayoutRulesMutation();
  const [minPayoutAmount, setMinPayoutAmount] = useState('');
  const [isPayoutRulesDirty, setIsPayoutRulesDirty] = useState(false);
  const [traderRatio, setTraderRatio] = useState(80);
  const [companyRatio, setCompanyRatio] = useState(20);
  const [toast, setToast] = useState<{ message: string; type: ToastType } | null>(null);
  const [isProfitSplitDirty, setIsProfitSplitDirty] = useState(false);
  const [historyPage, setHistoryPage] = useState(1);
  const historyQueryParams = useMemo(
    () => ({
      page: historyPage,
      size: HISTORY_PER_PAGE,
    }),
    [historyPage],
  );
  const profitSplitHistoryQuery = useProfitSplitHistoryQuery(historyQueryParams);

  useEffect(() => {
    if (isProfitSplitDirty) return;
    if (typeof profitSplitSettings?.trader_pct !== 'number') return;
    setTraderRatio(profitSplitSettings.trader_pct);
    if (typeof profitSplitSettings.company_pct === 'number') {
      setCompanyRatio(profitSplitSettings.company_pct);
    }
  }, [isProfitSplitDirty, profitSplitSettings?.company_pct, profitSplitSettings?.trader_pct]);

  useEffect(() => {
    if (isPayoutRulesDirty) return;
    if (typeof payoutRules?.min_payout_amount !== 'number') return;
    setMinPayoutAmount(String(payoutRules.min_payout_amount));
  }, [isPayoutRulesDirty, payoutRules?.min_payout_amount]);

  const exampleTotal = 10000;
  const traderReceives = (exampleTotal * traderRatio) / 100;
  const companyReceives = exampleTotal - traderReceives;
  const profitSplitHistory = profitSplitHistoryQuery.data?.items ?? [];
  const historyTotal = profitSplitHistoryQuery.data?.total ?? 0;
  const historyResponsePage =
    !profitSplitHistoryQuery.isPlaceholderData && profitSplitHistoryQuery.data
      ? profitSplitHistoryQuery.data.page
      : historyPage;
  const historyPageSize = profitSplitHistoryQuery.data?.size ?? HISTORY_PER_PAGE;
  const historyTotalPages = Math.max(1, profitSplitHistoryQuery.data?.pages ?? 1);
  const safeHistoryPage = Math.min(Math.max(1, historyResponsePage), historyTotalPages);
  const historyPaginationItems = buildPaginationItems({
    currentPage: safeHistoryPage,
    totalPages: historyTotalPages,
    onPageChange: setHistoryPage,
  });
  useEffect(() => {
    if (!profitSplitHistoryQuery.data || profitSplitHistoryQuery.isPlaceholderData) return;
    if (historyPage !== safeHistoryPage) {
      setHistoryPage(safeHistoryPage);
    }
  }, [
    historyPage,
    profitSplitHistoryQuery.data,
    profitSplitHistoryQuery.isPlaceholderData,
    safeHistoryPage,
  ]);

  const t = {
    surface: dark ? '#0F1829' : '#ffffff',
    surface2: dark ? '#1A2035' : '#F4F5F7',
    border: dark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.09)',
    border2: dark ? 'rgba(255,255,255,0.14)' : 'rgba(0,0,0,0.14)',
    text: dark ? '#E8EAF0' : '#1A1A1A',
    textSec: dark ? '#8B8FA8' : '#4A4A58',
    textHint: dark ? '#5A6080' : '#A0A0AA',
    pageBg: dark ? '#0A0F1E' : '#F4F5F7',
    accent: '#7C6AF7',
    accentBg: dark ? 'rgba(124,106,247,0.12)' : 'rgba(124,106,247,0.08)',
  };

  const card = {
    background: t.surface,
    borderRadius: 14,
    border: `1px solid ${t.border}`,
    padding: '20px 24px',
  };

  const showToast = (message: string, type: ToastType = 'success') => {
    setToast({ message, type });
  };
  const formatPct = (value: number) =>
    value.toLocaleString(undefined, { maximumFractionDigits: 2 });
  const formatHistoryDate = (value: string) => {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;

    return new Intl.DateTimeFormat('ko-KR', {
      timeZone: 'Asia/Seoul',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    })
      .format(date)
      .replace(/\. /g, '.')
      .replace(/\.$/, '');
  };

  const minPayoutValue = Number(minPayoutAmount);
  const isMinPayoutInvalid =
    minPayoutAmount.trim() === '' ||
    !Number.isFinite(minPayoutValue) ||
    minPayoutValue < 0 ||
    !hasAtMostDecimals(minPayoutValue, 2);

  const handleSavePayoutRules = () => {
    if (isMinPayoutInvalid) {
      showToast('최소 출금 금액은 0 이상, 소수점 둘째 자리까지 입력할 수 있습니다.', 'warning');
      return;
    }
    updatePayoutRules.mutate(
      { min_payout_amount: minPayoutValue },
      {
        onSuccess: (data) => {
          setIsPayoutRulesDirty(false);
          setMinPayoutAmount(String(data.min_payout_amount));
          showToast('펀디드 출금 조건이 저장되었습니다.', 'success');
        },
        onError: () => {
          showToast('펀디드 출금 조건 저장에 실패했습니다.', 'warning');
        },
      },
    );
  };

  const handleSaveProfitSplit = () => {
    updateProfitSplitSettings.mutate(
      { trader_pct: traderRatio },
      {
        onSuccess: (data) => {
          setIsProfitSplitDirty(false);
          setTraderRatio(data.trader_pct);
          setCompanyRatio(data.company_pct);
          showToast('기본 분배 비율이 저장되었습니다.', 'success');
        },
        onError: () => {
          showToast('기본 분배 비율 저장에 실패했습니다.', 'warning');
        },
      },
    );
  };

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: 'calc(100vh - 52px)' }}>
      <div
        style={{
          display: 'flex',
          alignItems: 'flex-start',
          justifyContent: 'space-between',
          marginBottom: 28,
        }}
      >
        <div>
          <h1 style={{ fontSize: 24, fontWeight: 600, color: t.text, margin: 0, marginBottom: 8 }}>
            수익 분배 / 출금 조건 설정
          </h1>
          <p style={{ fontSize: 13, color: t.textSec, margin: 0 }}>
            펀디드 계좌의 수익 배분 비율과 수익 출금 조건을 설정합니다. 네트워크별 입금 주소·출금 수수료는 '암호화폐 입출금 설정'에서 관리합니다.
          </p>
        </div>
      </div>

      <div
        style={{ display: 'grid', gridTemplateColumns: '560px 1fr', gap: 20, alignItems: 'start' }}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={card}>
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                marginBottom: 20,
              }}
            >
              <div style={{ fontSize: 14, fontWeight: 600, color: t.text }}>기본 분배 비율</div>
              <button
                type="button"
                onClick={handleSaveProfitSplit}
                disabled={updateProfitSplitSettings.isPending}
                style={{
                  height: 30,
                  padding: '0 16px',
                  borderRadius: 8,
                  border: 'none',
                  background: t.accent,
                  color: '#fff',
                  fontSize: 12,
                  fontWeight: 600,
                  cursor: updateProfitSplitSettings.isPending ? 'not-allowed' : 'pointer',
                  opacity: updateProfitSplitSettings.isPending ? 0.65 : 1,
                }}
              >
                {updateProfitSplitSettings.isPending ? '저장 중' : '저장'}
              </button>
            </div>

            <div style={{ marginBottom: 20 }}>
              <div
                style={{
                  display: 'flex',
                  height: 36,
                  borderRadius: 10,
                  overflow: 'hidden',
                  border: `1px solid ${t.border}`,
                }}
              >
                <div
                  style={{
                    width: `${traderRatio}%`,
                    background: t.accent,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    transition: 'width 0.2s ease',
                  }}
                >
                  <span
                    style={{ fontSize: 12, fontWeight: 600, color: '#fff', whiteSpace: 'nowrap' }}
                  >
                    트레이더 {traderRatio}%
                  </span>
                </div>
                <div
                  style={{
                    flex: 1,
                    background: dark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.07)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    transition: 'flex 0.2s ease',
                  }}
                >
                  <span
                    style={{
                      fontSize: 12,
                      fontWeight: 600,
                      color: t.textSec,
                      whiteSpace: 'nowrap',
                    }}
                  >
                    회사 {companyRatio}%
                  </span>
                </div>
              </div>
            </div>

            <div>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginBottom: 10,
                }}
              >
                <span style={{ fontSize: 13, color: t.textSec }}>트레이더 수익 비율</span>
                <span style={{ fontSize: 16, fontWeight: 700, color: t.accent }}>
                  {traderRatio}%
                </span>
              </div>
              <input
                type="range"
                min={50}
                max={100}
                step={5}
                value={traderRatio}
                onChange={(event) => {
                  const nextTraderRatio = Number(event.target.value);
                  setIsProfitSplitDirty(true);
                  setTraderRatio(nextTraderRatio);
                  setCompanyRatio(100 - nextTraderRatio);
                }}
                style={{ width: '100%', accentColor: t.accent, cursor: 'pointer' }}
              />
              <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 4 }}>
                <span style={{ fontSize: 11, color: t.textHint }}>50%</span>
                <span style={{ fontSize: 11, color: t.textHint }}>100%</span>
              </div>
            </div>
          </div>

          <div
            style={{
              background: t.surface2,
              borderRadius: 14,
              border: `1px solid ${t.border}`,
              padding: '20px 24px',
            }}
          >
            <div style={{ fontSize: 14, fontWeight: 600, color: t.text, marginBottom: 16 }}>
              💡 적용 예시
            </div>
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'flex-start',
                gap: 16,
              }}
            >
              <span style={{ fontSize: 13, color: t.textSec, flexShrink: 0 }}>
                트레이더 수익 $10,000 발생 시
              </span>
              <div style={{ display: 'flex', gap: 24 }}>
                <div style={{ textAlign: 'right' }}>
                  <div style={{ fontSize: 11, color: t.textHint, marginBottom: 3 }}>
                    트레이더 수령
                  </div>
                  <div
                    style={{
                      fontSize: 16,
                      fontWeight: 700,
                      color: t.accent,
                      fontFamily: "'DM Mono', monospace",
                    }}
                  >
                    ${traderReceives.toLocaleString()}
                  </div>
                  <div style={{ fontSize: 11, color: t.textHint, marginTop: 2 }}>
                    {traderRatio}% 기준
                  </div>
                </div>
                <div style={{ textAlign: 'right' }}>
                  <div style={{ fontSize: 11, color: t.textHint, marginBottom: 3 }}>회사 수령</div>
                  <div
                    style={{
                      fontSize: 16,
                      fontWeight: 700,
                      color: t.text,
                      fontFamily: "'DM Mono', monospace",
                    }}
                  >
                    ${companyReceives.toLocaleString()}
                  </div>
                  <div style={{ fontSize: 11, color: t.textHint, marginTop: 2 }}>
                    {companyRatio}% 기준
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div style={card}>
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                marginBottom: 6,
              }}
            >
              <div style={{ fontSize: 14, fontWeight: 600, color: t.text }}>펀디드 출금 조건</div>
              <button
                type="button"
                onClick={handleSavePayoutRules}
                disabled={updatePayoutRules.isPending}
                style={{
                  height: 30,
                  padding: '0 16px',
                  borderRadius: 8,
                  border: 'none',
                  background: t.accent,
                  color: '#fff',
                  fontSize: 12,
                  fontWeight: 600,
                  cursor: updatePayoutRules.isPending ? 'not-allowed' : 'pointer',
                  opacity: updatePayoutRules.isPending ? 0.65 : 1,
                }}
              >
                {updatePayoutRules.isPending ? '저장 중' : '저장'}
              </button>
            </div>
            <div style={{ fontSize: 12, color: t.textSec, marginBottom: 16 }}>
              회원이 펀디드 계좌 수익 출금을 신청할 수 있는 최소 수익 금액입니다. 0이면 제한이 없습니다.
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span style={{ fontSize: 13, color: t.textSec, flexShrink: 0, width: 110 }}>최소 출금 금액</span>
              <div style={{ position: 'relative', flex: 1 }}>
                <input
                  type="number"
                  min={0}
                  step="0.01"
                  value={minPayoutAmount}
                  onChange={(event) => {
                    setIsPayoutRulesDirty(true);
                    setMinPayoutAmount(event.target.value);
                  }}
                  style={{
                    width: '100%',
                    height: 36,
                    padding: '0 56px 0 12px',
                    borderRadius: 8,
                    border: `1px solid ${isMinPayoutInvalid ? '#DC2626' : t.border}`,
                    background: t.surface2,
                    color: t.text,
                    fontSize: 13,
                  }}
                />
                <span
                  style={{
                    position: 'absolute',
                    right: 12,
                    top: '50%',
                    transform: 'translateY(-50%)',
                    fontSize: 12,
                    color: t.textHint,
                    pointerEvents: 'none',
                  }}
                >
                  USDT
                </span>
              </div>
            </div>
            <div style={{ fontSize: 11, color: t.textHint, marginTop: 8 }}>
              ※ 분배 전 수익(잔고 − 자본금) 기준. 출금 주기는 펀디드 상품별로 '펀디드 상품 수정'에서 설정합니다.
            </div>
          </div>

        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={card}>
            <div style={{ fontSize: 14, fontWeight: 600, color: t.text, marginBottom: 16 }}>
              비율 변경 이력
            </div>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'auto 1fr auto',
                gap: '0 12px',
                padding: '7px 10px',
                background: t.surface2,
                borderRadius: 8,
                marginBottom: 4,
              }}
            >
              <div style={{ fontSize: 10, fontWeight: 600, color: t.textHint }}>변경</div>
              <div style={{ fontSize: 10, fontWeight: 600, color: t.textHint }}>처리자</div>
              <div style={{ fontSize: 10, fontWeight: 600, color: t.textHint }}>일시</div>
            </div>

            {profitSplitHistoryQuery.isLoading && (
              <div
                style={{
                  padding: '24px 0',
                  textAlign: 'center',
                  fontSize: 13,
                  color: t.textHint,
                }}
              >
                비율 변경 이력을 불러오는 중입니다.
              </div>
            )}
            {profitSplitHistoryQuery.isError && (
              <div
                style={{
                  padding: '24px 0',
                  textAlign: 'center',
                  fontSize: 13,
                  color: t.textHint,
                }}
              >
                비율 변경 이력을 불러오지 못했습니다.
              </div>
            )}
            {!profitSplitHistoryQuery.isLoading &&
              !profitSplitHistoryQuery.isError &&
              profitSplitHistory.length === 0 && (
                <div
                  style={{
                    padding: '24px 0',
                    textAlign: 'center',
                    fontSize: 13,
                    color: t.textHint,
                  }}
                >
                  비율 변경 이력이 없습니다.
                </div>
              )}
            {profitSplitHistory.map((log, index) => (
              <div
                key={log.id}
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'auto 1fr auto',
                  gap: '0 12px',
                  alignItems: 'center',
                  padding: '10px 10px',
                  borderBottom:
                    index < profitSplitHistory.length - 1 ? `1px solid ${t.border}` : 'none',
                }}
              >
                <div
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    padding: '3px 9px',
                    borderRadius: 9999,
                    background: t.accentBg,
                    fontSize: 11,
                    fontWeight: 600,
                    color: t.accent,
                    fontFamily: "'DM Mono', monospace",
                    whiteSpace: 'nowrap',
                  }}
                >
                  {formatPct(log.old_pct)}% → {formatPct(log.new_pct)}%
                </div>
                <div
                  style={{
                    fontSize: 12,
                    color: t.textSec,
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {log.admin_email}
                </div>
                <div
                  style={{
                    fontSize: 11,
                    color: t.textHint,
                    fontFamily: "'DM Mono', monospace",
                    whiteSpace: 'nowrap',
                  }}
                >
                  {formatHistoryDate(log.changed_at)}
                </div>
              </div>
            ))}
            {historyTotal > 0 && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  marginTop: 14,
                  paddingTop: 12,
                  borderTop: `1px solid ${t.border}`,
                }}
              >
                <div style={{ fontSize: 11, color: t.textHint }}>
                  {(safeHistoryPage - 1) * historyPageSize + 1}-
                  {Math.min(safeHistoryPage * historyPageSize, historyTotal)} / {historyTotal}건
                </div>
                <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
                  {historyPaginationItems.map((item) => (
                    <button
                      type="button"
                      key={item.key}
                      onClick={item.onClick}
                      disabled={item.disabled}
                      style={{
                        width: 28,
                        height: 28,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        borderRadius: 6,
                        border: `1px solid ${item.active ? t.accent : t.border}`,
                        background: item.active ? t.accent : t.surface,
                        color: item.active ? '#fff' : t.text,
                        cursor: item.disabled ? 'not-allowed' : 'pointer',
                        fontSize: 12,
                        fontWeight: item.active ? 600 : 400,
                        opacity: item.disabled ? 0.4 : 1,
                      }}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {toast && (
        <Toast
          message={toast.message}
          type={toast.type}
          dark={dark}
          onDone={() => setToast(null)}
        />
      )}
    </div>
  );
}
