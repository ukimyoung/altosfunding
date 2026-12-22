import { useState } from "react";
import { X } from "lucide-react";
import { useCouponUsagesQuery } from "../../queries/coupons";
import { formatDateTimeKST, formatRate, formatUsd, USAGE_STATUS_LABEL } from "../../utils/coupon";

export function UsageDrawer({ coupon, t, onClose, headerMode = "coupon" }: { coupon: { id: number; code: string; name: string; maxUses: number }; t: Record<string, string>; onClose: () => void; headerMode?: "coupon" | "usage-only" }) {
  const [page, setPage] = useState(1);
  const PAGE_SIZE = 10;
  const usageQuery = useCouponUsagesQuery(coupon.id, { page, size: PAGE_SIZE });
  const pageData = usageQuery.data?.items ?? [];
  const total = usageQuery.data?.total ?? 0;
  const totalPages = usageQuery.data?.pages ?? 0;
  const start = (page - 1) * PAGE_SIZE + 1;
  const end = Math.min(page * PAGE_SIZE, total);

  const pageBtnStyle = (active: boolean, disabled?: boolean): React.CSSProperties => ({
    width: 28, height: 28, borderRadius: 6, border: active ? "none" : `1px solid ${t.border2}`,
    background: active ? "#7C6AF7" : t.surface2, color: active ? "#fff" : disabled ? t.textHint : t.textSec,
    fontSize: 12, fontFamily: "'DM Sans',sans-serif", cursor: disabled ? "default" : "pointer",
    display: "flex", alignItems: "center", justifyContent: "center", padding: 0, opacity: disabled ? 0.4 : 1,
  });

  return (
    <>
      <div onClick={onClose} style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.35)", zIndex: 900 }} />
      <div style={{ position: "fixed", top: 0, right: 0, bottom: 0, width: 480, maxWidth: "100vw", background: t.surface, borderLeft: `1px solid ${t.border2}`, zIndex: 901, display: "flex", flexDirection: "column", boxShadow: "-16px 0 48px rgba(0,0,0,0.22)" }}>
        {/* Header */}
        <div style={{ padding: "20px 20px 16px", borderBottom: `1px solid ${t.border}`, flexShrink: 0 }}>
          <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between" }}>
            <div>
              <div style={{ fontSize: 15, fontWeight: 700, color: t.text, fontFamily: "'DM Mono',monospace" }}>{coupon.code} 사용 이력</div>
              <div style={{ fontSize: 12, color: t.textSec, marginTop: 4 }}>
                {headerMode === "usage-only"
                  ? `총 ${total}건 사용`
                  : `${coupon.name} · 총 ${total}건 / ${coupon.maxUses}건 한도`}
              </div>
            </div>
            <button onClick={onClose} style={{ background: "none", border: "none", cursor: "pointer", color: t.textSec }}><X size={18} /></button>
          </div>
        </div>

        {/* Body */}
        <div style={{ flex: 1, overflowY: "auto", padding: "12px 20px", display: "flex", flexDirection: "column", gap: 10 }}>
          {usageQuery.isLoading ? (
            <div style={{ textAlign: "center", color: t.textHint, fontSize: 13, paddingTop: 48 }}>사용 이력을 불러오는 중입니다.</div>
          ) : usageQuery.isError ? (
            <div style={{ textAlign: "center", color: "#DC2626", fontSize: 13, paddingTop: 48 }}>사용 이력을 불러오지 못했습니다.</div>
          ) : total === 0 ? (
            <div style={{ textAlign: "center", color: t.textHint, fontSize: 13, paddingTop: 48 }}>아직 사용 이력이 없습니다.</div>
          ) : pageData.map((entry) => (
            <div key={entry.id} style={{ padding: "12px 14px", background: t.surface2, borderRadius: 10, border: `1px solid ${t.border}` }}>
              {/* Name row */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, marginBottom: 2 }}>
                <span style={{ minWidth: 0, flex: 1, overflowWrap: "anywhere", fontSize: 13, fontWeight: 600, color: t.text }}>{entry.user_name}</span>
                <span style={{ flexShrink: 0, whiteSpace: "nowrap", fontSize: 12, color: "#16A34A", fontWeight: 700, fontFamily: "'DM Mono',monospace" }}>
                  {formatUsd(entry.final_amount)}
                  <span style={{ fontSize: 10, fontWeight: 500, color: t.textSec, marginLeft: 4 }}>{entry.status === "USED" ? "실 결제 금액" : USAGE_STATUS_LABEL[entry.status]}</span>
                </span>
              </div>
              {/* Email */}
              <div style={{ fontSize: 11, color: t.textSec, marginBottom: 8 }}>{entry.user_email}</div>
              {/* Price breakdown */}
              <div style={{ display: "flex", gap: 10, alignItems: "center", marginBottom: 7, flexWrap: "wrap" }}>
                <span style={{ fontSize: 11, color: t.textHint }}>
                  결제 전 금액 <span style={{ fontFamily: "'DM Mono',monospace", color: t.textSec }}>{formatUsd(entry.original_amount)}</span>
                </span>
                <span style={{ color: t.border2, fontSize: 10 }}>·</span>
                <span style={{ fontSize: 11, color: t.textHint }}>
                  할인 적용 <span style={{ fontFamily: "'DM Mono',monospace", color: "#DC2626" }}>-{formatUsd(entry.discount_amount)} ({formatRate(entry.discount_rate)})</span>
                </span>
              </div>
              {/* Timestamp + order */}
              <div style={{ fontSize: 11, color: t.textHint, fontFamily: "'DM Mono',monospace" }}>
                {formatDateTimeKST(entry.used_at)} · 주문 {entry.order_id}
              </div>
            </div>
          ))}
        </div>

        {/* Pagination footer */}
        {total > 0 && (
          <div style={{ padding: "10px 20px", borderTop: `1px solid ${t.border}`, flexShrink: 0, display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <span style={{ fontSize: 11, color: t.textHint, fontFamily: "'Noto Sans KR',sans-serif" }}>
              총 {total}건 중 {start}–{end}건 표시
            </span>
            {totalPages > 1 && (
              <div style={{ display: "flex", gap: 4 }}>
                <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1} style={pageBtnStyle(false, page === 1)}>‹</button>
                {Array.from({ length: totalPages }, (_, i) => i + 1).map(p => (
                  <button key={p} onClick={() => setPage(p)} style={pageBtnStyle(p === page)}>{p}</button>
                ))}
                <button onClick={() => setPage(p => Math.min(totalPages, p + 1))} disabled={page === totalPages} style={pageBtnStyle(false, page === totalPages)}>›</button>
              </div>
            )}
          </div>
        )}
      </div>
    </>
  );
}
