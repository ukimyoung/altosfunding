import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import type { AdminCouponDetail, CouponUsage } from "../../../api/coupon";
import { Can } from "../../auth/Can";
import { CouponFormModal } from "../../components/coupons/CouponFormModal";
import { buttonStyle, Chip, couponTokens, FONT, inputStyle, Pager, StatCard, tdStyle, thStyle, usageBarColor, type CouponTokens } from "../../components/coupons/couponUi";
import { SEARCH_DEBOUNCE_MS } from "../../components/shared/TableFilters";
import { Toast } from "../../components/shared/Toast";
import { ROUTE_BY_PAGE_ID } from "../../config/navigation";
import { useAppShell } from "../../layouts/AppShell";
import { useCouponDetailQuery, useCouponUsagesQuery, useDeleteCouponMutation, useUpdateCouponMutation } from "../../queries/coupons";
import { ALL_TIERS_LABEL, COUPON_STATUS_LABEL, COUPON_STATUS_TONE, couponErrorMessage, formatDateTimeKST, formatRate, formatUsd, tierLabel, USAGE_STATUS_LABEL, USAGE_STATUS_TONE } from "../../utils/coupon";

const LIST_ROUTE = ROUTE_BY_PAGE_ID["coupon-management"];

export function CouponDetailPage() {
  const { dark } = useAppShell();
  const t = couponTokens(dark);
  const navigate = useNavigate();
  const couponId = Number(useParams().couponId);
  const query = useCouponDetailQuery(Number.isInteger(couponId) ? couponId : null);
  const updateMutation = useUpdateCouponMutation();
  const deleteMutation = useDeleteCouponMutation();
  const [editing, setEditing] = useState(false);
  const [toast, setToast] = useState<{ message: string; type: "success" | "warning" } | null>(null);
  const coupon = query.data;

  async function toggleActive(target: AdminCouponDetail) {
    if (target.is_active && !window.confirm("비활성화하면 이 쿠폰을 더 이상 쓸 수 없습니다. 비활성화하시겠습니까?")) return;
    try {
      await updateMutation.mutateAsync({ couponId: target.id, payload: { is_active: !target.is_active } });
      setToast({ message: target.is_active ? "쿠폰을 비활성화했습니다." : "쿠폰을 활성화했습니다.", type: "success" });
    } catch (error) {
      setToast({ message: couponErrorMessage(error, "상태를 바꾸지 못했습니다."), type: "warning" });
    }
  }

  async function handleDelete(target: AdminCouponDetail) {
    if (!window.confirm(`쿠폰 ${target.code}을(를) 삭제하시겠습니까?`)) return;
    try {
      await deleteMutation.mutateAsync(target.id);
      navigate(LIST_ROUTE, { replace: true });
    } catch (error) {
      setToast({ message: couponErrorMessage(error, "쿠폰 삭제에 실패했습니다."), type: "warning" });
    }
  }

  return (
    <div style={{ minHeight: "100vh", padding: "24px 28px 40px", background: t.pageBg, fontFamily: FONT, color: t.text }}>
      <Link to={LIST_ROUTE} style={{ display: "inline-block", padding: "6px 0", fontSize: 13, fontWeight: 600, textDecoration: "none", color: t.link }}>← 쿠폰 목록</Link>
      {!coupon ? (
        <p style={{ padding: 48, textAlign: "center", fontSize: 13, color: t.textHint }}>
          {query.isLoading ? "쿠폰 정보를 불러오는 중입니다." : "쿠폰을 찾을 수 없습니다."}
        </p>
      ) : (
        <>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 14, margin: "8px 0 22px" }}>
            <div>
              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}>
                <h1 style={{ margin: 0, fontSize: 22, fontWeight: 700 }}>{coupon.code}</h1>
                <Chip tone={COUPON_STATUS_TONE[coupon.status]} dark={dark}>{COUPON_STATUS_LABEL[coupon.status]}</Chip>
              </div>
              <p style={{ margin: "4px 0 0", fontSize: 13, color: t.textSec }}>{coupon.name}</p>
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <Can perm="coupon.update">
                <button type="button" onClick={() => setEditing(true)} style={buttonStyle(t, true)}>수정</button>
                <button type="button" disabled={updateMutation.isPending} onClick={() => toggleActive(coupon)} style={buttonStyle(t)}>{coupon.is_active ? "비활성화" : "활성화"}</button>
              </Can>
              <Can perm="coupon.delete">
                <button type="button" disabled={deleteMutation.isPending} onClick={() => handleDelete(coupon)} style={{ ...buttonStyle(t), color: t.danger }}>삭제</button>
              </Can>
            </div>
          </div>
          <Summary coupon={coupon} t={t} />
          <Settings coupon={coupon} t={t} />
          <Usages coupon={coupon} t={t} dark={dark} />
        </>
      )}

      {editing && coupon && (
        <CouponFormModal t={t} editing={coupon} onClose={() => setEditing(false)} onSaved={(message) => { setEditing(false); setToast({ message, type: "success" }); }} />
      )}
      {toast && <Toast message={toast.message} type={toast.type} dark={dark} onDone={() => setToast(null)} />}
    </div>
  );
}

function Summary({ coupon, t }: { coupon: AdminCouponDetail; t: CouponTokens }) {
  const percent = Math.min(100, (coupon.used_count / coupon.max_uses) * 100);
  const company = coupon.issuer_type === "COMPANY";
  // 회사 발행으로 바꾼 쿠폰도 예전에 지급한 커미션이 있으면 금액을 보여 준다
  const paid = coupon.summary.total_commission_amount;
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 14, marginBottom: 20 }}>
      <StatCard t={t} label="사용 횟수" value={`${coupon.used_count.toLocaleString()} / ${coupon.max_uses.toLocaleString()}회`} caption={`잔여 ${(coupon.max_uses - coupon.used_count).toLocaleString()}회`}>
        <div aria-hidden="true" style={{ height: 5, borderRadius: 3, background: t.surface3, overflow: "hidden", margin: "8px 0 6px" }}>
          <div style={{ width: `${percent}%`, height: "100%", background: usageBarColor(percent) }} />
        </div>
      </StatCard>
      <StatCard t={t} label="누적 결제 금액" value={formatUsd(coupon.summary.total_final_amount)} caption="할인 적용 후 실제 결제액" />
      <StatCard t={t} label="누적 할인 금액" value={formatUsd(coupon.summary.total_discount_amount)} caption="쿠폰으로 할인된 금액" />
      {company && paid === 0
        ? <StatCard t={t} label="파트너 커미션" value="없음" caption="회사 발행 쿠폰은 지급하지 않음" color={t.textHint} />
        : <StatCard t={t} label="파트너 커미션" value={formatUsd(paid)} caption={company ? "담당 파트너 발행일 때 지급한 금액" : `최종 결제 금액의 ${formatRate(coupon.commission_rate)} 지급`} color={t.success} />}
    </div>
  );
}

function Settings({ coupon, t }: { coupon: AdminCouponDetail; t: CouponTokens }) {
  const company = coupon.issuer_type === "COMPANY";
  const rows: [string, string][] = [
    ["발행 주체", company ? "회사 발행" : "담당 파트너 발행"],
    ["담당 파트너", company ? "없음" : coupon.partner_name ?? coupon.partner_email ?? "—"],
    ["파트너 커미션 비율", company ? "지급 안 함" : formatRate(coupon.commission_rate)],
    ["할인율", `${formatRate(coupon.discount_rate)} (상품 할인가 기준)`],
    ["적용 대상", coupon.applicable_tiers.length === 0 ? ALL_TIERS_LABEL : tierLabel(coupon.applicable_tiers)],
    ["유효 기간 (한국 시간)", `${coupon.valid_from} 00:00 ~ ${coupon.valid_until} 23:59`],
    ["최대 사용 횟수", `${coupon.max_uses.toLocaleString()}회`],
    ["1인당 사용 제한", `${coupon.per_user_limit}회`],
    ["발행 일시", formatDateTimeKST(coupon.created_at)],
    ["메모", coupon.note ?? "—"],
  ];
  return (
    <section style={{ background: t.surface, border: `1px solid ${t.border2}`, borderRadius: 14, padding: "16px 20px 10px", marginBottom: 20 }}>
      <h2 style={{ margin: "0 0 6px", fontSize: 14, fontWeight: 700 }}>쿠폰 설정</h2>
      <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 420px), 1fr))", columnGap: 48 }}>
        {rows.map(([term, value]) => (
          <div key={term} style={{ display: "flex", gap: 12, padding: "11px 0", borderBottom: `1px solid ${t.border}`, fontSize: 13 }}>
            <dt style={{ flex: "0 0 150px", color: t.textSec }}>{term}</dt>
            <dd style={{ margin: 0, minWidth: 0, fontWeight: 600, overflowWrap: "anywhere" }}>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function commissionText(usage: CouponUsage) {
  if (usage.commission_amount === 0) return "—";
  if (usage.clawed_back_amount >= usage.commission_amount) return "회수";
  return formatUsd(usage.commission_amount - usage.clawed_back_amount);
}

function Usages({ coupon, t, dark }: { coupon: AdminCouponDetail; t: CouponTokens; dark: boolean }) {
  const [search, setSearch] = useState("");
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<"" | "USED" | "REFUNDED">("");
  const [page, setPage] = useState(1);
  const query = useCouponUsagesQuery(coupon.id, { keyword: keyword || undefined, status: status || undefined, page, size: 10 });
  const items = query.data?.items ?? [];
  const pages = Math.max(1, query.data?.pages ?? 1);
  const withCommission = coupon.issuer_type === "PARTNER" || coupon.summary.total_commission_amount > 0;

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setKeyword(search.trim());
      setPage(1);
    }, SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [search]);

  const th = thStyle(t);
  const td = tdStyle(t);
  const money: React.CSSProperties = { ...td, textAlign: "right", whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" };
  const thRight: React.CSSProperties = { ...th, textAlign: "right" };
  const message = query.isLoading ? "사용 내역을 불러오는 중입니다." : query.isError ? "사용 내역을 불러오지 못했습니다." : "사용 내역이 없습니다.";

  return (
    <section style={{ background: t.surface, border: `1px solid ${t.border2}`, borderRadius: 14, overflow: "hidden" }}>
      <div style={{ padding: "14px 20px", borderBottom: `1px solid ${t.border}`, display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", justifyContent: "space-between" }}>
        <h2 style={{ margin: 0, fontSize: 14, fontWeight: 700 }}>사용 내역 {(query.data?.total ?? 0).toLocaleString()}건</h2>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
          <input type="search" aria-label="사용자 검색" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="사용자 이름 또는 이메일 검색" style={{ ...inputStyle(t), width: 260 }} />
          <select aria-label="주문 상태" value={status} onChange={(e) => { setStatus(e.target.value as typeof status); setPage(1); }} style={{ ...inputStyle(t), width: 130, cursor: "pointer" }}>
            <option value="">전체 상태</option>
            <option value="USED">정상</option>
            <option value="REFUNDED">환불</option>
          </select>
        </div>
      </div>
      <div style={{ overflowX: "auto" }}>
        <table style={{ width: "100%", minWidth: 1060, borderCollapse: "collapse" }}>
          <thead>
            <tr>
              <th scope="col" style={th}>사용 일시</th>
              <th scope="col" style={th}>사용자</th>
              <th scope="col" style={th}>상품</th>
              <th scope="col" style={thRight}>결제 전 금액</th>
              <th scope="col" style={thRight}>쿠폰 할인</th>
              <th scope="col" style={thRight}>최종 결제</th>
              {withCommission && <th scope="col" style={thRight}>파트너 커미션</th>}
              <th scope="col" style={th}>상태</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr><td colSpan={withCommission ? 8 : 7} style={{ ...td, padding: 36, textAlign: "center", color: query.isError ? t.danger : t.textHint }}>{message}</td></tr>
            ) : items.map((usage) => (
              <tr key={usage.id}>
                <td style={{ ...td, whiteSpace: "nowrap", color: t.textSec }}>{formatDateTimeKST(usage.used_at)}</td>
                <td style={{ ...td, fontWeight: 600 }}>{usage.user_name}<span style={{ display: "block", fontSize: 12, fontWeight: 400, color: t.textHint, marginTop: 2 }}>{usage.user_email}</span></td>
                <td style={td}>{usage.product_name.replace(/^challenge\s+/i, "")}{usage.quantity > 1 ? ` × ${usage.quantity}` : ""}</td>
                <td style={money}>{formatUsd(usage.original_amount)}</td>
                <td style={{ ...money, color: t.danger }}>-{formatUsd(usage.discount_amount)}</td>
                <td style={{ ...money, fontWeight: 700 }}>{formatUsd(usage.final_amount)}</td>
                {withCommission && <td style={money}>{commissionText(usage)}</td>}
                <td style={td}><Chip tone={USAGE_STATUS_TONE[usage.status]} dark={dark}>{USAGE_STATUS_LABEL[usage.status]}</Chip></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div style={{ padding: "10px 20px", display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", justifyContent: "space-between" }}>
        <p style={{ margin: 0, fontSize: 12, color: t.textHint }}>환불된 주문은 사용 횟수와 누적 금액에서 제외되고, 지급된 파트너 커미션은 회수됩니다.</p>
        <Pager t={t} page={page} pages={pages} onChange={setPage} />
      </div>
    </section>
  );
}
