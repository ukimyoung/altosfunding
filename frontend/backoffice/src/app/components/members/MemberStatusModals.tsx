import { useState } from "react";
import axios from "axios";
import type { WithdrawCheckItem } from "@/api/user";
import { useMyPermissionsQuery } from "@/app/queries/permissions";
import { useUserWithdrawCheckQuery, useWithdrawUserMutation } from "@/app/queries/users";
import { ModalCloseBtn } from "../shared/ModalCloseButton";
import { tok } from "../../theme/tokens";

export function MemberDeactivateModal({
  dark,
  onCancel,
  onConfirm,
}: {
  dark: boolean;
  onCancel: () => void;
  onConfirm: (reason: string) => void;
}) {
  const t = tok(dark);
  const [reason, setReason] = useState("");

  return (
    <div onClick={(e) => { if (e.target === e.currentTarget) onCancel(); }} style={{ position: "fixed", inset: 0, zIndex: 110, background: "rgba(0,0,0,0.45)", display: "flex", alignItems: "center", justifyContent: "center" }}>
      <div style={{ width: 420, background: t.surface, borderRadius: 16, padding: 28, boxShadow: "0 8px 32px rgba(0,0,0,0.2)", fontFamily: "'Noto Sans KR','DM Sans',sans-serif" }}>
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", marginBottom: 16 }}>
          <div style={{ width: 40, height: 40, borderRadius: "50%", background: "rgba(217,119,6,0.08)", border: "1px solid rgba(217,119,6,0.2)", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#D97706" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
          </div>
          <ModalCloseBtn onClick={onCancel} t={t} />
        </div>
        <div style={{ fontSize: 16, fontWeight: 600, color: t.text, marginBottom: 10 }}>
          회원 INACTIVE (비활성) 처리
        </div>
        <div style={{ fontSize: 13, lineHeight: 1.8, marginBottom: 16, color: t.textSec }}>
          해당 회원 계정을 비활성 처리하시겠습니까?<br /><br />
          <span style={{ color: t.text, fontWeight: 600 }}>처리 후 접속 제한:</span><br />
          • Altos Funding 사이트 — 로그인 불가<br />
          • MT4 — 접속 불가<br /><br />
          계정 데이터는 유지되며 어드민이 언제든 재활성화할 수 있습니다.
        </div>
        <div style={{ marginBottom: 20 }}>
          <div style={{ fontSize: 11, color: t.textSec, marginBottom: 6 }}>비활성 사유 (선택)</div>
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="비활성 사유를 입력하세요 (미입력 가능)"
            rows={2}
            style={{
              width: "100%",
              padding: "10px 12px",
              borderRadius: 8,
              border: `1px solid ${t.border}`,
              background: t.surface2,
              color: t.text,
              fontSize: 13,
              fontFamily: "'Noto Sans KR', sans-serif",
              resize: "vertical",
              boxSizing: "border-box",
            }}
          />
        </div>
        <div style={{ display: "flex", gap: 8, justifyContent: "center" }}>
          <button onClick={onCancel} style={{ height: 36, padding: "0 20px", borderRadius: 8, border: `1px solid ${t.border2}`, background: "transparent", color: t.textSec, fontSize: 12, fontWeight: 500, cursor: "pointer" }}>취소</button>
          <button onClick={() => onConfirm(reason.trim())} style={{ height: 36, padding: "0 20px", borderRadius: 8, border: "none", background: "rgba(217,119,6,0.12)", color: "#D97706", fontSize: 12, fontWeight: 500, cursor: "pointer" }}>비활성 처리</button>
        </div>
      </div>
    </div>
  );
}

export function MemberReactivateModal({
  dark,
  onCancel,
  onConfirm,
}: {
  dark: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const t = tok(dark);

  return (
    <div onClick={(e) => { if (e.target === e.currentTarget) onCancel(); }} style={{ position: "fixed", inset: 0, zIndex: 110, background: "rgba(0,0,0,0.45)", display: "flex", alignItems: "center", justifyContent: "center" }}>
      <div style={{ width: 420, background: t.surface, borderRadius: 16, padding: 28, boxShadow: "0 8px 32px rgba(0,0,0,0.2)", fontFamily: "'Noto Sans KR','DM Sans',sans-serif" }}>
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", marginBottom: 16 }}>
          <div style={{ width: 40, height: 40, borderRadius: "50%", background: "rgba(22,163,74,0.08)", border: "1px solid rgba(22,163,74,0.2)", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#16A34A" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="8.5" cy="7" r="4"/><polyline points="17 11 19 13 23 9"/></svg>
          </div>
          <ModalCloseBtn onClick={onCancel} t={t} />
        </div>
        <div style={{ fontSize: 16, fontWeight: 600, color: t.text, marginBottom: 10 }}>
          활성 복귀 처리
        </div>
        <div style={{ fontSize: 13, lineHeight: 1.8, marginBottom: 20, color: t.textSec }}>
          해당 회원 계정을 활성 복귀 처리하시겠습니까?<br /><br />
          • 사이트 로그인이 다시 가능해집니다<br />
          • MT4 접속이 복구됩니다
        </div>
        <div style={{ display: "flex", gap: 8, justifyContent: "center" }}>
          <button onClick={onCancel} style={{ height: 36, padding: "0 20px", borderRadius: 8, border: `1px solid ${t.border2}`, background: "transparent", color: t.textSec, fontSize: 12, fontWeight: 500, cursor: "pointer" }}>취소</button>
          <button onClick={onConfirm} style={{ height: 36, padding: "0 20px", borderRadius: 8, border: "none", background: "#16A34A", color: "#fff", fontSize: 12, fontWeight: 500, cursor: "pointer" }}>활성 복귀</button>
        </div>
      </div>
    </div>
  );
}

export function MemberBannedModal({
  dark,
  onCancel,
  onConfirm,
}: {
  dark: boolean;
  onCancel: () => void;
  onConfirm: (reason: string) => void;
}) {
  const t = tok(dark);
  const [reason, setReason] = useState("");

  return (
    <div onClick={(e) => { if (e.target === e.currentTarget) onCancel(); }} style={{ position: "fixed", inset: 0, zIndex: 110, background: "rgba(0,0,0,0.45)", display: "flex", alignItems: "center", justifyContent: "center" }}>
      <div style={{ width: 420, background: t.surface, borderRadius: 16, padding: 28, boxShadow: "0 8px 32px rgba(0,0,0,0.2)", fontFamily: "'Noto Sans KR','DM Sans',sans-serif" }}>
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", marginBottom: 16 }}>
          <div style={{ width: 40, height: 40, borderRadius: "50%", background: "rgba(220,38,38,0.08)", border: "1px solid rgba(220,38,38,0.2)", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#DC2626" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>
          </div>
          <ModalCloseBtn onClick={onCancel} t={t} />
        </div>
        <div style={{ fontSize: 16, fontWeight: 600, color: t.text, marginBottom: 10 }}>
          회원 BANNED (영구정지) 처리
        </div>
        <div style={{ fontSize: 13, lineHeight: 1.8, marginBottom: 16, color: t.textSec }}>
          해당 회원을 영구정지 처리하시겠습니까?<br /><br />
          • Altos Funding 사이트 로그인 영구 차단<br />
          • MT4 접속 영구 차단<br />
          • 보유 계좌 전체 거래 즉시 중단<br />
          • 모든 활성 포지션 강제 종료<br /><br />
          이 작업은 되돌릴 수 없습니다.
        </div>
        <div style={{ marginBottom: 20 }}>
          <div style={{ fontSize: 11, color: t.textSec, marginBottom: 6, display: "flex", gap: 4 }}>
            영구정지 사유
            <span style={{ color: "#DC2626" }}>*</span>
          </div>
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="영구정지 사유를 입력하세요"
            rows={2}
            style={{
              width: "100%",
              padding: "10px 12px",
              borderRadius: 8,
              border: `1px solid ${t.border}`,
              background: t.surface2,
              color: t.text,
              fontSize: 13,
              fontFamily: "'Noto Sans KR', sans-serif",
              resize: "vertical",
              boxSizing: "border-box",
            }}
          />
        </div>
        <div style={{ display: "flex", gap: 8, justifyContent: "center" }}>
          <button onClick={onCancel} style={{ height: 36, padding: "0 20px", borderRadius: 8, border: `1px solid ${t.border2}`, background: "transparent", color: t.textSec, fontSize: 12, fontWeight: 500, cursor: "pointer" }}>취소</button>
          <button
            onClick={() => onConfirm(reason.trim())}
            disabled={!reason.trim()}
            style={{
              height: 36,
              padding: "0 20px",
              borderRadius: 8,
              border: "none",
              background: reason.trim() ? "#DC2626" : t.surface2,
              color: reason.trim() ? "#fff" : t.textSec,
              fontSize: 12,
              fontWeight: 500,
              cursor: reason.trim() ? "pointer" : "not-allowed",
            }}
          >
            영구정지
          </button>
        </div>
      </div>
    </div>
  );
}

// 회원 탈퇴 조건 코드 → 관리자 화면 문구 ({count} {amount} {limit})
const WITHDRAW_BLOCKER_LABELS: Record<string, string> = {
  CHALLENGE_IN_PROGRESS: "진행 중이거나 발급 대기 중인 챌린지 계좌 {count}개",
  CHALLENGE_RESULT_PENDING: "양방향 거래 검토로 결과 보류 중인 챌린지 계좌 {count}개",
  FUNDED_ISSUE_PENDING: "합격 후 펀디드 계좌 미발급 챌린지 {count}개",
  FUNDED_ACTIVE: "활성 펀디드 계좌 {count}개 (수익 출금 처리 중 포함)",
  PAYOUT_PENDING: "처리 대기 중인 펀디드 수익 출금 {count}건",
  DEPOSIT_PENDING: "처리 대기 중인 입금 신청 {count}건 (USDT·원화)",
  WITHDRAWAL_PENDING: "처리 대기 중인 출금 신청 {count}건 (USDT·원화)",
  BALANCE_OVER_LIMIT: "지갑 잔액 {amount} USDT ({limit} USDT 초과)",
  NEGATIVE_BALANCE: "마이너스 지갑 잔액 {amount} USDT",
  REWARD_PENDING: "승인 대기 중인 리워드 {count}건",
};

const WITHDRAW_WARNING_LABELS: Record<string, string> = {
  HAS_REFERRALS: "이 회원의 추천 코드로 가입한 회원 {count}명 (추천 관계는 그대로 남음)",
  HAS_DOWNLINE: "제휴 조직 하위 회원 {count}명",
  IS_IB: "IB 파트너 (탈퇴 후 IB 커미션은 건너뜀)",
};

const fmtUsdt = (v?: number | null) =>
  (v ?? 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function fillWithdrawLabel(labels: Record<string, string>, item: WithdrawCheckItem) {
  const tpl = labels[item.code] ?? item.code;
  return tpl
    .replace("{count}", String(item.count))
    .replace("{amount}", fmtUsdt(item.amount))
    .replace("{limit}", fmtUsdt(item.limit));
}

function withdrawErrorMessage(error: unknown) {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as { error_code?: string; message?: string } | undefined;
    if (data?.error_code === "super_admin_required") return "강제 탈퇴는 슈퍼관리자만 할 수 있습니다.";
    if (data?.error_code === "withdraw_blocked") return "탈퇴 조건이 바뀌었습니다. 내용을 다시 확인해 주세요.";
    if (data?.message) return data.message;
  }
  return "탈퇴 처리에 실패했습니다. 다시 시도해 주세요.";
}

export function MemberWithdrawModal({
  dark,
  userId,
  onCancel,
  onWithdrawn,
}: {
  dark: boolean;
  userId: string;
  onCancel: () => void;
  onWithdrawn: (forced: boolean) => void;
}) {
  const t = tok(dark);
  const check = useUserWithdrawCheckQuery(userId, true);
  const { data: me } = useMyPermissionsQuery();
  const withdraw = useWithdrawUserMutation();
  const [agreeForfeit, setAgreeForfeit] = useState(false);
  const [forceReason, setForceReason] = useState("");
  const [error, setError] = useState("");

  const data = check.data;
  const blockers = data?.blockers ?? [];
  const warnings = data?.warnings ?? [];
  const forfeitRequired = Boolean(data?.forfeit_required);
  const isSuper = Boolean(me?.is_super);
  const blocked = blockers.length > 0;
  const canWithdraw = Boolean(data?.can_withdraw) && (!forfeitRequired || agreeForfeit) && !withdraw.isPending;
  const canForce = blocked && isSuper && forceReason.trim().length > 0 && !withdraw.isPending;

  const submit = async (force: boolean) => {
    if (force ? !canForce : !canWithdraw) return;
    setError("");
    try {
      await withdraw.mutateAsync({
        userId,
        payload: force
          ? { force: true, reason: forceReason.trim() }
          : { forfeit_balance: forfeitRequired ? agreeForfeit : false },
      });
      onWithdrawn(force);
    } catch (e) {
      setError(withdrawErrorMessage(e));
      void check.refetch();
    }
  };

  const box = (bg: string, border: string, color: string): React.CSSProperties => ({
    background: bg, border: `1px solid ${border}`, color, borderRadius: 10, padding: "12px 14px", fontSize: 12, lineHeight: 1.7, marginBottom: 14,
  });

  return (
    <div onClick={(e) => { if (e.target === e.currentTarget) onCancel(); }} style={{ position: "fixed", inset: 0, zIndex: 110, background: "rgba(0,0,0,0.45)", display: "flex", alignItems: "center", justifyContent: "center" }}>
      <div data-testid="member-withdraw-modal" style={{ width: 460, maxHeight: "90vh", overflowY: "auto", background: t.surface, borderRadius: 16, padding: 28, boxShadow: "0 8px 32px rgba(0,0,0,0.2)", fontFamily: "'Noto Sans KR','DM Sans',sans-serif" }}>
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", marginBottom: 16 }}>
          <div style={{ width: 40, height: 40, borderRadius: "50%", background: "rgba(220,38,38,0.08)", border: "1px solid rgba(220,38,38,0.2)", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#DC2626" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
          </div>
          <ModalCloseBtn onClick={onCancel} t={t} />
        </div>
        <div style={{ fontSize: 16, fontWeight: 600, color: t.text, marginBottom: 10 }}>
          회원탈퇴 처리
        </div>

        {check.isLoading && <div style={{ fontSize: 13, color: t.textSec, marginBottom: 20 }}>탈퇴 조건을 확인하는 중...</div>}
        {check.isError && (
          <div style={box("rgba(220,38,38,0.06)", "rgba(220,38,38,0.25)", "#DC2626")}>
            탈퇴 조건을 확인하지 못했습니다. 다시 시도해 주세요.
          </div>
        )}

        {data && (
          <>
            {blocked ? (
              <>
                <div style={{ fontSize: 13, lineHeight: 1.8, marginBottom: 10, color: t.textSec }}>
                  아래 사유가 있어 탈퇴 처리할 수 없습니다. 먼저 정리한 뒤 다시 시도해 주세요.
                </div>
                <div style={box("rgba(220,38,38,0.06)", "rgba(220,38,38,0.25)", "#DC2626")}>
                  {blockers.map((b) => <div key={b.code}>• {fillWithdrawLabel(WITHDRAW_BLOCKER_LABELS, b)}</div>)}
                </div>
              </>
            ) : (
              <div style={{ fontSize: 13, lineHeight: 1.8, marginBottom: 14, color: t.textSec }}>
                해당 회원 계정을 탈퇴 처리하시겠습니까?<br /><br />
                ⚠ 이 작업은 되돌릴 수 없습니다.<br />
                • 이메일·이름·전화·주소·비밀번호·2단계 인증이 삭제(익명화)되고, 모든 기기에서 로그아웃됩니다<br />
                • 회원 기록(계좌·거래·입출금 내역)은 남고, 목록의 '탈퇴' 상태로 조회됩니다<br />
                • 회원에게 탈퇴 안내 메일이 발송됩니다
              </div>
            )}

            {warnings.length > 0 && (
              <div style={box("rgba(217,119,6,0.06)", "rgba(217,119,6,0.25)", "#B45309")}>
                <div style={{ fontWeight: 600, marginBottom: 4 }}>확인 사항 (탈퇴는 가능)</div>
                {warnings.map((w) => <div key={w.code}>• {fillWithdrawLabel(WITHDRAW_WARNING_LABELS, w)}</div>)}
              </div>
            )}

            {!blocked && forfeitRequired && (
              <label style={{ ...box(t.surface2, t.border2, t.text), display: "flex", gap: 8, alignItems: "flex-start", cursor: "pointer" }}>
                <input type="checkbox" checked={agreeForfeit} onChange={(e) => setAgreeForfeit(e.target.checked)} style={{ marginTop: 3 }} />
                <span>
                  지갑 잔액 {fmtUsdt(data.balance)} USDT가 남아 있습니다. 회원이 잔액 포기에 동의했음을 확인했고,
                  이 잔액을 회사 수익(탈퇴 회원 포기 잔액)으로 처리합니다.
                </span>
              </label>
            )}

            {blocked && (
              <div style={{ borderTop: `1px solid ${t.border2}`, paddingTop: 14, marginBottom: 14 }}>
                <div style={{ fontSize: 13, fontWeight: 600, color: t.text, marginBottom: 6 }}>강제 탈퇴 (슈퍼관리자)</div>
                {isSuper ? (
                  <>
                    <div style={{ fontSize: 12, lineHeight: 1.7, color: t.textSec, marginBottom: 8 }}>
                      위 조건을 건너뛰고 탈퇴 처리합니다. MT4 계좌·지갑 잔액·대기 중인 신청은 자동으로 정리되지 않으니 직접 처리해 주세요.
                    </div>
                    <textarea
                      value={forceReason}
                      onChange={(e) => setForceReason(e.target.value.slice(0, 500))}
                      placeholder="강제 탈퇴 사유 (필수)"
                      rows={3}
                      style={{ width: "100%", boxSizing: "border-box", borderRadius: 8, border: `1px solid ${t.border2}`, background: "transparent", color: t.text, fontSize: 12, padding: 10, resize: "vertical", fontFamily: "inherit" }}
                    />
                  </>
                ) : (
                  <div style={{ fontSize: 12, color: t.textSec }}>강제 탈퇴는 슈퍼관리자만 사유를 적고 할 수 있습니다.</div>
                )}
              </div>
            )}
          </>
        )}

        {error && <div style={{ fontSize: 12, color: "#DC2626", marginBottom: 12 }}>{error}</div>}

        <div style={{ display: "flex", gap: 8, justifyContent: "center" }}>
          <button onClick={onCancel} style={{ height: 36, padding: "0 20px", borderRadius: 8, border: `1px solid ${t.border2}`, background: "transparent", color: t.textSec, fontSize: 12, fontWeight: 500, cursor: "pointer" }}>{blocked ? "닫기" : "취소"}</button>
          {check.isError && (
            <button onClick={() => void check.refetch()} style={{ height: 36, padding: "0 20px", borderRadius: 8, border: `1px solid ${t.border2}`, background: "transparent", color: t.text, fontSize: 12, fontWeight: 500, cursor: "pointer" }}>다시 확인</button>
          )}
          {data && !blocked && (
            <button onClick={() => void submit(false)} disabled={!canWithdraw} style={{ height: 36, padding: "0 20px", borderRadius: 8, border: "none", background: canWithdraw ? "#DC2626" : t.border2, color: canWithdraw ? "#fff" : t.textSec, fontSize: 12, fontWeight: 500, cursor: canWithdraw ? "pointer" : "not-allowed" }}>{withdraw.isPending ? "처리 중..." : "탈퇴 처리"}</button>
          )}
          {data && blocked && isSuper && (
            <button onClick={() => void submit(true)} disabled={!canForce} style={{ height: 36, padding: "0 20px", borderRadius: 8, border: "none", background: canForce ? "#DC2626" : t.border2, color: canForce ? "#fff" : t.textSec, fontSize: 12, fontWeight: 500, cursor: canForce ? "pointer" : "not-allowed" }}>{withdraw.isPending ? "처리 중..." : "강제 탈퇴"}</button>
          )}
        </div>
      </div>
    </div>
  );
}

// Account Inactive modal (account drawer)
