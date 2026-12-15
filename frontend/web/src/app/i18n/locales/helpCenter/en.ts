import type { HelpCenterTranslations } from './types';
import gettingStartedSignUp from '@/app/assets/help/getting-started-1.png';
import gettingStartedMyAsset from '@/app/assets/help/getting-started-2.png';
import gettingStartedDeposit from '@/app/assets/help/getting-started-3.png';
import gettingStartedChallenge from '@/app/assets/help/getting-started-4.png';
import gettingStartedEmail from '@/app/assets/help/getting-started-5.png';
import gettingStartedAccountDetail from '@/app/assets/help/getting-started-6.png';
import gettingStartedMt4 from '@/app/assets/help/getting-started-7.png';

export const helpCenterEn: HelpCenterTranslations = {
  ui: {
    pageTitle: 'How can we help you?',
    searchPlaceholder: 'Search articles, topics, or keywords...',
    browseCategories: 'Browse categories',
    categories: 'Categories',
    breadcrumbRoot: 'Help Center',
    faqSectionHeading: 'Frequently Asked Questions',
    noResultsTitle: (query) => `No results for "${query}"`,
    noResultsDesc:
      'Try a different keyword or browse a category from the left panel. Popular searches:',
    popularSearches: ['Payout', 'Rules', 'KYC', 'Withdrawal', '2FA', 'Challenge'],
    feedbackQuestion: 'Was this article helpful?',
    feedbackYes: 'Yes',
    feedbackNo: 'No',
    feedbackThanks: 'Thank you for your feedback!',
    feedbackImprove: "We'll work on improving this article.",
    moreInCategory: 'More in this category',
    onThisPage: 'On This Page',
    backToTop: 'Back to top',
    footerHome: 'Home',
    footerLogin: 'Login',
    footerSignUp: 'Sign Up',
  },
  categories: [
    {
      id: 'quick-start',
      label: 'Quick Start',
      articles: [
        {
          id: 'qs-getting-started',
          title: 'Getting Started with Altos Funding',
          content: [
            {
              id: 's1',
              type: 'p',
              text: 'Altos Funding lets you start your trading challenge in just a few steps, with no complicated setup. Follow the guide below — from sign-up to your first trade.',
            },
            { id: 's2', type: 'h2', heading: '1. Create Your Account' },
            {
              id: 's3',
              type: 'p',
              text: 'Go to the Altos Funding login page and click Sign Up. You can register quickly with your Google account, or sign up directly with your email and password.',
            },
            {
              id: 's4',
              type: 'image',
              src: gettingStartedSignUp,
              alt: 'Sign up screen',
              caption: 'altosfunding.com — Sign In / Sign Up',
            },
            {
              id: 's5',
              type: 'notice',
              text: "After signing up, click the verification link in the confirmation email to activate your account. If you don't see it, check your spam folder.",
            },
            { id: 's6', type: 'h2', heading: '2. Deposit USDT' },
            {
              id: 's7',
              type: 'p',
              text: 'Before purchasing a challenge, add funds to your account. Go to My Profile > My Asset and click the Deposit button on the Total Asset card.',
            },
            {
              id: 's8',
              type: 'image',
              src: gettingStartedMyAsset,
              alt: 'My Asset page',
              caption: 'Dashboard — My Asset',
            },
            {
              id: 's9',
              type: 'p',
              text: 'In the Deposit window: 1) enter the amount (min 50 USDT), 2) select the network (e.g. TRC-20), 3) send USDT to the address shown, then 4) paste your Transaction ID (TxID) and click Deposit.',
            },
            {
              id: 's10',
              type: 'image',
              src: gettingStartedDeposit,
              alt: 'Deposit modal',
              caption: 'Dashboard — Deposit USDT',
              narrow: true,
            },
            {
              id: 's11',
              type: 'warning',
              text: 'Only send USDT via the selected network. Using the wrong network may result in permanent loss. Deposits are credited after network confirmations.\nFor the TxID, deposits from the Binance exchange are internal transfers, so enter the 12–13 digit transfer number shown after the words "Off-chain Transfer". If you do not enter the transfer number, your deposit cannot be confirmed.',
            },
            { id: 's12', type: 'h2', heading: '3. Purchase a Challenge' },
            {
              id: 's13',
              type: 'p',
              text: 'Click Start New Challenge in the dashboard sidebar, then choose your account type: STARTER, PROFESSIONAL, ELITE, or PRIME. Pay with your USDT balance.',
            },
            {
              id: 's14',
              type: 'image',
              src: gettingStartedChallenge,
              alt: 'Challenge selection',
              caption: 'Dashboard — Start New Challenge',
            },
            { id: 's15', type: 'h2', heading: '4. Receive Your MT4 Credentials' },
            {
              id: 's16',
              type: 'p',
              text: 'Once your purchase is complete, your MT4 login credentials are sent to your email, including login, password, server, and challenge start/end times.',
            },
            {
              id: 's17',
              type: 'image',
              src: gettingStartedEmail,
              alt: 'Account email',
              caption: 'Email — Your Challenge Account is Ready',
              narrow: true,
            },
            {
              id: 's18',
              type: 'p',
              text: 'You can also view account details anytime from the Challenge menu in your dashboard.',
            },
            {
              id: 's19',
              type: 'image',
              src: gettingStartedAccountDetail,
              alt: 'Account detail',
              caption: 'Dashboard — Account Detail',
              narrow: true,
            },
            {
              id: 's20',
              type: 'notice',
              text: 'Check your Challenge Start time. Trading is only available after the start time, and you must reach your target before the end time.',
            },
            { id: 's21', type: 'h2', heading: '5. Install & Log In to MT4' },
            {
              id: 's22',
              type: 'p',
              text: 'Download MetaTrader 4 from Download Platform in the sidebar. Launch MT4, select the Altos server, and enter your login and password to connect.',
            },
            {
              id: 's23',
              type: 'tip',
              text: "Once your balance appears under the Trade tab at the bottom of MT4, you're connected.",
            },
            { id: 's24', type: 'h2', heading: '6. Place Your First Trade' },
            {
              id: 's25',
              type: 'p',
              text: 'Before placing an order, review your challenge rules (profit target and max drawdown). Select a symbol from Market Watch, then use New Order or one-click trading to Buy or Sell.',
            },
            {
              id: 's26',
              type: 'image',
              src: gettingStartedMt4,
              alt: 'MT4 terminal',
              caption: 'MetaTrader 4 — Trading Terminal',
            },
            {
              id: 's27',
              type: 'warning',
              text: 'Holding a position overnight may incur a rollover (swap) fee. Positions held over Wednesday are charged a triple (3-day) swap.',
            },
            { id: 's28', type: 'h2', heading: 'Frequently Asked Questions' },
            {
              id: 's29',
              type: 'faq',
              heading: 'What happens if I fail the challenge?',
              text: 'If you breach a challenge rule, that account is closed. You can purchase a new challenge and try again anytime.',
            },
            {
              id: 's30',
              type: 'faq',
              heading: "My deposit hasn't arrived yet.",
              text: 'Deposits are credited after the network confirms your transaction. Make sure you used the correct network and TxID.',
            },
            {
              id: 's31',
              type: 'faq',
              heading: "I didn't receive my account email.",
              text: "First, check your spam folder. If you still can't find it, you can view your account details directly from the Challenge menu in your dashboard.",
            },
            {
              id: 's32',
              type: 'faq',
              heading: 'I forgot my MT4 password.',
              text: 'Find your account number and password again in the Account Detail view under the Challenge menu.',
            },
            {
              id: 's33',
              type: 'faq',
              heading: 'Do I pass immediately when I hit the profit target?',
              text: 'Once you reach the profit target, your account is automatically reviewed after the challenge end time. Based on the result, you advance to the next stage or your funded account.',
            },
            {
              id: 's34',
              type: 'cta',
              heading: 'Ready to begin?',
              text: 'Start your trading challenge with Altos Funding today.',
              buttonLabel: 'Start New Challenge',
              href: '/my-page/start-new-challenge',
            },
          ],
        },
        {
          id: 'qs-platform-setup',
          title: 'Setting Up Your Trading Platform',
          content: [
            { id: 's1', type: 'h2', heading: 'Supported Platforms' },
            {
              id: 's2',
              type: 'p',
              text: 'Altos Funding exclusively supports MetaTrader 4 (MT4). MT4 is an industry-standard platform offering advanced charting, automated trading via Expert Advisors, and institutional-grade execution.',
            },
            { id: 's3', type: 'h2', heading: 'Downloading MT4' },
            {
              id: 's4',
              type: 'ol',
              items: [
                'Visit the Download Platform section in your dashboard.',
                'Select your operating system (Windows, macOS, iOS, Android).',
                'Install the platform using the provided installer.',
                'Use the credentials sent to your registered email to log in.',
              ],
            },
            { id: 's5', type: 'h2', heading: 'Connecting to Our Server' },
            {
              id: 's6',
              type: 'code',
              text: 'Server: MexnLimited-Demo (Challenge, Demo) or MexnLimited-Live (Funded)\nLogin: [Your Account Number]\nPassword: [Your MT4 Password]',
            },
            {
              id: 's7',
              type: 'warning',
              text: 'Never share your MT4 credentials with anyone. Altos Funding support staff will never ask for your password.',
            },
            { id: 's8', type: 'h2', heading: 'Account Credentials' },
            {
              id: 's9',
              type: 'p',
              text: 'Your MT4 login credentials are separate from your Altos Funding dashboard credentials. MT4 credentials are sent via email after your account is approved. You can reset your MT4 password from within the dashboard at any time.',
            },
          ],
        },
        {
          id: 'qs-first-trade',
          title: 'Placing Your First Trade',
          content: [
            { id: 's1', type: 'h2', heading: 'Before You Trade' },
            {
              id: 's2',
              type: 'p',
              text: 'Before placing your first trade, make sure you have reviewed all trading rules for your account stage. Rules differ between the Challenge Stage and the Funded Stage.',
            },
            {
              id: 's3',
              type: 'notice',
              text: 'You must understand and agree to all trading rules before executing any live trades.',
            },
            { id: 's4', type: 'h2', heading: 'Placing a Market Order' },
            {
              id: 's5',
              type: 'ol',
              items: [
                'Open the Market Watch panel (Ctrl+M)',
                'Right-click an instrument and select "New Order"',
                'Set your volume (lot size), stop loss, and take profit',
                'Click "Buy" or "Sell" to execute the order',
              ],
            },
            { id: 's6', type: 'h2', heading: 'Risk Management Essentials' },
            {
              id: 's7',
              type: 'ul',
              items: [
                'Never risk more than 1-2% of account equity per trade',
                'Always use a stop loss — it protects both your capital and your account status',
                'Monitor your daily drawdown throughout each trading session',
              ],
            },
          ],
        },
      ],
    },
    {
      id: 'rules',
      label: 'Rules & Guidelines',
      articles: [
        {
          id: 'rules-challenge',
          title: 'Challenge Stage Rules',
          content: [
            { id: 's1', type: 'h2', heading: 'Challenge Stage Overview' },
            {
              id: 's2',
              type: 'p',
              text: 'The Challenge Stage is an evaluation phase designed to assess your trading skills before you become eligible for a Funded Account.\n\nWhen the Challenge period ends, the Challenge rules are verified automatically. To pass the Challenge, you must meet all of the Challenge rules.',
            },
            { id: 's3', type: 'h2', heading: 'Challenge Rules' },
            {
              id: 's4',
              type: 'table',
              columns: ['Trading Rule', 'STARTER', 'PROFESSIONAL', 'ELITE', 'PRIME'],
              rows: [
                ['Funding Capital', '$10,000', '$25,000', '$50,000', '$100,000'],
                ['Profit Target', '$600', '$1,500', '$3,000', '$6,000'],
                ['Max Drawdown (EOD)', '$500', '$1,000', '$2,000', '$3,500'],
                ['Daily Loss Limit', 'None', 'None', 'None', 'None'],
                ['Min. Trading Days', '3 Days', '3 Days', '3 Days', '3 Days'],
                ['Consistency', '40%', '40%', '40%', '40%'],
                ['Trading Period(Trading Days)', '5 Days', '5 Days', '5 Days', '5 Days'],
              ],
            },
            { id: 's7', type: 'h2', heading: 'Allowed Trading Styles' },
            {
              id: 's8',
              type: 'p',
              text: 'Altos Funding does not restrict specific trading styles, but the following applies.',
            },
            {
              id: 's9',
              type: 'ul',
              items: [
                'Scalping: We do not judge a strategy by the name "scalping" alone, but using HFT or scalping programs that repeatedly open and close positions within very short periods is prohibited. Building 50% or more of your cumulative profit from patterns that are hard to replicate, such as trades held for less than 10 seconds, is also prohibited.',
                'Algorithmic Trading / EAs: Ordinary system trading and automation within approved features may be allowed. However, unapproved external programs, webhooks and HFT bots may be restricted or prohibited.',
              ],
            },
            { id: 's11', type: 'h2', heading: 'Prohibited Activities' },
            {
              id: 's12',
              type: 'ul',
              items: [
                'Tick scalping exploiting platform latency',
                'Hedging across multiple Altos Funding accounts',
                'Coordinated group trading to artificially pass evaluations',
                'Use of delayed data feeds or arbitrage strategies',
                'Swing Trading: holding positions for several days',
                'Overnight Positions: positions cannot be carried over to the next day.',
              ],
            },
            {
              id: 's13',
              type: 'warning',
              text: 'Altos Funding strictly prohibits hedging (opposite-direction) trades between your own accounts or with other users\' accounts. Accounts will be terminated immediately upon detection.\nAt Altos Funding, positions must in principle be closed on the same day and cannot be carried over to the next day. If detected, your account may be terminated.',
            },
          ],
        },
        {
          id: 'rules-funded',
          title: 'Funded Stage Rules',
          content: [
            { id: 's1', type: 'h2', heading: 'Funded Stage Overview' },
            {
              id: 's2',
              type: 'p',
              text: 'Once you successfully pass the Challenge, you will become eligible to receive a Funded Account.\n\nThere is no fixed time limit on the use of your Funded Account. Rather than focusing on maximizing short-term profits, we encourage you to adopt a disciplined and sustainable trading approach aimed at achieving consistent long-term performance.',
            },
            { id: 's3', type: 'h2', heading: 'Funded Rules' },
            {
              id: 's4',
              type: 'table',
              columns: ['Trading Rule', 'STARTER', 'PROFESSIONAL', 'ELITE', 'PRIME'],
              rows: [
                ['Funding Capital', '$10,000', '$25,000', '$50,000', '$100,000'],
                ['Profit Target', 'None', 'None', 'None', 'None'],
                ['Max Drawdown (EOD, Real-time Intraday)', '$500', '$1,000', '$2,000', '$3,500'],
                ['Daily Loss Limit', '$300', '$750', '$1,500', '$3,000'],
                ['Consistency', 'None', 'None', 'None', 'None'],
              ],
            },
            { id: 's5', type: 'h2', heading: 'Payout Eligibility' },
            {
              id: 's6',
              type: 'p',
              text: 'Once your account is active and your net profit exceeds the minimum payout threshold, you may submit a withdrawal request at any time.\n\nAll withdrawal requests are subject to a compliance review and are typically processed within a few minutes to 1 hour after submission.',
            },
          ],
        },
        {
          id: 'rules-account-reset',
          title: 'Account Reset & Retry Policy',
          content: [
            { id: 's1', type: 'h2', heading: 'What happens if you fail a challenge?' },
            {
              id: 's2',
              type: 'p',
              text: 'If you breach the maximum loss limit or any challenge rule, that challenge account is automatically closed. You can no longer trade on a closed account.',
            },
            { id: 's3', type: 'h2', heading: 'How to Retry' },
            {
              id: 's4',
              type: 'p',
              text: 'Even if you fail, you can purchase a new challenge and try again at any time.',
            },
            {
              id: 's5',
              type: 'ol',
              items: [
                'Go to Start New Challenge in your dashboard',
                'Choose your account type',
                'Pay with USDT and start your new challenge',
              ],
            },
          ],
        },
        {
          id: 'rules-news-trading',
          title: 'News Trading',
          content: [
            { id: 's1', type: 'h2', heading: 'Can I Trade During News Releases?' },
            {
              id: 's2',
              type: 'p',
              text: 'In the Challenge phase, you can trade during news releases.\n\nOn Funded accounts, trading is restricted for 5 minutes before and 5 minutes after certain major economic releases that move the market significantly, on the instruments related to that release.',
            },
            { id: 's3', type: 'h2', heading: 'Restricted Window on Funded Accounts' },
            {
              id: 's4',
              type: 'ul',
              items: [
                'The restricted window runs from 5 minutes before to 5 minutes after the scheduled release, 10 minutes in total.',
                'During the window, no order may be executed on the related instruments, including both new entries and closes. This covers orders you place yourself as well as stop loss (SL), take profit (TP) and pending orders that get filled.',
                'Positions opened more than 5 minutes before the release may be held through the window.',
              ],
            },
            {
              id: 's5',
              type: 'tip',
              text: 'If you hold positions ahead of a release, check your stop loss, take profit and pending order levels in advance so that they are not filled inside the window.',
            },
            { id: 's6', type: 'h2', heading: 'Which Instruments Are Restricted?' },
            {
              id: 's7',
              type: 'p',
              text: 'The restriction only applies to instruments that contain the currency or asset related to the release. Unrelated instruments can still be traded during the window.',
            },
            {
              id: 's8',
              type: 'notice',
              text: 'Example: when US Non-Farm Payrolls is released, EURGBP and AUDNZD can be traded, but EURUSD, USDJPY and XAUUSD cannot be opened or closed within 5 minutes before or after the release.',
            },
            { id: 's9', type: 'h2', heading: 'Restricted Releases' },
            {
              id: 's10',
              type: 'table',
              columns: ['Related Instruments', 'Releases'],
              rows: [
                ['USD: currency pairs with the US dollar, Gold (XAUUSD), Silver (XAGUSD), US stock indices, Hong Kong stock index (HK50), US Dollar Index, cryptocurrencies (BTCUSD, ETHUSD)', 'Fed interest rate decision and statement, FOMC minutes, Non-Farm Payrolls, unemployment rate and wages, Advance GDP (q/q), CPI (y/y)'],
                ['EUR: currency pairs with the euro', 'ECB main refinancing rate decision'],
                ['GBP: currency pairs with the British pound', 'Bank of England rate and MPC vote, CPI (y/y)'],
                ['CAD: currency pairs with the Canadian dollar', 'Bank of Canada rate and statement, CPI (m/m), employment change and unemployment rate'],
                ['AUD: currency pairs with the Australian dollar', 'RBA cash rate and statement, employment change and unemployment rate, CPI (m/m, y/y), GDP (q/q)'],
                ['NZD: currency pairs with the New Zealand dollar', 'RBNZ cash rate and statement, employment change and unemployment rate, CPI (q/q), GDP (q/q)'],
                ['CHF: currency pairs with the Swiss franc', 'SNB policy rate decision'],
                ['Crude oil (WTI, Brent)', 'US crude oil inventories'],
              ],
            },
            {
              id: 's11',
              type: 'p',
              links: [{ text: 'economic calendar', href: 'https://investing.com/economic-calendar' }],
              text: 'You can check release schedules on the economic calendar. Release times can change, so always check before you trade. The list of restricted releases may change under our operating policy, and any change will be reflected on this page.',
            },
            { id: 's12', type: 'h2', heading: 'What Happens If I Break This Rule?' },
            {
              id: 's13',
              type: 'warning',
              text: 'If an order on a related instrument is executed during the restricted window on a Funded account, it is treated as a rule violation, and the Funded account may be terminated after review.',
            },
            {
              id: 's14',
              type: 'p',
              text: 'There is no news-time restriction in the Challenge phase, but the prohibited activities in the Challenge rules (exploiting delayed prices, hedging across accounts, and so on) still apply during news releases.',
            },
          ],
        },
      ],
    },
    {
      id: 'accounts',
      label: 'Accounts',
      articles: [
        {
          id: 'acc-kyc',
          title: 'KYC Verification Process',
          content: [
            { id: 's1', type: 'h2', heading: 'What is KYC?' },
            {
              id: 's2',
              type: 'p',
              text: 'KYC (Know Your Customer) is an identity verification step required before using key features such as funded account withdrawals. It confirms your identity to keep your account and funds secure.',
            },
            { id: 's3', type: 'h2', heading: 'Accepted Documents' },
            {
              id: 's4',
              type: 'ul',
              items: ['ID Card', 'Passport', "Driver's License"],
            },
            { id: 's5', type: 'h2', heading: "How It's Processed" },
            {
              id: 's6',
              type: 'p',
              text: 'Your submitted documents are reviewed and processed automatically by a dedicated verification solution. There is no separate manual admin review, and in most cases the result is available shortly after submission.',
            },
            { id: 's7', type: 'h2', heading: 'Verification Statuses' },
            {
              id: 's8',
              type: 'ul',
              items: [
                'Approved — Your identity has been successfully verified.',
                'Rejected — There was an issue with your documents. You can review the reason and resubmit.',
                'Unverified — Your documents have been submitted and are being reviewed.',
                "None — You haven't started KYC verification yet.",
              ],
            },
            { id: 's9', type: 'h2', heading: "If You're Rejected" },
            {
              id: 's10',
              type: 'p',
              text: 'If your verification is rejected, you can view the reason in the KYC menu of your dashboard. The most common reasons are:',
            },
            {
              id: 's11',
              type: 'ul',
              items: [
                'The document image is blurry or hard to read due to glare',
                "The document details don't match your registration information",
                'The submitted document has expired',
              ],
            },
            {
              id: 's12',
              type: 'p',
              text: 'Please retake a clear photo of the full document in a well-lit environment and resubmit.',
            },
          ],
        },
        {
          id: 'acc-security',
          title: 'Two-Factor Authentication (2FA)',
          content: [
            { id: 's1', type: 'h2', heading: 'Why Enable 2FA' },
            {
              id: 's2',
              type: 'p',
              text: '2FA adds a critical second layer of security to your Altos Funding account. Even if someone obtains your password, they cannot access your account or request withdrawals without your 2FA code.',
            },
            { id: 's3', type: 'h2', heading: 'Supported 2FA Methods' },
            {
              id: 's4',
              type: 'ul',
              items: [
                'Email OTP: A one-time code sent to your registered email address.',
                'Google Authenticator: A time-based one-time password (TOTP) generated by the Authenticator app.',
              ],
            },
            { id: 's5', type: 'h2', heading: 'Setting Up Google Authenticator' },
            {
              id: 's6',
              type: 'ol',
              items: [
                'Go to Dashboard > Security > Two-Factor Authentication',
                'Click "Enable Google Authenticator"',
                'Download Google Authenticator on your phone',
                'Scan the QR code displayed on screen',
                'Enter the 6-digit code from the app to confirm setup',
              ],
            },
            {
              id: 's7',
              type: 'warning',
              text: 'Save your backup codes in a secure location. If you lose access to your authenticator app without backup codes, account recovery will require identity re-verification.',
            },
          ],
        },
        {
          id: 'acc-demo',
          title: 'Demo Account Usage',
          content: [
            { id: 's1', type: 'h2', heading: 'About Demo Accounts' },
            {
              id: 's2',
              type: 'p',
              text: 'Demo accounts allow you to practice trading strategies in a risk-free environment using simulated capital. All live market conditions are replicated in the demo environment.',
            },
            { id: 's3', type: 'h2', heading: 'Demo Account Limits' },
            {
              id: 's4',
              type: 'ul',
              items: [
                'Maximum of 5 demo accounts per user',
                'Demo accounts do not count toward any evaluation or funded status',
                'Demo performance is not considered in payout eligibility assessments',
              ],
            },
          ],
        },
        {
          id: 'acc-lost-mt4-credentials',
          title: 'Lost MT4 Login Credentials',
          content: [
            { id: 's1', type: 'h2', heading: 'Forgot your MT4 password?' },
            {
              id: 's2',
              type: 'p',
              text: "Your MT4 login credentials, including account number and password, for a challenge or funded account are sent by email when the account is issued. If you've lost them, you can retrieve them in the ways below.",
            },
            { id: 's3', type: 'h2', heading: 'Check in Your Dashboard' },
            {
              id: 's4',
              type: 'ol',
              items: [
                'Go to the Challenge menu in your dashboard',
                'Open the Account Detail view for that account',
                'Your MT4 Login and Password are shown there',
              ],
            },
            { id: 's5', type: 'h2', heading: 'Check your Email' },
            {
              id: 's6',
              type: 'p',
              text: 'You can also find your login details in the "Your challenge account has been issued" email sent when your account was issued. If you can\'t find it, please check your spam folder.',
            },
            { id: 's7', type: 'h2', heading: 'MT4 Server Info' },
            {
              id: 's8',
              type: 'ul',
              items: [
                {
                  text: 'Server name:',
                  items: [
                    'Challenge Account & Demo Account: MexnLimited-Demo',
                    'Funded Account: MexnLimited-Live',
                  ],
                },
                'Select this server, then enter your account number and password to log in.',
              ],
            },
          ],
        },
      ],
    },
    {
      id: 'payouts',
      label: 'Deposits & Withdrawals',
      articles: [
        {
          id: 'pay-withdraw',
          title: 'How to Request a Withdrawal',
          content: [
            { id: 's1', type: 'h2', heading: 'Withdrawal Eligibility' },
            {
              id: 's2',
              type: 'p',
              text: 'Once your net profits have been credited to your Total Assets and your KYC verification has been successfully completed, you may submit a withdrawal request.\n\nAt this time, USDT (Tether) is the only supported withdrawal method.',
            },
            { id: 's3', type: 'h2', heading: 'Supported Networks' },
            {
              id: 's4',
              type: 'ul',
              items: [
                'USDT TRC20 (TRON Network)',
                'USDT ERC20 (Ethereum Network)',
                'USDT BEP20 (BNB Smart Chain)',
                'USDT Polygon',
                'USDT SOL (Solana)',
                'USDT Aptos',
              ],
            },
            { id: 's5', type: 'h2', heading: 'Withdrawal Process' },
            {
              id: 's6',
              type: 'ol',
              items: [
                'Navigate to Dashboard > My Asset',
                'Click "Withdraw" and select "External Wallet"',
                'Choose your preferred blockchain network',
                'Enter the destination wallet address',
                'Enter the withdrawal amount (minimum 50 USDT)',
                'Confirm with your 2FA code (Email OTP or Google Authenticator)',
                'Await processing — typically a few minutes to 1 hour',
              ],
            },
            {
              id: 's7',
              type: 'notice',
              text: 'Double-check your wallet address before confirming. Blockchain transactions are irreversible. Altos Funding is not responsible for funds sent to incorrect addresses.',
            },
            { id: 's8', type: 'h2', heading: 'Fees' },
            {
              id: 's9',
              type: 'p',
              text: 'A network transaction fee applies to all external withdrawals. The fee varies by blockchain network and is displayed clearly before you confirm the transaction. The net amount you receive after the fee is shown on the confirmation screen.',
            },
          ],
        },
        {
          id: 'pay-internal',
          title: 'How to Request a Deposit',
          content: [
            { id: 's1', type: 'h2', heading: 'Internal Balance' },
            {
              id: 's2',
              type: 'p',
              text: 'Your Altos Funding account has an internal USDT account that holds your funds. Deposits and withdrawals are made through this account.',
            },
            { id: 's3', type: 'h2', heading: 'Depositing to Your Internal Account' },
            {
              id: 's4',
              type: 'ol',
              items: [
                'Go to Dashboard > My Asset',
                'Select "Deposit"',
                'Check the deposit address',
                'Send USDT to the deposit address, then enter the generated TxID (transaction ID)',
                'Funds typically arrive within a few minutes after network confirmation',
              ],
            },
            {
              id: 's5',
              type: 'warning',
              text: 'Only send USDT via the selected network. Using the wrong network may result in permanent loss. Deposits are credited after network confirmations.\n\nFor the TxID (transaction ID), deposits from the Binance exchange are internal transfers, so enter the 12–13 digit transfer number shown after the words "Off-chain Transfer". If you do not enter the transfer number, your deposit cannot be confirmed.',
            },
          ],
        },
        {
          id: 'pay-withdrawal-processing-time',
          title: 'Withdrawal Processing Time',
          content: [
            { id: 's1', type: 'h2', heading: 'Processing Timeline' },
            {
              id: 's2',
              type: 'p',
              text: "Here's how long each stage of the withdrawal process typically takes after you submit a request.",
            },
            {
              id: 's3',
              type: 'table',
              columns: ['Stage', 'Estimated Time'],
              rows: [
                ['Withdrawal request received', 'Immediate'],
                ['Internal review & approval', 'A few minutes to 1 hour'],
                ['Blockchain network transfer', 'A few to several dozen minutes after approval'],
              ],
            },
            {
              id: 's4',
              type: 'p',
              text: 'These are general estimates. Actual times may vary depending on when you request, such as weekends or holidays, and network congestion.',
            },
            { id: 's5', type: 'h2', heading: 'Important Notes' },
            {
              id: 's6',
              type: 'ul',
              items: [
                'KYC verification must be completed before requesting a withdrawal.',
                'Double-check your withdrawal address and network. Losses from incorrect details cannot be recovered.',
              ],
            },
          ],
        },
        {
          id: 'pay-usdt-deposit-network-warnings',
          title: 'USDT Deposit — Network Warnings',
          content: [
            { id: 's1', type: 'h2', heading: 'Before You Deposit' },
            {
              id: 's2',
              type: 'p',
              text: 'When depositing USDT, the network selection is very important. If you send funds on the wrong network, your assets may be permanently lost and cannot be recovered.',
            },
            { id: 's3', type: 'h2', heading: 'Correct Deposit Steps' },
            {
              id: 's4',
              type: 'ol',
              items: [
                'Select the network first on the deposit screen, such as TRC-20.',
                'A deposit address is generated for that specific network.',
                'Send USDT using the same network only.',
                'Send USDT only — never other assets such as BTC or ETH.',
              ],
            },
            { id: 's5', type: 'h2', heading: 'Disclaimer' },
            {
              id: 's6',
              type: 'ul',
              items: [
                'Assets sent on the wrong network cannot be recovered, and the company is not responsible for such losses.',
                'Sending assets other than USDT also cannot be recovered.',
                'Always copy the deposit address from the deposit screen or scan the QR code — never type it manually.',
                'Deposits are credited after network confirmations are complete.',
              ],
            },
          ],
        },
      ],
    },
    {
      id: 'referral',
      label: 'Referral Program',
      articles: [
        {
          id: 'ref-overview',
          title: 'Referral Program Overview',
          content: [
            { id: 's1', type: 'h2', heading: 'Earn by Referring Friends' },
            {
              id: 's2',
              type: 'p',
              text: "Altos Funding's referral program lets you earn rewards when someone signs up and purchases a challenge using your unique referral code. The reward is paid only once per referred user, for their first purchase.",
            },
            { id: 's3', type: 'h2', heading: 'Commission Structure' },
            {
              id: 's4',
              type: 'p',
              text: 'Earn a $10 reward when a user you referred purchases a Challenge ticket for the first time.',
            },
            { id: 's5', type: 'h2', heading: 'How to Share Your Link' },
            {
              id: 's6',
              type: 'ol',
              items: [
                'Go to Dashboard > Referral',
                'Copy your unique referral code or share link',
                'Share with your network via social media, email, or messaging',
                'Track your referral performance and commission history in the Referral dashboard',
              ],
            },
            {
              id: 's7',
              type: 'notice',
              text: 'Referral commissions are credited to your internal balance and can be withdrawn to an external wallet at any time.',
            },
          ],
        },
      ],
    },
    {
      id: 'support',
      label: 'Support & Contact',
      articles: [
        {
          id: 'sup-contact',
          title: 'How to Contact Support',
          content: [
            { id: 's1', type: 'h2', heading: 'Support Channels' },
            {
              id: 's2',
              type: 'p',
              text: 'Altos Funding support is available around the clock to help with any issue you encounter. Response times vary by channel.',
            },
            {
              id: 's3',
              type: 'ul',
              items: [
                'Contact Us : If you have any questions or need assistance, please submit an inquiry through the "Contact Us" menu located at the bottom of your dashboard. Our support team is available 24 hours a day, 7 days a week, and we strive to provide the fastest possible response—typically within 5 minutes.',
                'Email : support@altosfunding.com — expect a response within 24 hours.',
              ],
            },
            { id: 's4', type: 'h2', heading: 'What to Include in Your Request' },
            {
              id: 's5',
              type: 'ul',
              items: [
                'Your registered email address',
                'A clear description of the issue',
                'Screenshots or recordings if applicable',
                'Your account ID (found in Dashboard > My Account)',
              ],
            },
            {
              id: 's6',
              type: 'tip',
              text: 'For faster resolution, always include your account ID and relevant screenshots in the first message. This eliminates back-and-forth and speeds up resolution.',
            },
          ],
        },
      ],
    },
    {
      id: 'faq',
      label: 'FAQ',
      articles: [
        {
          id: 'sup-faq',
          title: 'Frequently Asked Questions',
          // Rendered by HelpCenterFAQPage — content array intentionally empty
          content: [],
        },
      ],
    },
  ],
};
