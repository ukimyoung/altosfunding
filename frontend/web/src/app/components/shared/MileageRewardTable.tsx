import { useState } from 'react';
import { motion } from 'motion/react';
import { Coins } from 'lucide-react';
import { FilterActions } from './FilterControls';
import { useLocale } from '@/app/i18n/LocaleContext';

// 마일리지 리워드 탭. 지금은 필터 영역만 있고 목록은 '추가 예정' 안내만 보여준다.
// 실제 적립 내역 API가 생기면 필터 값을 조회 조건으로 연결하고 목록을 DataTable로 바꾼다.
type MileageTypeFilter = 'all' | 'earned' | 'used' | 'expired';
type MileageStatusFilter = 'all' | 'completed' | 'pending' | 'cancelled';

const selectClassName =
  'px-4 py-2 bg-[#1a1a24] text-white rounded-lg border border-[#2a2a3a] text-sm focus:outline-none focus:border-[#0052FF] transition-colors';

export function MileageRewardTable() {
  const { T } = useLocale();
  const text = T.reward;
  const [typeFilter, setTypeFilter] = useState<MileageTypeFilter>('all');
  const [statusFilter, setStatusFilter] = useState<MileageStatusFilter>('all');

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="bg-[#0f0f17] border border-[#1a1a24] rounded-xl overflow-hidden"
    >
      <div className="p-6 border-b border-[#1a1a24]">
        <div className="flex items-start justify-between flex-wrap gap-4">
          <div>
            <h2 className="text-white text-xl font-semibold mb-1">{text.mileageHistory}</h2>
            <p className="text-gray-400 text-sm">{text.mileageHistorySubtitle}</p>
          </div>
          <div className="flex flex-col items-end gap-3">
            <div className="flex gap-3">
              <select
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value as MileageTypeFilter)}
                className={selectClassName}
              >
                <option value="all">{text.allTypes}</option>
                <option value="earned">{text.mileageEarned}</option>
                <option value="used">{text.mileageUsed}</option>
                <option value="expired">{text.mileageExpired}</option>
              </select>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as MileageStatusFilter)}
                className={selectClassName}
              >
                <option value="all">{text.allStatus}</option>
                <option value="completed">{text.statusCompleted}</option>
                <option value="pending">{text.statusPending}</option>
                <option value="cancelled">{text.mileageStatusCancelled}</option>
              </select>
            </div>
            <FilterActions className="flex justify-end">
              <button
                type="button"
                onClick={() => {
                  setTypeFilter('all');
                  setStatusFilter('all');
                }}
                className="px-4 py-2 bg-[#1a1a24] text-gray-400 rounded-lg text-sm hover:bg-[#24243a] hover:text-white transition-colors"
              >
                {text.resetFilters}
              </button>
            </FilterActions>
          </div>
        </div>
      </div>

      <div className="p-12 text-center">
        <div className="w-16 h-16 mx-auto mb-4 rounded-full bg-[#1a1a24] flex items-center justify-center">
          <Coins size={32} className="text-gray-500" />
        </div>
        <h3 className="text-white text-lg font-medium">{text.mileageComingSoon}</h3>
      </div>
    </motion.div>
  );
}
