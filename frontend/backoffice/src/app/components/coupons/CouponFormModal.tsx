import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import type { AdminCoupon, CouponIssuer, CouponTier, CreateCouponRequest } from "../../../api/coupon";
import { useCreateCouponMutation, useUpdateCouponMutation } from "../../queries/coupons";
import { useListUsersQuery } from "../../queries/users";
import { ALL_TIERS_LABEL, avatarChar, COUPON_TIERS, couponErrorMessage, generateCouponCode, toPercent } from "../../utils/coupon";
import { ACCENT, buttonStyle, FONT, inputStyle, type CouponTokens } from "./couponUi";

interface Partner {
  id: string;
  name: string;
  email: string;
}

interface CouponFormModalProps {
  t: CouponTokens;
  /** null이면 새로 발행 */
  editing: AdminCoupon | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}

const ISSUERS: { value: CouponIssuer; title: string; desc: string }[] = [
  { value: "COMPANY", title: "회사 발행", desc: "할인만 적용, 커미션 없음" },
  { value: "PARTNER", title: "담당 파트너 발행", desc: "할인 + 파트너 커미션 지급" },
];

const toRate = (percent: number) => Number((percent / 100).toFixed(4));

export function CouponFormModal({ t, editing, onClose, onSaved }: CouponFormModalProps) {
  const [issuer, setIssuer] = useState<CouponIssuer>(editing?.issuer_type ?? "COMPANY");
  const [code, setCode] = useState(editing?.code ?? "");
  const [name, setName] = useState(editing?.name ?? "");
  const [partner, setPartner] = useState<Partner | null>(
    editing?.partner_id
      ? { id: editing.partner_id, name: editing.partner_name ?? editing.partner_email ?? "", email: editing.partner_email ?? "" }
      : null,
  );
  const [commission, setCommission] = useState(editing?.partner_id ? String(toPercent(editing.commission_rate)) : "");
  const [discount, setDiscount] = useState(editing ? String(toPercent(editing.discount_rate)) : "");
  const [allTiers, setAllTiers] = useState(editing ? editing.applicable_tiers.length === 0 : true);
  const [tiers, setTiers] = useState<CouponTier[]>(
    editing?.applicable_tiers.length ? editing.applicable_tiers : COUPON_TIERS.map((tier) => tier.value),
  );
  const [maxUses, setMaxUses] = useState(editing ? String(editing.max_uses) : "");
  const [from, setFrom] = useState(editing?.valid_from ?? "");
  const [until, setUntil] = useState(editing?.valid_until ?? "");
  const [isActive, setIsActive] = useState(editing?.is_active ?? true);
  const [note, setNote] = useState(editing?.note ?? "");
  const [error, setError] = useState("");
  const createMutation = useCreateCouponMutation();
  const updateMutation = useUpdateCouponMutation();
  const saving = createMutation.isPending || updateMutation.isPending;
  const company = issuer === "COMPANY";

  const input = { ...inputStyle(t), width: "100%" };
  const disabledInput: React.CSSProperties = {
    ...input, border: `1px dashed ${t.border2}`, background: t.surface3, color: t.textHint, cursor: "not-allowed",
  };
  const label: React.CSSProperties = { display: "block", fontSize: 12, fontWeight: 600, color: t.textSec, marginBottom: 6 };
  const hint: React.CSSProperties = { margin: "5px 0 0", fontSize: 12, lineHeight: 1.5, color: t.textHint };
  const check: React.CSSProperties = { accentColor: ACCENT, width: 15, height: 15, margin: 0 };
  const percentSign = <span style={{ fontSize: 14, fontWeight: 600, color: t.textSec }}>%</span>;

  function validate(): string | CreateCouponRequest {
    const couponCode = code.trim().toUpperCase();
    if (!/^[A-Z0-9_-]{3,30}$/.test(couponCode)) return "쿠폰 코드는 영문·숫자 3~30자로 입력해 주세요.";
    if (!name.trim()) return "쿠폰명을 입력해 주세요.";
    if (!company && !partner) return "담당 파트너를 회원 검색으로 지정해 주세요.";
    const commissionPct = Number(commission);
    if (!company && !(commissionPct > 0 && commissionPct <= 100)) return "담당 파트너 커미션율을 0 초과 100 이하로 입력해 주세요.";
    const discountPct = Number(discount);
    if (!(discountPct > 0 && discountPct <= 100)) return "할인율을 0 초과 100 이하로 입력해 주세요.";
    if (!allTiers && tiers.length === 0) return "적용 대상 상품을 하나 이상 선택해 주세요.";
    const uses = Number(maxUses);
    if (!Number.isInteger(uses) || uses < 1) return "총 사용 가능 횟수를 1 이상의 정수로 입력해 주세요.";
    if (!from || !until) return "유효 기간 시작일과 종료일을 모두 입력해 주세요.";
    if (from > until) return "시작일이 종료일보다 늦을 수 없습니다.";
    return {
      code: couponCode,
      name: name.trim(),
      issuer_type: issuer,
      partner_id: company ? null : partner!.id,
      commission_rate: company ? null : toRate(commissionPct),
      discount_rate: toRate(discountPct),
      applicable_tiers: allTiers ? [] : tiers,
      max_uses: uses,
      valid_from: from,
      valid_until: until,
      is_active: isActive,
      note: note.trim() || null,
    };
  }

  async function handleSave() {
    const result = validate();
    if (typeof result === "string") {
      setError(result);
      return;
    }
    setError("");
    const { code: couponCode, ...payload } = result;
    try {
      if (editing) {
        await updateMutation.mutateAsync({ couponId: editing.id, payload });
        onSaved("쿠폰이 수정되었습니다.");
      } else {
        await createMutation.mutateAsync({ code: couponCode, ...payload });
        onSaved("쿠폰이 발행되었습니다.");
      }
    } catch (err) {
      setError(couponErrorMessage(err, editing ? "쿠폰 수정에 실패했습니다." : "쿠폰 발행에 실패했습니다."));
    }
  }

  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.55)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000, padding: 24, fontFamily: FONT }}>
      <div role="dialog" aria-modal="true" aria-label={editing ? "쿠폰 수정" : "쿠폰 발행"} style={{ width: 600, maxWidth: "100%", maxHeight: "92vh", background: t.surface, color: t.text, borderRadius: 16, border: `1px solid ${t.border2}`, display: "flex", flexDirection: "column", overflow: "hidden", boxShadow: "0 24px 64px rgba(0,0,0,0.4)" }}>
        <div style={{ padding: "18px 24px", borderBottom: `1px solid ${t.border}`, display: "flex", alignItems: "center", justifyContent: "space-between", flexShrink: 0 }}>
          <span style={{ fontSize: 16, fontWeight: 700 }}>{editing ? "쿠폰 수정" : "쿠폰 발행"}</span>
          <button type="button" aria-label="닫기" onClick={onClose} style={{ background: "none", border: "none", cursor: "pointer", color: t.textSec, display: "flex", padding: 4 }}><X size={18} /></button>
        </div>

        <div style={{ padding: "20px 24px", overflowY: "auto", display: "flex", flexDirection: "column", gap: 16 }}>
          <fieldset style={{ border: 0, margin: 0, padding: 0 }}>
            <legend style={{ ...label, padding: 0 }}>발행 주체 *</legend>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 10 }}>
              {ISSUERS.map((option) => {
                const on = issuer === option.value;
                return (
                  <label key={option.value} style={{ display: "flex", gap: 10, alignItems: "flex-start", padding: "12px 14px", borderRadius: 10, cursor: "pointer", border: `2px solid ${on ? ACCENT : t.border2}`, background: on ? t.accentBg : "transparent" }}>
                    <input type="radio" name="coupon-issuer" checked={on} onChange={() => setIssuer(option.value)} style={{ margin: "2px 0 0", width: 16, height: 16, accentColor: ACCENT, flex: "none" }} />
                    <span>
                      <span style={{ display: "block", fontSize: 14, fontWeight: 700 }}>{option.title}</span>
                      <span style={{ display: "block", fontSize: 12, lineHeight: 1.5, color: t.textSec, marginTop: 2 }}>{option.desc}</span>
                    </span>
                  </label>
                );
              })}
            </div>
          </fieldset>

          <div>
            <label htmlFor="coupon-code" style={label}>쿠폰 코드 *</label>
            <div style={{ display: "flex", gap: 8 }}>
              <input id="coupon-code" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} disabled={Boolean(editing)} maxLength={30} placeholder="예: ALTOS10" style={editing ? disabledInput : input} />
              {!editing && (
                <button type="button" onClick={() => setCode(generateCouponCode(company ? null : partner?.name ?? null))} style={{ ...buttonStyle(t), background: t.surface2, fontSize: 12 }}>자동 생성</button>
              )}
            </div>
            <p style={hint}>{editing ? "발행한 쿠폰 코드는 바꿀 수 없습니다." : "유저가 결제 시 직접 입력하는 코드입니다. 영문 대문자/숫자 조합을 권장합니다."}</p>
          </div>

          <div>
            <label htmlFor="coupon-name" style={label}>쿠폰명 (관리자 식별용) *</label>
            <input id="coupon-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={100} placeholder="예: 신년 프로모션" style={input} />
          </div>

          <div>
            <label htmlFor="coupon-partner" style={label}>담당 파트너{company ? "" : " *"}</label>
            {company
              ? <input id="coupon-partner" disabled value="담당 파트너 없음" style={disabledInput} />
              : <PartnerPicker t={t} partner={partner} onChange={setPartner} />}
            <p style={hint}>{company ? "회사 발행 쿠폰은 담당 파트너를 지정하지 않습니다." : "쿠폰을 배포할 담당자를 회원 목록에서 검색하여 지정합니다."}</p>
          </div>

          <div>
            <label htmlFor="coupon-commission" style={label}>담당 파트너 커미션율{company ? "" : " *"}</label>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              {company
                ? <input id="coupon-commission" disabled value="지급 안 함" style={{ ...disabledInput, width: 160 }} />
                : <input id="coupon-commission" type="number" min="0" max="100" step="0.01" value={commission} onChange={(e) => setCommission(e.target.value)} placeholder="5" style={{ ...input, width: 160 }} />}
              {percentSign}
            </div>
            <p style={hint}>{company ? "파트너 커미션이 지급되지 않고, 챌린지 구매 시 할인만 적용됩니다." : "할인 적용 후 실제 결제 금액을 기준으로 계산되어 담당 파트너에게 지급됩니다."}</p>
          </div>

          <div>
            <label htmlFor="coupon-discount" style={label}>할인율 *</label>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <input id="coupon-discount" type="number" min="0" max="100" step="0.01" value={discount} onChange={(e) => setDiscount(e.target.value)} placeholder="10" style={{ ...input, width: 160 }} />
              {percentSign}
            </div>
            <p style={hint}>정률(%) 방식입니다. 이미 할인 중인 상품에는 할인가를 기준으로 적용됩니다.</p>
          </div>

          <div>
            <span style={label}>적용 대상</span>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, cursor: "pointer" }}>
              <input type="checkbox" checked={allTiers} onChange={(e) => setAllTiers(e.target.checked)} style={check} />
              {ALL_TIERS_LABEL}
            </label>
            {!allTiers && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 16, marginTop: 10 }}>
                {COUPON_TIERS.map((tier) => (
                  <label key={tier.value} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={tiers.includes(tier.value)}
                      onChange={() => setTiers((prev) => prev.includes(tier.value) ? prev.filter((v) => v !== tier.value) : [...prev, tier.value])}
                      style={check}
                    />
                    {tier.label}
                  </label>
                ))}
              </div>
            )}
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 14 }}>
            <div>
              <label htmlFor="coupon-max" style={label}>총 사용 가능 횟수 (선착순 인원) *</label>
              <input id="coupon-max" type="number" min="1" step="1" value={maxUses} onChange={(e) => setMaxUses(e.target.value)} placeholder="예: 100" style={input} />
              <p style={hint}>모든 회원이 합쳐서 사용할 수 있는 횟수입니다. 결제 완료 시 1회 차감됩니다.</p>
            </div>
            <div>
              <label htmlFor="coupon-per-user" style={label}>1인당 사용 제한</label>
              <input id="coupon-per-user" disabled value="1회 (중복 사용 방지)" style={disabledInput} />
              <p style={hint}>User ID 기준으로 판별합니다.</p>
            </div>
          </div>

          <div>
            <span style={label}>유효 기간 *</span>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <input type="date" aria-label="시작일" value={from} onChange={(e) => setFrom(e.target.value)} style={{ ...input, flex: 1 }} />
              <span>~</span>
              <input type="date" aria-label="종료일" value={until} onChange={(e) => setUntil(e.target.value)} style={{ ...input, flex: 1 }} />
            </div>
            <p style={hint}>한국 시간 기준으로 시작일 00:00부터 종료일 23:59까지 사용할 수 있습니다.</p>
          </div>

          <div>
            <label htmlFor="coupon-status" style={label}>상태</label>
            <select id="coupon-status" value={isActive ? "active" : "inactive"} onChange={(e) => setIsActive(e.target.value === "active")} style={{ ...input, width: 180, cursor: "pointer" }}>
              <option value="active">활성</option>
              <option value="inactive">비활성</option>
            </select>
          </div>

          <div>
            <label htmlFor="coupon-note" style={label}>메모</label>
            <input id="coupon-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} placeholder="예: 유튜브 12월 영상 고정 댓글용" style={input} />
          </div>
        </div>

        <div style={{ padding: "14px 24px", borderTop: `1px solid ${t.border}`, display: "flex", alignItems: "center", justifyContent: "flex-end", gap: 8, flexShrink: 0 }}>
          {error && <span role="alert" style={{ flex: 1, fontSize: 13, color: t.danger }}>{error}</span>}
          <button type="button" onClick={onClose} style={{ ...buttonStyle(t), padding: "0 20px" }}>취소</button>
          <button type="button" onClick={handleSave} disabled={saving} style={{ ...buttonStyle(t, true), padding: "0 24px", opacity: saving ? 0.6 : 1 }}>{saving ? "저장 중" : "저장"}</button>
        </div>
      </div>
    </div>
  );
}

function PartnerPicker({ t, partner, onChange }: { t: CouponTokens; partner: Partner | null; onChange: (partner: Partner | null) => void }) {
  const [keyword, setKeyword] = useState("");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);
  const search = useListUsersQuery({ keyword: query || null, page: 1, size: 20 });

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(keyword.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [keyword]);

  useEffect(() => {
    const close = (event: MouseEvent) => {
      if (!boxRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  if (partner) {
    return (
      <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "7px 12px", background: t.accentBg, border: `1px solid ${t.accentBd}`, borderRadius: 8 }}>
        <span aria-hidden="true" style={{ width: 30, height: 30, borderRadius: "50%", background: "rgba(124,106,247,0.22)", color: t.link, fontSize: 13, fontWeight: 700, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>{avatarChar(partner.name)}</span>
        <span style={{ flex: 1, minWidth: 0 }}>
          <span style={{ display: "block", fontSize: 13, fontWeight: 600 }}>{partner.name}</span>
          <span style={{ display: "block", fontSize: 12, color: t.textSec }}>{partner.email}</span>
        </span>
        <button type="button" aria-label="담당 파트너 선택 해제" onClick={() => onChange(null)} style={{ background: "none", border: "none", cursor: "pointer", color: t.textSec, display: "flex", padding: 6 }}><X size={16} /></button>
      </div>
    );
  }

  const members: Partner[] = query && query === keyword.trim()
    ? (search.data?.items ?? []).map((user) => ({
        id: user.id,
        name: [user.first_name, user.last_name].filter(Boolean).join(" ").trim() || user.email,
        email: user.email,
      }))
    : [];
  const message = search.isError ? "회원을 검색하지 못했습니다." : search.isFetching || query !== keyword.trim() ? "검색 중입니다." : "검색 결과가 없습니다.";

  return (
    <div ref={boxRef} style={{ position: "relative" }}>
      <input id="coupon-partner" value={keyword} onChange={(e) => { setKeyword(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} autoComplete="off" placeholder="회원 이름 또는 이메일로 검색" style={{ ...inputStyle(t), width: "100%" }} />
      {open && keyword.trim() && (
        <div style={{ position: "absolute", top: "100%", left: 0, right: 0, marginTop: 4, background: t.surface, border: `1px solid ${t.border2}`, borderRadius: 8, boxShadow: "0 8px 24px rgba(0,0,0,0.18)", zIndex: 10, maxHeight: 220, overflowY: "auto" }}>
          {members.length === 0
            ? <div style={{ padding: "12px 14px", fontSize: 13, color: t.textHint }}>{message}</div>
            : members.map((m) => (
              <button key={m.id} type="button" onClick={() => onChange(m)} style={{ width: "100%", padding: "10px 14px", background: "none", border: "none", cursor: "pointer", textAlign: "left", fontFamily: FONT, color: t.text }}>
                <span style={{ display: "block", fontSize: 13, fontWeight: 600 }}>{m.name}</span>
                <span style={{ display: "block", fontSize: 12, color: t.textSec }}>{m.email}</span>
              </button>
            ))}
        </div>
      )}
    </div>
  );
}
