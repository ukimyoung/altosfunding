import { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { Link, useNavigate } from "react-router";
import type { AdminCoupon, AdminCouponStatus } from "../../../api/coupon";
import { Can } from "../../auth/Can";
import { getCouponDetailRoute } from "../../config/navigation";
import { useCouponsQuery, useCouponStatsQuery, useDeleteCouponMutation } from "../../queries/coupons";
import { COUPON_STATUS_LABEL, COUPON_STATUS_TONE, couponErrorMessage, formatRate, formatUsd, tierLabel } from "../../utils/coupon";
import { SEARCH_DEBOUNCE_MS } from "../shared/TableFilters";
import { buttonStyle, Chip, couponTokens, FONT, inputStyle, Pager, StatCard, tdStyle, thStyle, usageBarColor } from "./couponUi";
import { CouponFormModal } from "./CouponFormModal";
import { UsageDrawer } from "./UsageDrawer";

interface CouponManagementProps {
  dark: boolean;
  onToast: (message: string, type?: "success" | "warning") => void;
}

const PAGE_SIZE = 20;
const COLUMNS: [string, string][] = [
  ["쿠폰 코드", "13%"], ["쿠폰명", "17%"], ["담당 파트너", "12%"], ["할인", "15%"],
  ["사용 현황", "14%"], ["유효 기간", "11%"], ["상태", "8%"], ["관리", "10%"],
];

export function CouponManagement({ dark, onToast }: CouponManagementProps) {
  const t = couponTokens(dark);
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<AdminCouponStatus | "">("");
  const [page, setPage] = useState(1);
  const [form, setForm] = useState<{ editing: AdminCoupon | null } | null>(null);
  const [drawerCoupon, setDrawerCoupon] = useState<AdminCoupon | null>(null);
  const listQuery = useCouponsQuery({ keyword: keyword || undefined, status: status || undefined, page, size: PAGE_SIZE });
  const stats = useCouponStatsQuery().data;
  const deleteMutation = useDeleteCouponMutation();
  const coupons = listQuery.data?.items ?? [];
  const pages = listQuery.data?.pages ?? 0;

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setKeyword(search.trim());
      setPage(1);
    }, SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [search]);

  // 마지막 페이지의 쿠폰을 지워 빈 페이지가 되면 앞 페이지로
  useEffect(() => {
    if (pages > 0 && page > pages) setPage(pages);
  }, [page, pages]);

  async function handleDelete(coupon: AdminCoupon) {
    if (!window.confirm(`쿠폰 ${coupon.code}을(를) 삭제하시겠습니까?`)) return;
    try {
      await deleteMutation.mutateAsync(coupon.id);
      onToast("쿠폰이 삭제되었습니다.");
    } catch (error) {
      onToast(couponErrorMessage(error, "쿠폰 삭제에 실패했습니다."), "warning");
    }
  }

  const td = tdStyle(t);
  const sub: React.CSSProperties = { display: "block", fontSize: 12, color: t.textHint, marginTop: 2 };
  const linkButton: React.CSSProperties = { border: 0, background: "none", padding: "6px 0", fontFamily: FONT, fontSize: 13, cursor: "pointer", color: t.link };
  const count = (value: number | undefined, unit: string) => (value == null ? "—" : `${value.toLocaleString()}${unit}`);
  const message = listQuery.isLoading
    ? "쿠폰 목록을 불러오는 중입니다."
    : listQuery.isError
      ? "쿠폰 목록을 불러오지 못했습니다."
      : coupons.length === 0
        ? (keyword || status ? "검색 결과가 없습니다." : "발행된 쿠폰이 없습니다.")
        : null;

  return (
    <div style={{ padding: "24px 28px 40px", fontFamily: FONT, minHeight: "100vh", background: t.pageBg, color: t.text }}>
      <h1 style={{ fontSize: 22, fontWeight: 700, margin: 0 }}>쿠폰 관리</h1>
      <p style={{ margin: "4px 0 22px", fontSize: 13, color: t.textSec }}>할인 쿠폰을 발행하고 사용 현황을 관리합니다.</p>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 14, marginBottom: 24 }}>
        <StatCard t={t} label="발행된 쿠폰" value={count(stats?.total_coupons, "건")} caption="전체 등록 건수" />
        <StatCard t={t} label="활성 쿠폰" value={count(stats?.active_coupons, "건")} caption="현재 사용 가능" color={t.success} />
        <StatCard t={t} label="총 사용 횟수" value={count(stats?.total_usage_count, "회")} caption="전체 쿠폰 합산" />
        <StatCard t={t} label="할인 적용 총액" value={stats ? formatUsd(stats.total_discount_amount) : "—"} caption="누적 할인 금액" />
      </div>

      <div style={{ background: t.surface, border: `1px solid ${t.border2}`, borderRadius: 14, overflow: "hidden" }}>
        <div style={{ padding: "14px 20px", borderBottom: `1px solid ${t.border}`, display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <h2 style={{ margin: 0, fontSize: 14, fontWeight: 700 }}>쿠폰 목록</h2>
          <Can perm="coupon.create">
            <button type="button" onClick={() => setForm({ editing: null })} style={{ ...buttonStyle(t, true), display: "flex", alignItems: "center", gap: 6 }}>
              <Plus size={14} /> 쿠폰 발행
            </button>
          </Can>
        </div>

        <div style={{ padding: "12px 20px", borderBottom: `1px solid ${t.border}`, display: "flex", flexWrap: "wrap", gap: 10 }}>
          <input type="search" aria-label="쿠폰 검색" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="쿠폰 코드, 쿠폰명 또는 파트너명 검색" style={{ ...inputStyle(t), flex: "1 1 260px" }} />
          <select aria-label="상태" value={status} onChange={(e) => { setStatus(e.target.value as AdminCouponStatus | ""); setPage(1); }} style={{ ...inputStyle(t), width: 150, cursor: "pointer" }}>
            <option value="">전체 상태</option>
            {Object.entries(COUPON_STATUS_LABEL).map(([value, text]) => <option key={value} value={value}>{text}</option>)}
          </select>
          <button type="button" onClick={() => { setSearch(""); setStatus(""); setPage(1); }} style={buttonStyle(t)}>초기화</button>
        </div>

        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", minWidth: 1120, borderCollapse: "collapse" }}>
            <thead>
              <tr>{COLUMNS.map(([title, width]) => <th key={title} scope="col" style={{ ...thStyle(t), width }}>{title}</th>)}</tr>
            </thead>
            <tbody>
              {message ? (
                <tr><td colSpan={COLUMNS.length} style={{ ...td, textAlign: "center", color: listQuery.isError ? t.danger : t.textHint, padding: 36 }}>{message}</td></tr>
              ) : coupons.map((coupon) => {
                const percent = Math.min(100, (coupon.used_count / coupon.max_uses) * 100);
                return (
                  <tr
                    key={coupon.id}
                    onClick={(e) => {
                      // 행 안의 링크·버튼은 각자 동작한다
                      if (!(e.target as HTMLElement).closest("a, button")) navigate(getCouponDetailRoute(coupon.id));
                    }}
                    onMouseEnter={(e) => (e.currentTarget.style.background = t.surface2)}
                    onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
                    style={{ cursor: "pointer" }}
                  >
                    <td style={td}><Link to={getCouponDetailRoute(coupon.id)} style={{ color: t.link, fontWeight: 700, textDecoration: "none" }}>{coupon.code}</Link></td>
                    <td style={td}>{coupon.name}</td>
                    <td style={td}>
                      {coupon.issuer_type === "COMPANY" ? "회사 발행" : coupon.partner_name ?? coupon.partner_email ?? "—"}
                      <span style={sub}>{coupon.issuer_type === "COMPANY" ? "커미션 없음" : `커미션 ${formatRate(coupon.commission_rate)}`}</span>
                    </td>
                    <td style={td}>{formatRate(coupon.discount_rate)}<span style={sub}>{tierLabel(coupon.applicable_tiers)}</span></td>
                    <td style={td}>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <button type="button" title="사용 이력 보기" onClick={() => setDrawerCoupon(coupon)} style={{ ...linkButton, textDecoration: "underline", fontWeight: 600, whiteSpace: "nowrap" }}>{coupon.used_count} / {coupon.max_uses}</button>
                        <span aria-hidden="true" style={{ width: 56, height: 5, borderRadius: 3, background: t.surface3, overflow: "hidden", flexShrink: 0 }}>
                          <span style={{ display: "block", height: "100%", width: `${percent}%`, background: usageBarColor(percent) }} />
                        </span>
                      </div>
                    </td>
                    <td style={{ ...td, lineHeight: 1.6, color: t.textSec, whiteSpace: "nowrap" }}>{coupon.valid_from}<br />~ {coupon.valid_until}</td>
                    <td style={td}><Chip tone={COUPON_STATUS_TONE[coupon.status]} dark={dark}>{COUPON_STATUS_LABEL[coupon.status]}</Chip></td>
                    <td style={td}>
                      <div style={{ display: "flex", gap: 12 }}>
                        <Can perm="coupon.update"><button type="button" onClick={() => setForm({ editing: coupon })} style={linkButton}>수정</button></Can>
                        <Can perm="coupon.delete"><button type="button" onClick={() => handleDelete(coupon)} style={{ ...linkButton, color: t.danger }}>삭제</button></Can>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {pages > 1 && (
          <div style={{ padding: "10px 20px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <span style={{ fontSize: 12, color: t.textHint }}>총 {listQuery.data?.total ?? 0}건</span>
            <Pager t={t} page={page} pages={pages} onChange={setPage} />
          </div>
        )}
      </div>

      {form && (
        <CouponFormModal t={t} editing={form.editing} onClose={() => setForm(null)} onSaved={(text) => { setForm(null); onToast(text); }} />
      )}
      {drawerCoupon && (
        <UsageDrawer
          key={drawerCoupon.id}
          coupon={{ id: drawerCoupon.id, code: drawerCoupon.code, name: drawerCoupon.name, maxUses: drawerCoupon.max_uses }}
          t={t}
          onClose={() => setDrawerCoupon(null)}
        />
      )}
    </div>
  );
}
