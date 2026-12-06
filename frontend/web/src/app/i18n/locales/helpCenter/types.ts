export interface HelpArticleSection {
  id: string;
  type:
    | 'h2'
    | 'h3'
    | 'p'
    | 'ul'
    | 'ol'
    | 'notice'
    | 'code'
    | 'tip'
    | 'warning'
    | 'image'
    | 'cta'
    | 'faq'
    | 'table';
  heading?: string;
  text?: string;
  items?: Array<string | { text: string; items: string[] }>;
  columns?: string[];
  rows?: string[][];
  src?: string;
  alt?: string;
  caption?: string;
  narrow?: boolean;
  buttonLabel?: string;
  href?: string;
  // p 본문 안에서 text와 똑같은 문구를 찾아 외부 링크(새 탭)로 바꾼다.
  links?: Array<{ text: string; href: string }>;
}

export interface HelpArticle {
  id: string;
  title: string;
  content: HelpArticleSection[];
}

// 아이콘은 언어와 무관하므로 HelpCenterPage에서 카테고리 id로 연결한다.
export interface HelpCategory {
  id: string;
  label: string;
  articles: HelpArticle[];
}

export interface HelpCenterUiTranslations {
  pageTitle: string;
  searchPlaceholder: string;
  browseCategories: string;
  categories: string;
  breadcrumbRoot: string;
  // 글 안의 '자주 묻는 질문' 제목(h2)은 위쪽 여백을 따로 준다.
  faqSectionHeading: string;
  noResultsTitle: (query: string) => string;
  noResultsDesc: string;
  popularSearches: string[];
  feedbackQuestion: string;
  feedbackYes: string;
  feedbackNo: string;
  feedbackThanks: string;
  feedbackImprove: string;
  moreInCategory: string;
  onThisPage: string;
  backToTop: string;
  footerHome: string;
  footerLogin: string;
  footerSignUp: string;
}

export interface HelpCenterTranslations {
  ui: HelpCenterUiTranslations;
  categories: HelpCategory[];
}
