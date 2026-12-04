import type { KrwDepositTranslations } from './types';
import { krwDepositEn } from './en';
import { krwDepositKo } from './ko';

export type * from './types';

export const krwDepositTranslations: Record<'en' | 'ko', KrwDepositTranslations> = {
  en: krwDepositEn,
  ko: krwDepositKo,
};
