import type { LandingTranslations } from './types';

export const landingEn: LandingTranslations = {
  nav: {
    home: 'Home',
    howItWorks: 'How It Works',
    pricing: 'Pricing',
    testimonials: 'Testimonials',
    faq: 'FAQ',
    login: 'Login',
    getStarted: 'Get Started',
    language: 'Language',
  },

  hero: {
    tagline: 'Prop Trading 2.0: The Future of Funding',
    titlePart1: 'Transform Your Skills into',
    titlePart2: 'Real Capital',
    subtitle: 'Your talent is the engine; our capital is the fuel for your success',
    cta1: 'Get Started',
    cta2: 'View Trading Rules',
    statCapitalLabel: 'Max Capital',
    statSplitLabel: 'Profit Split',
    statPayoutLabel: 'Fast Payout',
  },

  passTicker: {
    passed: 'Passed Challenge',
    justNow: 'just now',
    minutesAgo: '{n}m ago',
    hoursAgo: '{n}h ago',
    daysAgo: '{n}d ago',
  },

  howItWorks: {
    title: 'How It Works',
    subtitle: 'Four simple steps to trading success with Altos Funding',
    cta: 'Start Your Journey',
    steps: [
      {
        title: 'Sign Up',
        description: 'Create your account and choose your preferred funding level',
      },
      {
        title: 'Pass Evaluation',
        description: 'Demonstrate your trading skills in our structured challenge',
      },
      {
        title: 'Get Verified',
        description: 'Complete KYC and receive your funded account credentials',
      },
      {
        title: 'Start Trading Funded',
        description: 'Trade with our capital and withdraw profits regularly',
      },
    ],
  },

  features: {
    title: 'Featured Our Service',
    subtitle:
      'Experience the Altos Funding advantage with cutting-edge technology and trader-first policies',
    items: [
      {
        title: 'Lightning-fast Payouts',
        description:
          'Your success, delivered instantly. Request your earnings whenever you want, and we guarantee your payout will be processed and in your account within 24 hours.',
      },
      {
        title: 'Simple & Clear Rules',
        description:
          'Forget confusing policies. We provide a clean, transparent trading environment where your strategy is the only thing that matters.',
      },
      {
        title: 'No Hidden Rules',
        description:
          'Crystal clear trading guidelines. No tricks, no hidden clauses. Trade with complete transparency and confidence.',
      },
      {
        title: '24/7 Expert Support',
        description:
          'Round-the-clock assistance from our dedicated team. Get answers instantly via live chat, email, or phone.',
      },
    ],
  },

  accounts: {
    title: 'Account Size',
    subtitle: 'Choose the funding level that matches your trading expertise',
    tierNames: ['Starter', 'Professional', 'Elite', 'Prime'],
    labels: {
      profitTarget: 'Profit Target',
      maxDrawdownEod: 'Max Drawdown (EOD)',
      minTradingDays: 'Min. Trading Days',
      consistency: 'Consistency',
      phase: 'Phase',
      tradingPeriod: 'Trading Period',
      dailyLossLimit: 'Daily Loss Limit',
      maxDrawdown: 'Max Drawdown',
      profitSplit: 'Profit Split',
      activationFee: 'Activation Fee',
      consistencyRule: 'Consistency Rule',
      none: 'None',
      daysFormat: '{n} Days',
      getStarted: 'Get Started',
      mostPopular: 'MOST POPULAR',
      bestValue: 'BEST VALUE',
      fundingCapital: 'Funding Capital',
      oneTimeFee: 'One-time Fee',
      challengeStage: 'Challenge Stage',
      fundedStage: 'Funded Stage',
      topPerformance: 'Top 10% performance',
      topPerformanceSub: 'Eligibility is limited to the top 10% of traders.',
      tooltips: {
        profitTarget: 'The target profit required to pass the challenge stage.',
        fundedProfitTarget: 'The target profit to be achieved in the funded stage.',
        maxDrawdownEod: 'Maximum allowable drawdown, checked against your equity at the end of each trading day (EOD). It is not applied in real time, so a temporary intraday loss beyond the max drawdown amount is not a breach.',
        fundedMaxDrawdownEod: 'Maximum allowable drawdown, checked against your equity at the end of each trading day (EOD). It is applied in real time, so an intraday loss beyond the max drawdown amount is also a breach.',
        dailyLossLimit: 'The maximum amount of loss permitted within a single trading day.',
        minTradingDays: 'The minimum number of days you must trade to pass the challenge stage.',
        consistency: 'The rule ensuring profits are distributed across multiple trading days.',
        tradingPeriod: 'The total number of days the challenge account can trade. Counted in trading days, this is 7 days including Saturday and Sunday (plus one day for each public holiday in the period).',
        profitSplit: 'Traders keep 80% of the profits generated, and the firm takes 20%.',
      },
    },
  },

  testimonials: {
    title: 'Testimonial',
    subtitle: 'Real success stories from our funded traders worldwide',
    trustBadge: 'Join {count} successful traders',
    items: [
      {
        quote:
          'Altos Funding transformed my trading career. The evaluation was fair, payouts are instant, and the support team is incredible. Already withdrew over $80K in profits.',
      },
      {
        quote:
          'Best prop firm hands down. The MT4 integration is seamless, rules are crystal clear, and I love the 80% profit split. This is how prop trading should be done.',
      },
      {
        quote:
          'Finally found a prop firm that actually cares about traders. Fast verification, no hidden fees, and the account manager is always available. Highly recommended!',
      },
      {
        quote:
          'The transparency and professionalism at Altos Funding is unmatched. Got funded in 24 hours after passing, and payouts arrive like clockwork. This is the real deal.',
      },
    ],
  },

  faqSection: {
    title: 'Frequently Asked Questions',
    subtitle: 'Everything you need to know about trading with Altos Funding',
    seeMore: 'See More',
  },

  footer: {
    brand:
      'Empowering traders worldwide with institutional capital and cutting-edge technology. Join the future of prop trading.',
    legalCol: 'Legal',
    resourcesCol: 'Resources',
    companyCol: 'Company',
    disclaimer: 'Disclaimer',
    privacyPolicy: 'Privacy Policy',
    terms: 'Terms',
    helpCenter: 'Help Center',
    faqLink: 'FAQ',
    aboutUs: 'About Us',
    contactUs: 'Contact Us',
    allRights: 'All rights reserved.',
    privacyPolicyBottom: 'Privacy Policy',
    termsOfService: 'Terms of Service',
    riskDisclosure: 'Risk Disclosure',
    riskWarningTitle: 'Risk Warning',
    riskWarningBody:
      'All information provided on this site is intended solely for educational purposes related to trading on financial markets and does not serve in any way as a specific investment recommendation, business recommendation, investment opportunity analysis or similar general recommendation regarding the trading of investment instruments. Altos Funding only provides services of simulated trading and educational tools for traders. The information on this site is not directed at residents in any country or jurisdiction where such distribution or use would be contrary to local laws or regulations. Altos Funding companies do not act as a broker and do not accept any deposits. The offered technical solution for the Altos Funding platforms and data feed is powered by liquidity providers.',
  },
};
