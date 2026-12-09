import { AlertTriangle } from 'lucide-react';

/** 긴급 점검으로 막힌 버튼 근처에 보여 주는 안내 (문구는 백오피스 '긴급 점검'에서 관리) */
export function ServicePausedNotice({ message, className = '' }: { message: string; className?: string }) {
  if (!message) return null;
  return (
    <div
      role="status"
      className={`flex items-start gap-2 rounded-lg border border-amber-300/50 bg-black/30 px-4 py-3 text-sm leading-relaxed text-amber-100 ${className}`}
    >
      <AlertTriangle size={18} className="mt-0.5 shrink-0 text-amber-300" />
      <span>{message}</span>
    </div>
  );
}
