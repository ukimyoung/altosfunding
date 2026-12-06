// 재인증 창: 역할·권한 변경, 관리자 지정·해제, 입출금·펀디드 출금 승인 전에 OTP(2FA 없으면 비밀번호)를 다시 확인한다.
// Core가 403 reauth_required를 돌려주면 api/axios.ts가 이 창을 열고, 확인되면 같은 요청을 다시 보낸다.
import { useCallback, useEffect, useRef, useState } from 'react';
import { KeyRound } from 'lucide-react';
import { requestReauth } from '@/api/adminRbac';
import { apiErrorMessage } from '@/api/affiliate';
import { setReauthRequester, setReauthToken } from '@/api/axios';
import { useMyPermissionsQuery } from '../queries/permissions';
import { tok } from '../theme/tokens';

export function ReauthDialog({ dark }: { dark: boolean }) {
  const t = tok(dark);
  const { data: me } = useMyPermissionsQuery();
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const resolver = useRef<((token: string | null) => void) | null>(null);
  const otp = me?.reauth_method !== 'password';

  useEffect(() => {
    setReauthRequester(() => new Promise<string | null>((resolve) => {
      resolver.current = resolve;
      setValue('');
      setError('');
      setOpen(true);
    }));
    return () => setReauthRequester(null);
  }, []);

  const finish = useCallback((token: string | null) => {
    resolver.current?.(token);
    resolver.current = null;
    setOpen(false);
  }, []);

  const submit = () => {
    if (!value.trim() || busy) return;
    setBusy(true);
    setError('');
    requestReauth(otp ? { code: value.trim() } : { password: value })
      .then((res) => { setReauthToken(res.reauth_token, res.expires_at); finish(res.reauth_token); })
      .catch((e) => setError(apiErrorMessage(e, otp ? 'OTP 코드가 올바르지 않습니다.' : '비밀번호가 올바르지 않습니다.')))
      .finally(() => setBusy(false));
  };

  if (!open) return null;
  return (
    <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', zIndex: 3000, display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: "'Noto Sans KR',sans-serif" }}>
      <div style={{ width: 400, background: t.surface, borderRadius: 14, border: `1px solid ${t.border}`, padding: 24 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
          <div style={{ width: 36, height: 36, borderRadius: 10, background: t.accentBg, color: t.accent, display: 'flex', alignItems: 'center', justifyContent: 'center' }}><KeyRound size={18} /></div>
          <div style={{ fontSize: 15, fontWeight: 600, color: t.text }}>본인 다시 확인</div>
        </div>
        <div style={{ fontSize: 13, color: t.textSec, lineHeight: 1.7, marginBottom: 16 }}>
          중요한 작업이라 {otp ? '인증 앱의 OTP 코드(또는 백업 코드)' : '로그인 비밀번호'}를 한 번 더 확인합니다. 확인 후 5분 동안은 다시 묻지 않습니다.
        </div>
        <input
          autoFocus
          type={otp ? 'text' : 'password'}
          inputMode={otp ? 'numeric' : undefined}
          autoComplete={otp ? 'one-time-code' : 'current-password'}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && submit()}
          placeholder={otp ? '6자리 코드' : '비밀번호'}
          style={{ width: '100%', height: 42, padding: '0 12px', borderRadius: 8, border: `1px solid ${t.border2}`, background: t.surface2, color: t.text, fontSize: otp ? 18 : 14, letterSpacing: otp ? 4 : 0, boxSizing: 'border-box', outline: 'none' }}
        />
        {error && <div style={{ fontSize: 12, color: '#DC2626', marginTop: 8 }}>{error}</div>}
        <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 18 }}>
          <button type="button" onClick={() => finish(null)} disabled={busy} style={{ height: 36, padding: '0 16px', borderRadius: 8, border: 'none', background: t.surface2, color: t.textSec, fontSize: 13, cursor: 'pointer' }}>취소</button>
          <button type="button" onClick={submit} disabled={busy || !value.trim()} style={{ height: 36, padding: '0 18px', borderRadius: 8, border: 'none', background: t.accent, color: '#fff', fontSize: 13, fontWeight: 600, cursor: busy || !value.trim() ? 'not-allowed' : 'pointer', opacity: busy || !value.trim() ? 0.6 : 1 }}>{busy ? '확인 중' : '확인'}</button>
        </div>
      </div>
    </div>
  );
}
