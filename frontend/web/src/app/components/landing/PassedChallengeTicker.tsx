import { CheckCircle } from 'lucide-react';
import { useChallengePassesQuery } from '@/app/queries/support';
import { useLocale } from '../../i18n/LocaleContext';

// Figma Make Web 1115 'PayoutTicker.tsx' 디자인. 데이터는 Core /public/challenge-passes (지금은 임시 테이블).

// 항목이 적어도 화면 너비를 채우도록 최소 이 개수까지 반복한다.
const MIN_ITEMS = 8;

type TickerText = {
  justNow: string;
  minutesAgo: string;
  hoursAgo: string;
  daysAgo: string;
};

function timeAgo(passedAt: string, text: TickerText): string {
  const minutes = Math.floor((Date.now() - new Date(passedAt).getTime()) / 60000);
  if (minutes < 1) return text.justNow;
  if (minutes < 60) return text.minutesAgo.replace('{n}', String(minutes));
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return text.hoursAgo.replace('{n}', String(hours));
  return text.daysAgo.replace('{n}', String(Math.floor(hours / 24)));
}

function TickerItem({ name, label, ago }: { name: string; label: string; ago: string }) {
  return (
    <span className="inline-flex items-center gap-3 whitespace-nowrap">
      <CheckCircle className="w-4 h-4 md:w-5 md:h-5 text-[#00FF94] shrink-0" />
      <span className="text-gray-300 text-sm md:text-base font-semibold">{name}</span>
      <span className="text-[#00FF94] text-sm md:text-base font-bold">{label}</span>
      <span className="text-gray-500 text-xs md:text-sm">({ago})</span>
      <span className="text-[#2a2a3a] mx-6 select-none">|</span>
    </span>
  );
}

export function PassedChallengeTicker() {
  const { T } = useLocale();
  const text = T.passTicker;
  const { data } = useChallengePassesQuery();

  if (!data || data.length === 0) {
    return null;
  }

  let base = data;
  while (base.length < MIN_ITEMS) {
    base = [...base, ...data];
  }
  // 같은 목록을 두 번 이어 붙이고 -50%까지 움직여 끊김 없이 돈다.
  const items = [...base, ...base];

  return (
    <div className="w-full bg-[#0e0e18] border-t border-b border-[#1e1e2e] py-4 overflow-hidden">
      <div
        className="flex w-max animate-pass-ticker"
        style={{ animationDuration: `${base.length * 4}s` }}
      >
        {items.map((item, i) => (
          <TickerItem key={i} name={item.name} label={text.passed} ago={timeAgo(item.passed_at, text)} />
        ))}
      </div>

      <style>{`
        @keyframes pass-ticker {
          0%   { transform: translateX(0); }
          100% { transform: translateX(-50%); }
        }
        .animate-pass-ticker {
          animation: pass-ticker linear infinite;
        }
        .animate-pass-ticker:hover {
          animation-play-state: paused;
        }
      `}</style>
    </div>
  );
}
