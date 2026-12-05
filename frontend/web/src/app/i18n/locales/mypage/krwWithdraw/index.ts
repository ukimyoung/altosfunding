import type { KrwWithdrawTranslations } from './types';
import { krwWithdrawEn } from './en';
import { krwWithdrawKo } from './ko';

export type * from './types';

export const krwWithdrawTranslations: Record<'en' | 'ko', KrwWithdrawTranslations> = {
  en: krwWithdrawEn,
  ko: krwWithdrawKo,
};
