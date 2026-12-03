import type { HelpCenterTranslations } from './types';
import { helpCenterEn } from './en';
import { helpCenterKo } from './ko';

export type * from './types';

// 새 언어 추가 시 {locale}.ts를 만들고, 여기 import와 record 항목을 함께 추가한다.
// 글을 추가할 때는 모든 언어 파일에 같은 id로 추가하고, HelpCenterPage의 ARTICLE_SLUGS에도 주소를 등록한다.
export const helpCenterTranslations: Record<'en' | 'ko', HelpCenterTranslations> = {
  en: helpCenterEn,
  ko: helpCenterKo,
};
