type NewBadgeProps = {
  className?: string;
};

/** 새 공지 표시용 작은 'New' 배지. */
export function NewBadge({ className = '' }: NewBadgeProps) {
  return (
    <span
      className={`inline-flex shrink-0 items-center rounded-full bg-[#FF3B30] px-1.5 py-px text-[10px] font-bold leading-4 text-white ${className}`}
    >
      New
    </span>
  );
}
