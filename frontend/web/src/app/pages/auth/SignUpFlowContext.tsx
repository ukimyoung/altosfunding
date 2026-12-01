import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import { type SignUpStep1Data, type SignUpStep2Data } from '@/api/signup';

const STEP1_INITIAL_STATE: SignUpStep1Data = {
  email: '',
  password: '',
  agreeToTerms: false,
  subscribeNewsletter: false,
};

const STEP2_INITIAL_STATE: SignUpStep2Data = {
  firstName: '',
  lastName: '',
  country: 'United States',
  address: '',
  addressLine2: '',
  city: '',
  state: '',
  postalCode: '',
  phoneNumber: '',
  agreeToMarketing: false,
  confirmIdMatch: false,
};

// 추천 코드는 Google 화면을 다녀오거나(가입 화면으로 돌아오는 경우) 새로고침해도 남도록 sessionStorage에도 둔다.
const REFERRAL_STORAGE_KEY = 'altos.signupReferral';

type StoredReferral = { code: string; fromLink: boolean };

const readStoredReferral = (): StoredReferral => {
  try {
    const raw = window.sessionStorage.getItem(REFERRAL_STORAGE_KEY);
    const parsed = raw ? (JSON.parse(raw) as Partial<StoredReferral>) : {};
    return {
      code: typeof parsed.code === 'string' ? parsed.code : '',
      fromLink: parsed.fromLink === true,
    };
  } catch {
    return { code: '', fromLink: false };
  }
};

const writeStoredReferral = (value: StoredReferral) => {
  try {
    if (value.code) {
      window.sessionStorage.setItem(REFERRAL_STORAGE_KEY, JSON.stringify(value));
    } else {
      window.sessionStorage.removeItem(REFERRAL_STORAGE_KEY);
    }
  } catch {
    // 저장소를 쓸 수 없으면 화면 상태로만 유지한다.
  }
};

type SignUpFlowContextValue = {
  resetSignUpFlow: () => void;
  step1Data: SignUpStep1Data;
  setStep1Data: (data: SignUpStep1Data) => void;
  step2Data: SignUpStep2Data;
  setStep2Data: (data: SignUpStep2Data) => void;
  referralCode: string;
  setReferralCode: (value: string) => void;
  // 추천 링크(?ref=)로 들어온 코드면 true. 이때 화면에서 코드를 수정할 수 없다.
  referralFromLink: boolean;
  setReferralFromLink: (code: string) => void;
};

const SignUpFlowContext = createContext<SignUpFlowContextValue | undefined>(undefined);

export function SignUpFlowProvider({ children }: { children: ReactNode }) {
  const [step1Data, setStep1Data] = useState<SignUpStep1Data>(STEP1_INITIAL_STATE);
  const [step2Data, setStep2Data] = useState<SignUpStep2Data>(STEP2_INITIAL_STATE);
  const [referral, setReferral] = useState<StoredReferral>(readStoredReferral);

  const updateReferral = useCallback((value: StoredReferral) => {
    setReferral(value);
    writeStoredReferral(value);
  }, []);

  const setReferralCode = useCallback(
    (value: string) => {
      setReferral((current) => {
        // 링크로 들어온 코드는 바꾸지 않는다.
        if (current.fromLink) return current;
        const next = { code: value, fromLink: false };
        writeStoredReferral(next);
        return next;
      });
    },
    [],
  );

  const setReferralFromLink = useCallback(
    (code: string) => updateReferral({ code, fromLink: true }),
    [updateReferral],
  );

  const resetSignUpFlow = useCallback(() => {
    setStep1Data(STEP1_INITIAL_STATE);
    setStep2Data(STEP2_INITIAL_STATE);
    updateReferral({ code: '', fromLink: false });
  }, [updateReferral]);

  const value = useMemo(
    () => ({
      resetSignUpFlow,
      step1Data,
      setStep1Data,
      step2Data,
      setStep2Data,
      referralCode: referral.code,
      setReferralCode,
      referralFromLink: referral.fromLink,
      setReferralFromLink,
    }),
    [referral, resetSignUpFlow, setReferralCode, setReferralFromLink, step1Data, step2Data],
  );

  return (
    <SignUpFlowContext.Provider value={value}>{children}</SignUpFlowContext.Provider>
  );
}

export function useSignUpFlow() {
  const context = useContext(SignUpFlowContext);

  if (!context) {
    throw new Error('useSignUpFlow must be used within a SignUpFlowProvider.');
  }

  return context;
}
