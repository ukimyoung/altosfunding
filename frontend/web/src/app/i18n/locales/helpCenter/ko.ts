import type { HelpCenterTranslations } from './types';
import gettingStartedSignUp from '@/app/assets/help/getting-started-1.png';
import gettingStartedMyAsset from '@/app/assets/help/getting-started-2.png';
import gettingStartedDeposit from '@/app/assets/help/getting-started-3.png';
import gettingStartedChallenge from '@/app/assets/help/getting-started-4.png';
import gettingStartedEmail from '@/app/assets/help/getting-started-5.png';
import gettingStartedAccountDetail from '@/app/assets/help/getting-started-6.png';
import gettingStartedMt4 from '@/app/assets/help/getting-started-7.png';

// 영어(en.ts)와 같은 구조·id를 유지한다. 스크린샷은 아직 영어 화면을 그대로 사용한다.
export const helpCenterKo: HelpCenterTranslations = {
  ui: {
    pageTitle: '무엇을 도와드릴까요?',
    searchPlaceholder: '글, 주제 또는 키워드로 검색하세요...',
    browseCategories: '카테고리 보기',
    categories: '카테고리',
    breadcrumbRoot: '도움말 센터',
    faqSectionHeading: '자주 묻는 질문',
    noResultsTitle: (query) => `"${query}"에 대한 검색 결과가 없습니다`,
    noResultsDesc: '다른 키워드로 검색하거나 왼쪽에서 카테고리를 둘러보세요. 많이 찾는 검색어:',
    popularSearches: ['출금', '규칙', 'KYC', '입금', '2FA', '챌린지'],
    feedbackQuestion: '이 글이 도움이 되었나요?',
    feedbackYes: '예',
    feedbackNo: '아니요',
    feedbackThanks: '의견을 보내 주셔서 감사합니다!',
    feedbackImprove: '이 글을 더 개선하도록 하겠습니다.',
    moreInCategory: '이 카테고리의 다른 글',
    onThisPage: '이 페이지의 내용',
    backToTop: '맨 위로',
    footerHome: '홈',
    footerLogin: '로그인',
    footerSignUp: '회원가입',
  },
  categories: [
    {
      id: 'quick-start',
      label: '빠른 시작',
      articles: [
        {
          id: 'qs-getting-started',
          title: 'Altos Funding 시작하기',
          content: [
            {
              id: 's1',
              type: 'p',
              text: 'Altos Funding에서는 복잡한 설정 없이 몇 단계만으로 트레이딩 챌린지를 시작할 수 있습니다. 회원가입부터 첫 거래까지 아래 안내를 따라 진행하세요.',
            },
            { id: 's2', type: 'h2', heading: '1. 계정 만들기' },
            {
              id: 's3',
              type: 'p',
              text: 'Altos Funding 로그인 페이지에서 회원가입을 클릭하세요. 구글 계정으로 빠르게 가입하거나, 이메일과 비밀번호로 직접 가입할 수 있습니다.',
            },
            {
              id: 's4',
              type: 'image',
              src: gettingStartedSignUp,
              alt: '회원가입 화면',
              caption: 'altosfunding.com — 로그인 / 회원가입',
            },
            {
              id: 's5',
              type: 'notice',
              text: '가입 후 인증 메일의 인증 링크를 클릭해야 계정이 활성화됩니다. 메일이 보이지 않으면 스팸함을 확인하세요.',
            },
            { id: 's6', type: 'h2', heading: '2. USDT 입금하기' },
            {
              id: 's7',
              type: 'p',
              text: '챌린지를 구매하기 전에 계정에 자금을 입금하세요. 내 프로필 > 내 자산으로 이동한 뒤 총 자산 카드의 입금 버튼을 클릭합니다.',
            },
            {
              id: 's8',
              type: 'image',
              src: gettingStartedMyAsset,
              alt: '내 자산 화면',
              caption: '대시보드 — 내 자산',
            },
            {
              id: 's9',
              type: 'p',
              text: '입금 창에서 1) 금액을 입력하고(최소 50 USDT), 2) 네트워크를 선택한 뒤(예: TRC-20), 3) 표시된 주소로 USDT를 보내고, 4) 거래 ID(TxID)를 붙여 넣은 다음 입금을 클릭하세요.',
            },
            {
              id: 's10',
              type: 'image',
              src: gettingStartedDeposit,
              alt: '입금 창',
              caption: '대시보드 — USDT 입금',
              narrow: true,
            },
            {
              id: 's11',
              type: 'warning',
              text: '반드시 선택한 네트워크로만 USDT를 보내세요. 잘못된 네트워크로 보내면 자산을 영구적으로 잃을 수 있습니다. 입금은 네트워크 컨펌이 완료된 후 반영됩니다.\nTxID 경우, 바이낸스 거래소로부터의 입금은 내부 전송이므로 Off-chain Transfer 문구 뒤에 표시되는 12~13자리 숫자로 된 전송 번호를 입력하세요. 전송 번호를 입력하지 않을 경우 입금 확인이 되지 않습니다.',
            },
            { id: 's12', type: 'h2', heading: '3. 챌린지 구매하기' },
            {
              id: 's13',
              type: 'p',
              text: '대시보드 사이드바에서 새 챌린지 시작을 클릭한 뒤 계좌 유형을 선택하세요: STARTER, PROFESSIONAL, ELITE, PRIME. 결제는 USDT 잔액으로 합니다.',
            },
            {
              id: 's14',
              type: 'image',
              src: gettingStartedChallenge,
              alt: '챌린지 선택',
              caption: '대시보드 — 새 챌린지 시작',
            },
            { id: 's15', type: 'h2', heading: '4. MT4 접속 정보 받기' },
            {
              id: 's16',
              type: 'p',
              text: '구매가 완료되면 로그인 번호, 비밀번호, 서버, 챌린지 시작·종료 시각이 담긴 MT4 접속 정보가 이메일로 발송됩니다.',
            },
            {
              id: 's17',
              type: 'image',
              src: gettingStartedEmail,
              alt: '계좌 안내 메일',
              caption: '이메일 — 챌린지 계좌가 준비되었습니다',
              narrow: true,
            },
            {
              id: 's18',
              type: 'p',
              text: '계좌 정보는 대시보드의 챌린지 메뉴에서도 언제든지 확인할 수 있습니다.',
            },
            {
              id: 's19',
              type: 'image',
              src: gettingStartedAccountDetail,
              alt: '계좌 상세 정보',
              caption: '대시보드 — 계좌 상세 정보',
              narrow: true,
            },
            {
              id: 's20',
              type: 'notice',
              text: '챌린지 시작 시각을 확인하세요. 거래는 시작 시각 이후에만 가능하며, 종료 시각 전에 목표를 달성해야 합니다.',
            },
            { id: 's21', type: 'h2', heading: '5. MT4 설치 및 로그인' },
            {
              id: 's22',
              type: 'p',
              text: '사이드바의 플랫폼 다운로드에서 MetaTrader 4를 내려받으세요. MT4를 실행하고 Altos 서버를 선택한 뒤 로그인 번호와 비밀번호를 입력해 접속합니다.',
            },
            {
              id: 's23',
              type: 'tip',
              text: 'MT4 하단의 Trade 탭에 잔액이 표시되면 정상적으로 접속된 것입니다.',
            },
            { id: 's24', type: 'h2', heading: '6. 첫 거래하기' },
            {
              id: 's25',
              type: 'p',
              text: '주문하기 전에 챌린지 규칙(수익 목표, 최대 손실 한도)을 확인하세요. Market Watch에서 종목을 선택한 뒤 New Order 또는 원클릭 거래로 매수(Buy)나 매도(Sell)를 합니다.',
            },
            {
              id: 's26',
              type: 'image',
              src: gettingStartedMt4,
              alt: 'MT4 터미널',
              caption: 'MetaTrader 4 — 거래 터미널',
            },
            {
              id: 's27',
              type: 'warning',
              text: '포지션을 다음 날까지 보유하면 롤오버(스왑) 비용이 발생할 수 있습니다. 수요일을 넘겨 보유한 포지션에는 3일치 스왑이 부과됩니다.',
            },
            { id: 's28', type: 'h2', heading: '자주 묻는 질문' },
            {
              id: 's29',
              type: 'faq',
              heading: '챌린지에 실패하면 어떻게 되나요?',
              text: '챌린지 규칙을 위반하면 해당 계좌는 종료됩니다. 언제든지 새 챌린지를 구매해 다시 도전할 수 있습니다.',
            },
            {
              id: 's30',
              type: 'faq',
              heading: '입금이 아직 반영되지 않았어요.',
              text: '입금은 네트워크에서 거래가 컨펌된 후 반영됩니다. 올바른 네트워크와 TxID를 사용했는지 확인하세요.',
            },
            {
              id: 's31',
              type: 'faq',
              heading: '계좌 안내 메일을 받지 못했어요.',
              text: '먼저 스팸함을 확인하세요. 그래도 찾을 수 없다면 대시보드의 챌린지 메뉴에서 계좌 정보를 바로 확인할 수 있습니다.',
            },
            {
              id: 's32',
              type: 'faq',
              heading: 'MT4 비밀번호를 잊어버렸어요.',
              text: '챌린지 메뉴의 계좌 상세 정보에서 계좌 번호와 비밀번호를 다시 확인하세요.',
            },
            {
              id: 's33',
              type: 'faq',
              heading: '수익 목표를 달성하면 바로 합격하나요?',
              text: '수익 목표를 달성하면 챌린지 종료 시각 이후 계좌가 자동으로 심사됩니다. 결과에 따라 다음 단계 또는 펀디드 계좌로 진행됩니다.',
            },
            {
              id: 's34',
              type: 'cta',
              heading: '시작할 준비가 되셨나요?',
              text: '지금 Altos Funding에서 트레이딩 챌린지를 시작하세요.',
              buttonLabel: '새 챌린지 시작',
              href: '/my-page/start-new-challenge',
            },
          ],
        },
        {
          id: 'qs-platform-setup',
          title: '트레이딩 플랫폼 설정하기',
          content: [
            { id: 's1', type: 'h2', heading: '지원 플랫폼' },
            {
              id: 's2',
              type: 'p',
              text: 'Altos Funding은 MetaTrader 4(MT4)만 지원합니다. MT4는 고급 차트, Expert Advisor를 이용한 자동 매매, 기관급 체결 환경을 제공하는 업계 표준 플랫폼입니다.',
            },
            { id: 's3', type: 'h2', heading: 'MT4 다운로드' },
            {
              id: 's4',
              type: 'ol',
              items: [
                '대시보드의 플랫폼 다운로드 메뉴로 이동합니다.',
                '사용하는 운영체제(Windows, macOS, iOS, Android)를 선택합니다.',
                '제공된 설치 파일로 플랫폼을 설치합니다.',
                '가입한 이메일로 받은 접속 정보로 로그인합니다.',
              ],
            },
            { id: 's5', type: 'h2', heading: '서버 연결하기' },
            {
              id: 's6',
              type: 'code',
              text: 'Server: MexnLimited-Demo (Challenge, Demo) or MexnLimited-Live (Funded)\nLogin: [계좌 번호]\nPassword: [MT4 비밀번호]',
            },
            {
              id: 's7',
              type: 'warning',
              text: 'MT4 접속 정보는 절대 다른 사람과 공유하지 마세요. Altos Funding 고객지원팀은 비밀번호를 묻지 않습니다.',
            },
            { id: 's8', type: 'h2', heading: '계좌 접속 정보' },
            {
              id: 's9',
              type: 'p',
              text: 'MT4 접속 정보는 Altos Funding 대시보드 로그인 정보와 별개입니다. MT4 접속 정보는 계좌가 승인된 후 이메일로 발송되며, 대시보드에서 언제든지 MT4 비밀번호를 재설정할 수 있습니다.',
            },
          ],
        },
        {
          id: 'qs-first-trade',
          title: '첫 거래하기',
          content: [
            { id: 's1', type: 'h2', heading: '거래 전 확인 사항' },
            {
              id: 's2',
              type: 'p',
              text: '첫 거래를 하기 전에 현재 계좌 단계의 거래 규칙을 모두 확인하세요. 챌린지 단계와 펀디드 단계의 규칙은 서로 다릅니다.',
            },
            {
              id: 's3',
              type: 'notice',
              text: '실제 거래를 하기 전에 모든 거래 규칙을 이해하고 동의해야 합니다.',
            },
            { id: 's4', type: 'h2', heading: '시장가 주문하기' },
            {
              id: 's5',
              type: 'ol',
              items: [
                'Market Watch 창을 엽니다(Ctrl+M).',
                '종목을 마우스 오른쪽 버튼으로 클릭하고 "New Order"를 선택합니다.',
                '거래량(랏 크기), 손절(Stop Loss), 익절(Take Profit)을 설정합니다.',
                '"Buy" 또는 "Sell"을 클릭해 주문을 체결합니다.',
              ],
            },
            { id: 's6', type: 'h2', heading: '리스크 관리 기본 수칙' },
            {
              id: 's7',
              type: 'ul',
              items: [
                '한 번의 거래에 계좌 평가금액의 1~2% 이상을 걸지 마세요.',
                '항상 손절을 설정하세요. 자금과 계좌 상태를 모두 지켜 줍니다.',
                '거래하는 동안 일일 손실(드로다운)을 계속 확인하세요.',
              ],
            },
          ],
        },
      ],
    },
    {
      id: 'rules',
      label: '규칙 및 가이드라인',
      articles: [
        {
          id: 'rules-challenge',
          title: '챌린지 단계 규칙',
          content: [
            { id: 's1', type: 'h2', heading: '챌린지 단계 개요' },
            {
              id: 's2',
              type: 'p',
              text: '챌린지 단계는 펀디드 계좌를 받기 전에 트레이딩 실력을 평가하는 단계입니다.\n\n챌린지 기간이 종료되면 자동으로 챌린지 규칙을 검증합니다. 챌린지에 합격하려면 챌린지 규칙을 모두 통과해야 합니다.',
            },
            { id: 's3', type: 'h2', heading: '챌린지 규칙' },
            {
              id: 's4',
              type: 'table',
              columns: ['거래 규칙', 'STARTER', 'PROFESSIONAL', 'ELITE', 'PRIME'],
              rows: [
                ['펀딩 자본금', '$10,000', '$25,000', '$50,000', '$100,000'],
                ['수익 목표', '$600', '$1,500', '$3,000', '$6,000'],
                ['최대 드로다운 (EOD)', '$500', '$1,000', '$2,000', '$3,500'],
                ['일일 손실 한도', '없음', '없음', '없음', '없음'],
                ['최소 거래일', '3일', '3일', '3일', '3일'],
                ['일관성 (Consistency)', '40%', '40%', '40%', '40%'],
                ['거래 기간(거래일 기준)', '5일', '5일', '5일', '5일'],
              ],
            },
            { id: 's7', type: 'h2', heading: '허용되는 거래 방식' },
            {
              id: 's8',
              type: 'p',
              text: 'Altos Funding은 특정 거래 방식을 제한하지 않지만 아래 내용이 적용됩니다.',
            },
            {
              id: 's9',
              type: 'ul',
              items: [
                '스캘핑 : 스캘핑이라는 명칭만으로 일괄 판단하지는 않지만, 매우 짧은 시간에 진입·청산을 반복하는 HFT 또는 스캘핑 프로그램 사용은 금지됩니다. 또한 10초 미만 보유 거래 등 반복 실행이 어려운 패턴으로 누적 수익의 50% 이상을 쌓는 행위도 금지됩니다.',
                '알고리즘 트레이딩 / EA : 일반적인 시스템트레이딩과 승인된 기능 내 자동화는 허용될 수 있습니다. 다만 승인되지 않은 외부 프로그램, 웹훅, HFT 봇은 제한되거나 금지될 수 있습니다.',
              ],
            },
            { id: 's11', type: 'h2', heading: '금지 행위' },
            {
              id: 's12',
              type: 'ul',
              items: [
                '플랫폼 지연을 악용한 틱 스캘핑',
                '여러 Altos Funding 계좌 간 헤지(양방향) 거래',
                '평가를 부당하게 통과하기 위한 단체 공동 거래',
                '지연된 시세 데이터 이용 또는 차익거래(아비트라지) 전략',
                '스윙 트레이딩 : 며칠간 포지션을 보유하는 방식',
                '오버나이트 포지션 보유 : 다음날로 포지션을 이월할 수 없습니다.'
              ],
            },
            {
              id: 's13',
              type: 'warning',
              text: 'Altos Funding은 본인이나 다른 사용자의 계좌간 헤지(양방향) 거래를 엄격히 제한하고 있습니다. 발견 즉시 계좌가 종료됩니다.\nAltos Funding은 포지션의 경우 당일 청산이 원칙이며 다음날로 이월할 수 없습니다. 적발시 계좌가 종료될 수 있습니다.',
            },
          ],
        },
        {
          id: 'rules-funded',
          title: '펀디드 단계 규칙',
          content: [
            { id: 's1', type: 'h2', heading: '펀디드 단계 개요' },
            {
              id: 's2',
              type: 'p',
              text: '챌린지에 합격하면 펀디드 계좌를 받을 수 있습니다.\n\n펀디드 계좌는 정해진 사용 기간이 없습니다. 단기 수익 극대화보다는 장기적으로 꾸준한 성과를 낼 수 있도록 원칙 있고 지속 가능한 거래를 권장합니다.',
            },
            { id: 's3', type: 'h2', heading: '펀디드 규칙' },
            {
              id: 's4',
              type: 'table',
              columns: ['거래 규칙', 'STARTER', 'PROFESSIONAL', 'ELITE', 'PRIME'],
              rows: [
                ['펀딩 자본금', '$10,000', '$25,000', '$50,000', '$100,000'],
                ['수익 목표', '없음', '없음', '없음', '없음'],
                ['최대 드로다운 (EOD, 장중 실시간 적용)', '$500', '$1,000', '$2,000', '$3,500'],
                ['일일 손실 한도', '$300', '$750', '$1,500', '$3,000'],
                ['일관성 (Consistency)', '없음', '없음', '없음', '없음'],
              ],
            },
            { id: 's5', type: 'h2', heading: '수익 출금 조건' },
            {
              id: 's6',
              type: 'p',
              text: '계좌가 활성 상태이고 순수익이 최소 출금 기준을 넘으면 언제든지 출금 신청을 할 수 있습니다.\n\n모든 출금 신청은 컴플라이언스 검토를 거치며, 보통 신청 후 수분~1시간 이내에 처리됩니다.',
            },
          ],
        },
        {
          id: 'rules-account-reset',
          title: '계좌 리셋 및 재도전 정책',
          content: [
            { id: 's1', type: 'h2', heading: '챌린지에 실패하면 어떻게 되나요?' },
            {
              id: 's2',
              type: 'p',
              text: '최대 손실 한도나 챌린지 규칙을 위반하면 해당 챌린지 계좌는 자동으로 종료됩니다. 종료된 계좌에서는 더 이상 거래할 수 없습니다.',
            },
            { id: 's3', type: 'h2', heading: '다시 도전하는 방법' },
            {
              id: 's4',
              type: 'p',
              text: '실패하더라도 언제든지 새 챌린지를 구매해 다시 도전할 수 있습니다.',
            },
            {
              id: 's5',
              type: 'ol',
              items: [
                '대시보드에서 새 챌린지 시작으로 이동합니다.',
                '계좌 유형을 선택합니다.',
                'USDT로 결제하고 새 챌린지를 시작합니다.',
              ],
            },
          ],
        },
        {
          id: 'rules-news-trading',
          title: '뉴스 거래',
          content: [
            { id: 's1', type: 'h2', heading: '뉴스 발표 시간에 거래할 수 있나요?' },
            {
              id: 's2',
              type: 'p',
              text: '챌린지 단계에서는 뉴스 발표 시간에도 거래할 수 있습니다.\n\n펀디드 계좌에서는 시장을 크게 움직이는 일부 주요 경제 지표가 발표될 때, 발표 시각 전후 5분 동안 그 지표와 관련된 종목의 거래가 제한됩니다.',
            },
            { id: 's3', type: 'h2', heading: '펀디드 계좌의 거래 제한 시간' },
            {
              id: 's4',
              type: 'ul',
              items: [
                '제한 시간은 대상 지표 발표 5분 전부터 발표 5분 후까지, 모두 10분입니다.',
                '제한 시간에는 관련 종목에서 신규 진입과 청산을 포함한 모든 주문이 체결되면 안 됩니다. 직접 낸 주문뿐 아니라 손절(SL)·익절(TP)·대기 주문이 체결되는 경우도 포함됩니다.',
                '발표 5분 전보다 먼저 연 포지션은 제한 시간 동안 계속 보유할 수 있습니다.',
              ],
            },
            {
              id: 's5',
              type: 'tip',
              text: '발표 전에 포지션을 들고 있다면 손절·익절·대기 주문이 제한 시간 안에 체결되지 않도록 미리 위치를 점검하세요.',
            },
            { id: 's6', type: 'h2', heading: '어떤 종목이 제한되나요?' },
            {
              id: 's7',
              type: 'p',
              text: '제한은 발표되는 지표와 관련된 통화나 자산이 들어간 종목에만 적용됩니다. 관련이 없는 종목은 제한 시간에도 거래할 수 있습니다.',
            },
            {
              id: 's8',
              type: 'notice',
              text: '예시: 미국 비농업 고용 지표가 발표될 때 EURGBP·AUDNZD는 거래할 수 있지만, EURUSD·USDJPY·XAUUSD는 발표 전후 5분 동안 진입하거나 청산할 수 없습니다.',
            },
            { id: 's9', type: 'h2', heading: '거래 제한 대상 지표' },
            {
              id: 's10',
              type: 'table',
              columns: ['관련 종목', '대상 지표'],
              rows: [
                ['USD: 미국 달러가 들어간 통화쌍, 금(XAUUSD), 은(XAGUSD), 미국 주가지수, 홍콩 주가지수(HK50), 달러 인덱스, 암호화폐(BTCUSD·ETHUSD)', '미국 연준 기준금리 결정·성명, FOMC 의사록, 비농업 고용·실업률·임금, GDP 속보치(전분기 대비), 소비자물가지수(CPI, 전년 대비)'],
                ['EUR: 유로가 들어간 통화쌍', '유럽중앙은행(ECB) 기준금리 결정'],
                ['GBP: 영국 파운드가 들어간 통화쌍', '영란은행 기준금리·통화정책위원회(MPC) 투표 결과, CPI(전년 대비)'],
                ['CAD: 캐나다 달러가 들어간 통화쌍', '캐나다 중앙은행 기준금리·성명, CPI(전월 대비), 고용 변화·실업률'],
                ['AUD: 호주 달러가 들어간 통화쌍', '호주 중앙은행 기준금리·성명, 고용 변화·실업률, CPI(전월·전년 대비), GDP(전분기 대비)'],
                ['NZD: 뉴질랜드 달러가 들어간 통화쌍', '뉴질랜드 중앙은행 기준금리·성명, 고용 변화·실업률, CPI(전분기 대비), GDP(전분기 대비)'],
                ['CHF: 스위스 프랑이 들어간 통화쌍', '스위스 중앙은행 정책금리 결정'],
                ['원유(WTI·브렌트)', '미국 원유 재고 발표'],
              ],
            },
            {
              id: 's11',
              type: 'p',
              links: [{ text: '경제 캘린더', href: 'https://kr.investing.com/economic-calendar' }],
              text: '발표 일정은 경제 캘린더에서 확인할 수 있습니다. 발표 시각은 바뀔 수 있으니 거래 전에 꼭 확인하세요. 대상 지표는 운영 정책에 따라 바뀔 수 있으며, 바뀌면 이 페이지에 반영합니다.',
            },
            { id: 's12', type: 'h2', heading: '규칙을 어기면 어떻게 되나요?' },
            {
              id: 's13',
              type: 'warning',
              text: '펀디드 계좌에서 제한 시간에 관련 종목 주문이 체결되면 규칙 위반으로 보며, 검토 후 펀디드 계좌가 종료될 수 있습니다.',
            },
            {
              id: 's14',
              type: 'p',
              text: '챌린지 단계에는 뉴스 시간 제한이 없지만, 챌린지 단계 규칙의 금지 행위(지연 시세 악용, 계좌 간 헤지 거래 등)는 뉴스 발표 시간에도 똑같이 적용됩니다.',
            },
          ],
        },
      ],
    },
    {
      id: 'accounts',
      label: '계정',
      articles: [
        {
          id: 'acc-kyc',
          title: 'KYC 인증 절차',
          content: [
            { id: 's1', type: 'h2', heading: 'KYC란 무엇인가요?' },
            {
              id: 's2',
              type: 'p',
              text: 'KYC(Know Your Customer, 본인 인증)는 펀디드 계좌 출금 같은 주요 기능을 사용하기 전에 필요한 신원 확인 절차입니다. 본인임을 확인해 계정과 자금을 안전하게 보호합니다.',
            },
            { id: 's3', type: 'h2', heading: '제출 가능한 신분증' },
            {
              id: 's4',
              type: 'ul',
              items: ['신분증', '여권', '운전면허증'],
            },
            { id: 's5', type: 'h2', heading: '처리 방식' },
            {
              id: 's6',
              type: 'p',
              text: '제출한 서류는 전문 인증 솔루션이 자동으로 심사합니다. 별도의 관리자 수동 심사는 없으며, 대부분 제출 후 곧바로 결과를 확인할 수 있습니다.',
            },
            { id: 's7', type: 'h2', heading: '인증 상태' },
            {
              id: 's8',
              type: 'ul',
              items: [
                'Approved(승인) — 본인 인증이 완료되었습니다.',
                'Rejected(거절) — 서류에 문제가 있습니다. 사유를 확인하고 다시 제출할 수 있습니다.',
                'Unverified(심사 중) — 서류가 제출되어 심사 중입니다.',
                'None(미인증) — 아직 KYC 인증을 시작하지 않았습니다.',
              ],
            },
            { id: 's9', type: 'h2', heading: '인증이 거절된 경우' },
            {
              id: 's10',
              type: 'p',
              text: '인증이 거절되면 대시보드의 KYC 메뉴에서 사유를 확인할 수 있습니다. 가장 흔한 사유는 다음과 같습니다.',
            },
            {
              id: 's11',
              type: 'ul',
              items: [
                '신분증 사진이 흐리거나 빛 반사로 알아보기 어려운 경우',
                '신분증 정보가 가입 정보와 일치하지 않는 경우',
                '제출한 신분증의 유효기간이 지난 경우',
              ],
            },
            {
              id: 's12',
              type: 'p',
              text: '밝은 곳에서 신분증 전체가 선명하게 나오도록 다시 촬영한 뒤 제출해 주세요.',
            },
          ],
        },
        {
          id: 'acc-security',
          title: '2단계 인증(2FA)',
          content: [
            { id: 's1', type: 'h2', heading: '2FA를 사용해야 하는 이유' },
            {
              id: 's2',
              type: 'p',
              text: '2FA는 Altos Funding 계정에 중요한 보안 단계를 하나 더 추가합니다. 누군가 비밀번호를 알아내더라도 2FA 코드 없이는 계정에 접속하거나 출금을 신청할 수 없습니다.',
            },
            { id: 's3', type: 'h2', heading: '지원하는 2FA 방식' },
            {
              id: 's4',
              type: 'ul',
              items: [
                '이메일 OTP: 가입한 이메일 주소로 일회용 코드를 보내 드립니다.',
                '구글 OTP(Google Authenticator): 앱에서 생성되는 시간 기반 일회용 비밀번호(TOTP)를 사용합니다.',
              ],
            },
            { id: 's5', type: 'h2', heading: '구글 OTP 설정하기' },
            {
              id: 's6',
              type: 'ol',
              items: [
                '대시보드 > 보안 > 2단계 인증으로 이동합니다.',
                '"구글 OTP 사용"을 클릭합니다.',
                '휴대폰에 Google Authenticator 앱을 설치합니다.',
                '화면에 표시된 QR 코드를 스캔합니다.',
                '앱에 표시된 6자리 코드를 입력해 설정을 완료합니다.',
              ],
            },
            {
              id: 's7',
              type: 'warning',
              text: '백업 코드는 안전한 곳에 보관하세요. 백업 코드 없이 OTP 앱을 사용할 수 없게 되면, 계정을 복구하려면 본인 인증을 다시 거쳐야 합니다.',
            },
          ],
        },
        {
          id: 'acc-demo',
          title: '데모 계좌 이용 안내',
          content: [
            { id: 's1', type: 'h2', heading: '데모 계좌란?' },
            {
              id: 's2',
              type: 'p',
              text: '데모 계좌는 가상 자금으로 위험 없이 거래 전략을 연습할 수 있는 계좌입니다. 데모 환경에서도 실제 시장 상황이 그대로 반영됩니다.',
            },
            { id: 's3', type: 'h2', heading: '데모 계좌 제한 사항' },
            {
              id: 's4',
              type: 'ul',
              items: [
                '회원당 데모 계좌는 최대 5개까지 만들 수 있습니다.',
                '데모 계좌는 평가나 펀디드 자격에 반영되지 않습니다.',
                '데모 계좌의 성과는 수익 출금 자격 심사에 반영되지 않습니다.',
              ],
            },
          ],
        },
        {
          id: 'acc-lost-mt4-credentials',
          title: 'MT4 로그인 정보 분실',
          content: [
            { id: 's1', type: 'h2', heading: 'MT4 비밀번호를 잊으셨나요?' },
            {
              id: 's2',
              type: 'p',
              text: '챌린지·펀디드 계좌의 계좌 번호와 비밀번호 등 MT4 로그인 정보는 계좌가 발급될 때 이메일로 발송됩니다. 분실한 경우 아래 방법으로 다시 확인할 수 있습니다.',
            },
            { id: 's3', type: 'h2', heading: '대시보드에서 확인하기' },
            {
              id: 's4',
              type: 'ol',
              items: [
                '대시보드의 챌린지 메뉴로 이동합니다.',
                '해당 계좌의 계좌 상세 정보를 엽니다.',
                '그곳에서 MT4 로그인 번호와 비밀번호를 확인할 수 있습니다.',
              ],
            },
            { id: 's5', type: 'h2', heading: '이메일에서 확인하기' },
            {
              id: 's6',
              type: 'p',
              text: '계좌 발급 시 받은 "Your challenge account has been issued" 메일에서도 로그인 정보를 확인할 수 있습니다. 메일이 보이지 않으면 스팸함을 확인하세요.',
            },
            { id: 's7', type: 'h2', heading: 'MT4 서버 정보' },
            {
              id: 's8',
              type: 'ul',
              items: [
                {
                  text: '서버 이름:',
                  items: [
                    '챌린지 계좌 및 데모 계좌: MexnLimited-Demo',
                    '펀디드 계좌: MexnLimited-Live',
                  ],
                },
                '이 서버를 선택한 뒤 계좌 번호와 비밀번호를 입력해 로그인하세요.',
              ],
            },
          ],
        },
      ],
    },
    {
      id: 'payouts',
      label: '입출금 및 자산',
      articles: [
        {
          id: 'pay-withdraw',
          title: '출금 신청 방법',
          content: [
            { id: 's1', type: 'h2', heading: '출금 신청 조건' },
            {
              id: 's2',
              type: 'p',
              text: '순수익이 총 자산에 반영되고 KYC 인증을 완료하면 출금을 신청할 수 있습니다.\n\n현재 출금은 USDT(테더)로만 가능합니다.',
            },
            { id: 's3', type: 'h2', heading: '지원 네트워크' },
            {
              id: 's4',
              type: 'ul',
              items: [
                'USDT TRC20 (TRON 네트워크)',
                'USDT ERC20 (Ethereum 네트워크)',
                'USDT BEP20 (BNB Smart Chain)',
                'USDT Polygon',
                'USDT SOL (Solana)',
                'USDT Aptos',
              ],
            },
            { id: 's5', type: 'h2', heading: '출금 절차' },
            {
              id: 's6',
              type: 'ol',
              items: [
                '대시보드 > 내 자산으로 이동합니다.',
                '"출금"을 클릭하고 "외부 지갑"을 선택합니다.',
                '원하는 블록체인 네트워크를 선택합니다.',
                '받을 지갑 주소를 입력합니다.',
                '출금 금액을 입력합니다. 출금 금액은 최소 50 USDT 이상이어야 합니다.',
                '2FA 코드(이메일 OTP 또는 구글 OTP)로 확인합니다.',
                '처리를 기다립니다 — 보통 수분~1시간 이내에 처리됩니다.',
              ],
            },
            {
              id: 's7',
              type: 'notice',
              text: '확인 전에 지갑 주소를 다시 한번 점검하세요. 블록체인 거래는 되돌릴 수 없으며, 잘못된 주소로 보낸 자금에 대해 Altos Funding은 책임지지 않습니다.',
            },
            { id: 's8', type: 'h2', heading: '수수료' },
            {
              id: 's9',
              type: 'p',
              text: '모든 외부 출금에는 네트워크 수수료가 부과됩니다. 수수료는 블록체인 네트워크마다 다르며, 거래를 확인하기 전에 명확하게 표시됩니다. 수수료를 뺀 실수령액은 확인 화면에서 볼 수 있습니다.',
            },
          ],
        },
        {
          id: 'pay-internal',
          title: '입금 신청 방법',
          content: [
            { id: 's1', type: 'h2', heading: '내부 잔액' },
            {
              id: 's2',
              type: 'p',
              text: 'Altos Funding 계정에는 자금을 보관할 수 있는 내부 USDT 계좌가 있습니다. 이 계좌를 통해 입출금이 이루어 집니다.',
            },
            { id: 's3', type: 'h2', heading: '내부 계좌로 입금하기' },
            {
              id: 's4',
              type: 'ol',
              items: [
                '대시보드 > 내 자산 으로 이동합니다.',
                '"입금"을 선택합니다.',
                '입금 주소를 확인합니다.',
                '입금 주소로 USDT를 보낸 후 생성된 TxID (거래 ID) 를 입력합니다.',
                '자금은 보통 네트워크 컨펌 후 수분 안에 도착합니다.',
              ],
            },
            {
              id: 's5',
              type: 'warning',
              text: '반드시 선택한 네트워크로만 USDT를 보내세요. 잘못된 네트워크로 보내면 자산을 영구적으로 잃을 수 있습니다. 입금은 네트워크 컨펌이 완료된 후 반영됩니다.\n\nTxID (거래 ID) 경우, 바이낸스 거래소로부터의 입금은 내부 전송이므로 Off-chain Transfer 문구 뒤에 표시되는 12~13자리 숫자로 된 전송 번호를 입력하세요. 전송 번호를 입력하지 않을 경우 입금 확인이 되지 않습니다.',
            },
          ],
        },
        {
          id: 'pay-withdrawal-processing-time',
          title: '출금 처리 시간',
          content: [
            { id: 's1', type: 'h2', heading: '처리 일정' },
            {
              id: 's2',
              type: 'p',
              text: '출금을 신청한 뒤 단계별로 보통 걸리는 시간은 다음과 같습니다.',
            },
            {
              id: 's3',
              type: 'table',
              columns: ['단계', '예상 소요 시간'],
              rows: [
                ['출금 신청 접수', '즉시'],
                ['내부 검토 및 승인', '수분 ~ 1시간'],
                ['블록체인 네트워크 전송', '승인 후 몇 분~수십 분'],
              ],
            },
            {
              id: 's4',
              type: 'p',
              text: '위 시간은 일반적인 예상치입니다. 주말·공휴일 등 신청 시점과 네트워크 혼잡도에 따라 실제 시간은 달라질 수 있습니다.',
            },
            { id: 's5', type: 'h2', heading: '유의 사항' },
            {
              id: 's6',
              type: 'ul',
              items: [
                '출금을 신청하려면 먼저 KYC 인증을 완료해야 합니다.',
                '출금 주소와 네트워크를 다시 한번 확인하세요. 잘못 입력해 생긴 손실은 복구할 수 없습니다.',
              ],
            },
          ],
        },
        {
          id: 'pay-usdt-deposit-network-warnings',
          title: 'USDT 입금 — 네트워크 주의 사항',
          content: [
            { id: 's1', type: 'h2', heading: '입금 전 확인하세요' },
            {
              id: 's2',
              type: 'p',
              text: 'USDT를 입금할 때는 네트워크 선택이 매우 중요합니다. 잘못된 네트워크로 보내면 자산을 영구적으로 잃을 수 있으며 복구할 수 없습니다.',
            },
            { id: 's3', type: 'h2', heading: '올바른 입금 절차' },
            {
              id: 's4',
              type: 'ol',
              items: [
                '입금 화면에서 먼저 네트워크를 선택합니다(예: TRC-20).',
                '선택한 네트워크 전용 입금 주소가 생성됩니다.',
                '반드시 같은 네트워크로만 USDT를 보냅니다.',
                'USDT만 보내세요. BTC, ETH 등 다른 자산은 절대 보내지 마세요.',
              ],
            },
            { id: 's5', type: 'h2', heading: '면책 안내' },
            {
              id: 's6',
              type: 'ul',
              items: [
                '잘못된 네트워크로 보낸 자산은 복구할 수 없으며, 이로 인한 손실에 대해 회사는 책임지지 않습니다.',
                'USDT가 아닌 다른 자산을 보낸 경우에도 복구할 수 없습니다.',
                '입금 주소는 직접 입력하지 말고 항상 입금 화면에서 복사하거나 QR 코드를 스캔하세요.',
                '입금은 네트워크 컨펌이 완료된 후 반영됩니다.',
              ],
            },
          ],
        },
      ],
    },
    {
      id: 'referral',
      label: '레퍼럴 프로그램',
      articles: [
        {
          id: 'ref-overview',
          title: '레퍼럴 프로그램 안내',
          content: [
            { id: 's1', type: 'h2', heading: '친구를 추천하고 리워드를 받으세요' },
            {
              id: 's2',
              type: 'p',
              text: 'Altos Funding 레퍼럴 프로그램은 내 추천 코드로 가입한 회원이 챌린지를 구매하면 리워드를 지급합니다. 리워드는 추천받은 회원 1명당 최초 1회만 지급됩니다.',
            },
            { id: 's3', type: 'h2', heading: '리워드 구조' },
            {
              id: 's4',
              type: 'p',
              text: '추천한 회원이 챌린지 티켓을 처음 구매하면 $10 리워드를 받습니다.',
            },
            { id: 's5', type: 'h2', heading: '추천 링크 공유 방법' },
            {
              id: 's6',
              type: 'ol',
              items: [
                '대시보드 > 레퍼럴로 이동합니다.',
                '내 추천 코드 또는 공유 링크를 복사합니다.',
                'SNS, 이메일, 메신저 등으로 공유합니다.',
                '레퍼럴 대시보드에서 추천 성과와 리워드 내역을 확인합니다.',
              ],
            },
            {
              id: 's7',
              type: 'notice',
              text: '레퍼럴 리워드는 내부 잔액으로 지급되며, 언제든지 외부 지갑으로 출금할 수 있습니다.',
            },
          ],
        },
      ],
    },
    {
      id: 'support',
      label: '고객지원 및 문의',
      articles: [
        {
          id: 'sup-contact',
          title: '고객지원 문의 방법',
          content: [
            { id: 's1', type: 'h2', heading: '고객지원 채널' },
            {
              id: 's2',
              type: 'p',
              text: 'Altos Funding 고객지원은 연중무휴 24시간 운영되며, 어떤 문제든 도와드립니다. 응답 시간은 채널마다 다릅니다.',
            },
            {
              id: 's3',
              type: 'ul',
              items: [
                '문의하기 : 궁금한 점이 있거나 도움이 필요하면 대시보드 하단의 "문의하기" 메뉴에서 문의를 남겨 주세요. 고객지원팀은 연중무휴 24시간 운영되며, 보통 5분 이내에 최대한 빠르게 답변해 드립니다.',
                '이메일 : support@altosfunding.com — 24시간 이내에 답변해 드립니다.',
              ],
            },
            { id: 's4', type: 'h2', heading: '문의 시 포함할 내용' },
            {
              id: 's5',
              type: 'ul',
              items: [
                '가입한 이메일 주소',
                '문제에 대한 명확한 설명',
                '해당되는 경우 스크린샷 또는 화면 녹화',
                '계정 ID(대시보드 > 내 계정에서 확인)',
              ],
            },
            {
              id: 's6',
              type: 'tip',
              text: '더 빠른 해결을 위해 첫 문의에 계정 ID와 관련 스크린샷을 꼭 함께 보내 주세요. 추가 질문을 주고받는 시간이 줄어 더 빨리 해결됩니다.',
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
          title: '자주 묻는 질문',
          // HelpCenterFAQPage(백오피스 FAQ, 언어별)가 그리므로 비워 둔다.
          content: [],
        },
      ],
    },
  ],
};
