// 내 보안 설정 — 관리자 2단계 인증(2FA) 설정. 2FA 필수(ADMIN_2FA_REQUIRED)인데 아직 안 켠 관리자는 이 화면만 쓸 수 있다.
// Core: POST /api/v1/auth/2fa/setup·verify
import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { QRCodeSVG } from 'qrcode.react';
import { CheckCircle2, ShieldAlert, ShieldCheck } from 'lucide-react';
import { apiErrorMessage } from '../../../../api/affiliate';
import { setupTwoFactor, verifyTwoFactor } from '../../../../api/adminRbac';
import type { TwoFactorSetup } from '../../../../api/adminRbac';
import { myPermissionsQueryKey, useMyPermissionsQuery } from '../../../queries/permissions';
import { Btn, Pill, useRbacTheme } from './ui';

export function MySecurityPage({ forced = false }: { forced?: boolean }) {
  const { t, card, field } = useRbacTheme();
  const queryClient = useQueryClient();
  const { data: me } = useMyPermissionsQuery();
  const [setup, setSetup] = useState<TwoFactorSetup | null>(null);
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  const enabled = Boolean(me?.two_factor_enabled);

  const start = () => {
    setBusy(true);
    setError('');
    setupTwoFactor()
      .then(setSetup)
      .catch((e) => setError(apiErrorMessage(e, '2FA 설정을 시작하지 못했습니다.')))
      .finally(() => setBusy(false));
  };
  const verify = () => {
    setBusy(true);
    setError('');
    verifyTwoFactor(code.trim())
      .then(async () => {
        setDone(true);
        await queryClient.invalidateQueries({ queryKey: myPermissionsQueryKey });
        await queryClient.invalidateQueries({ queryKey: ['auth', 'me'] });
      })
      .catch((e) => setError(apiErrorMessage(e, '코드가 올바르지 않습니다.')))
      .finally(() => setBusy(false));
  };

  return (
    <div style={{ padding: 32, background: t.pageBg, minHeight: 'calc(100vh - 52px)', fontFamily: "'Noto Sans KR',sans-serif" }}>
      <div style={{ marginBottom: 24 }}>
        <h1 style={{ fontSize: 24, fontWeight: 600, color: t.text, margin: 0, marginBottom: 8 }}>내 보안 설정</h1>
        <p style={{ fontSize: 13, color: t.textSec, margin: 0 }}>관리자 계정은 로그인과 중요한 작업(권한 변경, 돈 승인 등)에 인증 앱의 OTP 코드를 씁니다.</p>
      </div>
      {forced && !enabled && !done && (
        <div style={{ ...card, padding: '14px 18px', marginBottom: 16, border: 'none', background: t.warnBg, color: t.warn, fontSize: 13, display: 'flex', gap: 8, alignItems: 'center' }}>
          <ShieldAlert size={16} />관리자 계정은 2단계 인증(2FA)이 필수입니다. 설정을 마쳐야 다른 메뉴를 쓸 수 있습니다.
        </div>
      )}
      <div style={{ ...card, maxWidth: 720 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 16 }}>
          <ShieldCheck size={18} color={t.accent} />
          <span style={{ fontSize: 15, fontWeight: 600, color: t.text }}>2단계 인증 (Google Authenticator 등)</span>
          <Pill tone={enabled || done ? 'ok' : 'warn'}>{enabled || done ? '사용 중' : '미설정'}</Pill>
        </div>

        {(enabled || done) && (
          <div style={{ fontSize: 13, color: t.textSec, lineHeight: 1.8 }}>
            {done && <div style={{ color: t.ok, display: 'flex', gap: 6, alignItems: 'center', marginBottom: 6 }}><CheckCircle2 size={15} />2FA를 켰습니다. 다음 로그인부터 OTP 코드를 입력합니다.</div>}
            인증 기기를 잃어버렸다면 백업 코드로 로그인하거나, 슈퍼관리자에게 '시스템 &gt; 관리자 계정'에서 2FA 초기화를 요청하세요.
            {setup && done && <BackupCodes codes={setup.backup_codes} />}
          </div>
        )}

        {!enabled && !done && !setup && (
          <div>
            <ol style={{ fontSize: 13, color: t.textSec, lineHeight: 1.9, margin: '0 0 16px', paddingLeft: 18 }}>
              <li>휴대폰에 Google Authenticator·Microsoft Authenticator 같은 인증 앱을 설치합니다.</li>
              <li>아래 '설정 시작'을 누르고 QR 코드를 앱으로 찍습니다.</li>
              <li>앱에 나온 6자리 코드를 입력하면 켜집니다.</li>
            </ol>
            <Btn onClick={start} disabled={busy}>{busy ? '준비 중' : '설정 시작'}</Btn>
          </div>
        )}

        {!enabled && !done && setup && (
          <div style={{ display: 'grid', gridTemplateColumns: '200px 1fr', gap: 24, alignItems: 'start' }}>
            <div style={{ background: '#fff', padding: 12, borderRadius: 12, border: `1px solid ${t.border}` }}>
              <QRCodeSVG value={setup.qr_uri} size={176} />
            </div>
            <div>
              <div style={{ fontSize: 12, color: t.textSec, marginBottom: 4 }}>QR을 찍을 수 없으면 이 키를 직접 입력하세요</div>
              <div style={{ fontFamily: "'DM Mono',monospace", fontSize: 12, color: t.text, wordBreak: 'break-all', marginBottom: 16 }}>{setup.secret}</div>
              <div style={{ fontSize: 12, fontWeight: 500, color: t.textSec, marginBottom: 6 }}>앱에 나온 6자리 코드</div>
              <div style={{ display: 'flex', gap: 8 }}>
                <input value={code} onChange={(e) => setCode(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && code.trim() && verify()} inputMode="numeric" autoComplete="one-time-code" placeholder="123456" style={{ ...field, width: 160, fontSize: 16, letterSpacing: 3 }} />
                <Btn onClick={verify} disabled={busy || code.trim().length < 6}>{busy ? '확인 중' : '확인하고 켜기'}</Btn>
              </div>
              <BackupCodes codes={setup.backup_codes} />
            </div>
          </div>
        )}
        {error && <div style={{ fontSize: 12, color: t.danger, marginTop: 10 }}>{error}</div>}
      </div>
    </div>
  );
}

function BackupCodes({ codes }: { codes: string[] }) {
  const { t } = useRbacTheme();
  return (
    <div style={{ marginTop: 16, padding: 12, borderRadius: 10, background: t.surface2 }}>
      <div style={{ fontSize: 12, fontWeight: 600, color: t.text, marginBottom: 6 }}>백업 코드 (지금만 보입니다. 안전한 곳에 적어 두세요)</div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, auto)', gap: '4px 14px', fontFamily: "'DM Mono',monospace", fontSize: 12, color: t.textSec }}>
        {codes.map((c) => <span key={c}>{c}</span>)}
      </div>
    </div>
  );
}
