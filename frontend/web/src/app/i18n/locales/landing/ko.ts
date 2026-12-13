import type { LandingTranslations } from './types';

export const landingKo: LandingTranslations = {
  nav: {
    home: '홈',
    howItWorks: '이용 방법',
    pricing: '요금제',
    testimonials: '후기',
    faq: 'FAQ',
    login: '로그인',
    getStarted: '시작하기',
    language: '언어',
  },

  hero: {
    tagline: 'Prop Trading 2.0: 펀딩의 미래',
    titlePart1: '당신의 실력을',
    titlePart2: '실제 자본으로',
    subtitle: '당신의 재능이 엔진이라면, 우리의 자본은 성공을 향한 연료입니다',
    cta1: '시작하기',
    cta2: '거래 규칙 보기',
    statCapitalLabel: '최대 자본금',
    statSplitLabel: '수익 배분',
    statPayoutLabel: '빠른 지급',
  },

  passTicker: {
    passed: '챌린지 통과',
    justNow: '방금 전',
    minutesAgo: '{n}분 전',
    hoursAgo: '{n}시간 전',
    daysAgo: '{n}일 전',
  },

  howItWorks: {
    title: '이용 방법',
    subtitle: 'Altos Funding과 함께 트레이딩 성공을 위한 4가지 단계',
    cta: '지금 시작하기',
    steps: [
      {
        title: '회원가입',
        description: '계정을 생성하고 원하는 펀딩 규모를 선택하세요',
      },
      {
        title: '평가 통과',
        description: '체계적인 챌린지를 통해 트레이딩 실력을 증명하세요',
      },
      {
        title: '인증 완료',
        description: 'KYC를 완료하고 펀딩 계좌 접속 정보를 받으세요',
      },
      {
        title: '펀딩 트레이딩 시작',
        description: '당사 자본으로 거래하고 수익을 정기적으로 출금하세요',
      },
    ],
  },

  features: {
    title: '주요 서비스 특장점',
    subtitle: '최첨단 기술과 트레이더 우선 정책으로 Altos Funding만의 혜택을 경험하세요',
    items: [
      {
        title: '초고속 수익 지급',
        description:
          '성공의 결실을 즉시 받아보세요. 원하는 때 언제든 수익을 신청하면 24시간 이내에 계좌로 처리됩니다.',
      },
      {
        title: '단순하고 명확한 규칙',
        description:
          '복잡한 정책은 없습니다. 오직 당신의 전략만이 중요한 깔끔하고 투명한 트레이딩 환경을 제공합니다.',
      },
      {
        title: '숨겨진 규칙 없음',
        description:
          '완전히 명확한 트레이딩 가이드라인. 속임수도, 숨겨진 조항도 없습니다. 완전한 투명성으로 자신감 있게 거래하세요.',
      },
      {
        title: '24/7 전문가 지원',
        description:
          '전담 팀의 24시간 지원을 받아보세요. 라이브 채팅, 이메일, 전화를 통해 즉시 답변을 받을 수 있습니다.',
      },
    ],
  },

  accounts: {
    title: '계정 규모 선택',
    subtitle: '트레이딩 실력에 맞는 펀딩 규모를 선택하세요',
    tierNames: ['스타터', '프로페셔널', '엘리트', '프라임'],
    labels: {
      profitTarget: '수익 목표',
      maxDrawdownEod: '최대 낙폭 (EOD)',
      minTradingDays: '최소 거래일',
      consistency: '일관성',
      phase: '단계',
      tradingPeriod: '거래 기간',
      dailyLossLimit: '일일 손실 한도',
      maxDrawdown: '최대 낙폭',
      profitSplit: '수익 배분',
      activationFee: '활성화 비용',
      consistencyRule: '일관성 규칙',
      none: '없음',
      daysFormat: '{n}일',
      getStarted: '시작하기',
      mostPopular: '가장 인기',
      bestValue: '최고 가성비',
      fundingCapital: '펀딩 자본금',
      oneTimeFee: '1회 비용',
      challengeStage: '챌린지 단계',
      fundedStage: '펀딩 단계',
      topPerformance: '상위 10% 성과',
      topPerformanceSub: '트레이더 상위 10%에게만 자격이 주어집니다.',
      tooltips: {
        profitTarget: '챌린지 단계를 통과하기 위해 달성해야 하는 목표 수익금입니다.',
        fundedProfitTarget: '펀디드 단계에서 달성해야 하는 목표 수익금입니다.',
        maxDrawdownEod: '매 거래일 장 마감(EOD) 평가금액으로 판정하는 최대 허용 손실폭입니다. 실시간 미적용으로 장중에 일시적으로 최대 낙폭 금액 이상 손실시에도 위반이 아닙니다.',
        fundedMaxDrawdownEod: '매 거래일 장 마감(EOD) 평가금액으로 판정하는 최대 허용 손실폭입니다. 실시간 적용으로 장중에도 최대 낙폭 금액 이상 손실시 위반입니다.',
        dailyLossLimit: '하루 동안 허용되는 최대 손실 한도입니다.',
        minTradingDays: '챌린지 단계를 통과하려면 거래해야 하는 최소 일수입니다.',
        consistency: '특정 단일 일자에 수익이 과도하게 집중되는 것을 방지하는 일관성 룰입니다.',
        tradingPeriod: '챌린지 계좌의 거래 가능한 총 일 수 입니다. 거래일 기준으로 토/일 포함시 7일 입니다 (공휴일이 있을 경우 해당 일수만큼 추가).',
        profitSplit: '트레이더가 수익금의 80%를 가져가고 회사가 20%를 가져갑니다.',
      },
    },
  },

  testimonials: {
    title: '고객 후기',
    subtitle: '전 세계 펀딩 트레이더들의 실제 성공 스토리',
    trustBadge: '성공한 트레이더 {count}명과 함께하세요',
    items: [
      {
        quote:
          'Altos Funding이 제 트레이딩 커리어를 완전히 바꿔놓았습니다. 평가는 공정하고, 지급은 즉시 이루어지며, 지원팀은 정말 훌륭합니다. 이미 수익으로 $80K 이상을 출금했습니다.',
      },
      {
        quote:
          '단연 최고의 프롭 펌입니다. MT4 연동이 완벽하고 규칙도 매우 명확합니다. 80% 수익 배분이 특히 마음에 듭니다. 프롭 트레이딩은 이렇게 이루어져야 합니다.',
      },
      {
        quote:
          '트레이더를 진심으로 배려하는 프롭 펌을 마침내 찾았습니다. 빠른 인증, 숨겨진 수수료 없음, 항상 연락 가능한 담당자까지. 적극 추천합니다!',
      },
      {
        quote:
          'Altos Funding의 투명성과 전문성은 타의 추종을 불허합니다. 평가 통과 후 24시간 만에 펀딩을 받았고, 지급도 정시에 이루어집니다. 이것이 바로 진짜입니다.',
      },
    ],
  },

  faqSection: {
    title: '자주 묻는 질문 (FAQ)',
    subtitle: 'Altos Funding 거래에 관해 알아야 할 모든 것',
    seeMore: '더 보기',
  },

  footer: {
    brand:
      '기관 자본과 최첨단 기술로 전 세계 트레이더들에게 힘을 실어줍니다. 프롭 트레이딩의 미래에 함께하세요.',
    legalCol: '법적 고지',
    resourcesCol: '리소스',
    companyCol: '회사 소개',
    disclaimer: '면책 조항',
    privacyPolicy: '개인정보처리방침',
    terms: '이용약관',
    helpCenter: '도움말 센터',
    faqLink: 'FAQ',
    aboutUs: 'Altos Funding 소개',
    contactUs: '문의하기',
    allRights: '모든 권리 보유.',
    privacyPolicyBottom: '개인정보처리방침',
    termsOfService: '이용약관',
    riskDisclosure: '위험 공시',
    riskWarningTitle: '위험 고지',
    riskWarningBody:
      '이 사이트에 제공된 모든 정보는 금융 시장 거래와 관련된 교육 목적으로만 제공되며, 특정 투자 권고, 사업 권고, 투자 기회 분석 또는 투자 상품 거래와 관련된 일반적인 권고로 제공되지 않습니다. Altos Funding은 트레이더를 위한 모의 거래 서비스 및 교육 도구만을 제공합니다. 이 사이트의 정보는 해당 배포 또는 사용이 현지 법률이나 규정에 위배되는 국가 또는 관할권의 거주자를 대상으로 하지 않습니다. Altos Funding 회사는 브로커 역할을 하지 않으며 어떠한 예치금도 수락하지 않습니다. Altos Funding 플랫폼 및 데이터 피드를 위한 기술 솔루션은 유동성 공급자에 의해 제공됩니다.',
  },
};
