import { useMutation, useQuery } from '@tanstack/react-query';
import {
  getChallengePasses,
  getContactCategories,
  getContentLanguages,
  getFAQCategories,
  getFAQs,
  submitContact,
  type ContactRequest,
  type GetFAQParams,
} from '@/api/support';
import type { Locale } from '@/app/i18n/translations';

export const supportQueryKeys = {
  all: ['support'] as const,
  contactCategories: (locale?: Locale) => [...supportQueryKeys.all, 'contact-categories', locale] as const,
  challengePasses: () => [...supportQueryKeys.all, 'challenge-passes'] as const,
  contentLanguages: () => [...supportQueryKeys.all, 'content-languages'] as const,
  faqCategories: (locale?: Locale) => [...supportQueryKeys.all, 'faq-categories', locale] as const,
  faqs: (params?: GetFAQParams, locale?: Locale) =>
    [...supportQueryKeys.all, 'faqs', params, locale] as const,
};

export function useSubmitContactMutation() {
  return useMutation({
    mutationFn: (payload: ContactRequest) => submitContact(payload),
  });
}

export function useContactCategoriesQuery(locale?: Locale) {
  return useQuery({
    queryKey: supportQueryKeys.contactCategories(locale),
    queryFn: getContactCategories,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
}

export function useContentLanguagesQuery() {
  return useQuery({
    queryKey: supportQueryKeys.contentLanguages(),
    queryFn: getContentLanguages,
    retry: false,
  });
}

export function useFAQCategoriesQuery(locale?: Locale) {
  return useQuery({
    queryKey: supportQueryKeys.faqCategories(locale),
    queryFn: getFAQCategories,
    retry: false,
  });
}

export function useFAQsQuery(params?: GetFAQParams, locale?: Locale) {
  return useQuery({
    queryKey: supportQueryKeys.faqs(params, locale),
    queryFn: () => getFAQs(params),
    retry: false,
  });
}

// 홈 'Passed Challenge' 띠. 1분마다 다시 받아 'n분 전'도 함께 갱신된다.
export function useChallengePassesQuery() {
  return useQuery({
    queryKey: supportQueryKeys.challengePasses(),
    queryFn: getChallengePasses,
    retry: false,
    refetchInterval: 60 * 1000,
  });
}
