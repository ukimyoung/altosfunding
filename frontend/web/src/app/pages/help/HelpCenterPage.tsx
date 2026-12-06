import { useState, useEffect, useRef } from 'react';
import {
  Search,
  ChevronRight,
  ChevronDown,
  X,
  ThumbsUp,
  ThumbsDown,
  BookOpen,
  Shield,
  Wallet,
  Trophy,
  Users,
  HelpCircle,
  AlertCircle,
  CheckCircle,
  Info,
  ArrowUp,
} from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router';
import { motion, AnimatePresence } from 'motion/react';
import { AlphaNavigation } from '../../components/landing/AlphaNavigation';
import { HelpCenterFAQPage } from './HelpCenterFAQPage';
import { useLocale } from '@/app/i18n/LocaleContext';
import {
  helpCenterTranslations,
  type HelpArticle,
  type HelpArticleSection,
  type HelpCategory,
} from '@/app/i18n/locales/helpCenter';

/* MARKER-MAKE-KIT-INVOKED */

type Article = HelpArticle;
type ArticleSection = HelpArticleSection;

interface Category extends HelpCategory {
  icon: React.ReactNode;
  expanded?: boolean;
}

// 카테고리 아이콘은 언어와 무관하므로 id로 연결한다. 글 내용은 i18n/locales/helpCenter/{en,ko}.ts에 있다.
const CATEGORY_ICONS: Record<string, React.ReactNode> = {
  'quick-start': <BookOpen size={16} />,
  rules: <Shield size={16} />,
  accounts: <Trophy size={16} />,
  payouts: <Wallet size={16} />,
  referral: <Users size={16} />,
  support: <HelpCircle size={16} />,
  faq: <HelpCircle size={16} />,
};

type ArticleFeedback = 'yes' | 'no';

const HELP_FEEDBACK_STORAGE_KEY = 'altos_help_article_feedback';

const ARTICLE_SLUGS: Record<string, string> = {
  'qs-getting-started': 'getting-started',
  'qs-platform-setup': 'platform-setup',
  'qs-first-trade': 'first-trade',
  'rules-challenge': 'challenge-rules',
  'rules-funded': 'funded-rules',
  'rules-account-reset': 'account-reset-retry-policy',
  'rules-news-trading': 'news-trading',
  'acc-kyc': 'kyc-verification',
  'acc-security': 'two-factor-authentication',
  'acc-demo': 'demo-account-usage',
  'acc-lost-mt4-credentials': 'lost-mt4-login-credentials',
  'pay-withdraw': 'how-to-withdraw',
  'pay-internal': 'internal-transfers',
  'pay-withdrawal-processing-time': 'withdrawal-processing-time',
  'pay-usdt-deposit-network-warnings': 'usdt-deposit-network-warnings',
  'ref-overview': 'referral-overview',
  'sup-contact': 'contact-support',
  'sup-faq': 'faq',
};

const ARTICLE_IDS_BY_SLUG = Object.entries(ARTICLE_SLUGS).reduce<Record<string, string>>(
  (acc, [articleId, slug]) => {
    acc[slug] = articleId;
    return acc;
  },
  {},
);

const readStoredArticleFeedback = (): Record<string, ArticleFeedback> => {
  try {
    const stored = window.localStorage.getItem(HELP_FEEDBACK_STORAGE_KEY);

    if (!stored) {
      return {};
    }

    const parsed = JSON.parse(stored);

    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return {};
    }

    return Object.entries(parsed).reduce<Record<string, ArticleFeedback>>((acc, [key, value]) => {
      if (value === 'yes' || value === 'no') {
        acc[key] = value;
      }

      return acc;
    }, {});
  } catch {
    return {};
  }
};

const getStoredArticleFeedback = (articleId: string) =>
  readStoredArticleFeedback()[articleId] ?? null;

const storeArticleFeedback = (articleId: string, feedback: ArticleFeedback) => {
  try {
    const next = {
      ...readStoredArticleFeedback(),
      [articleId]: feedback,
    };

    window.localStorage.setItem(HELP_FEEDBACK_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Feedback persistence is a UX enhancement, so storage failures should not block the UI.
  }
};


function renderTextWithLinks(text: string | undefined, links: ArticleSection['links']) {
  if (!text || !links?.length) {
    return text;
  }
  const parts: React.ReactNode[] = [];
  let rest = text;
  let key = 0;
  while (rest) {
    let next: { index: number; link: { text: string; href: string } } | null = null;
    for (const link of links) {
      const index = rest.indexOf(link.text);
      if (index >= 0 && (!next || index < next.index)) {
        next = { index, link };
      }
    }
    if (!next) {
      parts.push(rest);
      break;
    }
    if (next.index > 0) {
      parts.push(rest.slice(0, next.index));
    }
    parts.push(
      <a
        key={key++}
        href={next.link.href}
        target="_blank"
        rel="noopener noreferrer"
        className="text-[#4d8dff] underline underline-offset-2 hover:text-white"
      >
        {next.link.text}
      </a>,
    );
    rest = rest.slice(next.index + next.link.text.length);
  }
  return parts;
}

function renderSection(section: ArticleSection, faqSectionHeading: string) {
  switch (section.type) {
    case 'h2':
      return (
        <h2
          key={section.id}
          id={section.id}
          className={`text-xl font-bold text-white first:border-t-0 first:mt-0 ${
            section.heading === faqSectionHeading
              ? 'mt-10 mb-4 border-t border-[#2a2a3a] pt-[26px]'
              : 'mt-8 mb-3 border-t border-[#2a2a3a] pt-2'
          }`}
        >
          {section.heading}
        </h2>
      );
    case 'h3':
      return (
        <h3 key={section.id} id={section.id} className="text-lg text-white mt-6 mb-2">
          {section.heading}
        </h3>
      );
    case 'p':
      return (
        <p key={section.id} className="text-gray-300 leading-relaxed mb-4 whitespace-pre-line">
          {renderTextWithLinks(section.text, section.links)}
        </p>
      );
    case 'ul':
      return (
        <ul key={section.id} className="space-y-2 mb-4 pl-1">
          {section.items?.map((item, i) => (
            <li key={i} className="flex items-start gap-3 text-gray-300">
              <span className="w-1.5 h-1.5 rounded-full bg-[#0052FF] mt-2 shrink-0" />
              {typeof item === 'string' ? (
                <span className="leading-relaxed">{item}</span>
              ) : (
                <span className="leading-relaxed">
                  {item.text}
                  <ul className="mt-2 space-y-1.5 pl-4">
                    {item.items.map((subItem, subIndex) => (
                      <li key={subIndex} className="flex items-start gap-3 text-gray-300">
                        <span className="mt-2 h-1.5 w-1.5 rounded-full border border-[#0052FF] shrink-0" />
                        <span>{subItem}</span>
                      </li>
                    ))}
                  </ul>
                </span>
              )}
            </li>
          ))}
        </ul>
      );
    case 'ol':
      return (
        <ol key={section.id} className="space-y-2 mb-4 pl-1">
          {section.items?.map((item, i) => (
            <li key={i} className="flex items-start gap-3 text-gray-300">
              <span className="w-5 h-5 rounded-full bg-[#0052FF]/20 text-[#0052FF] text-xs flex items-center justify-center shrink-0 mt-0.5">
                {i + 1}
              </span>
              {typeof item === 'string' ? (
                <span className="leading-relaxed">{item}</span>
              ) : (
                <span className="leading-relaxed">
                  {item.text}
                  <ul className="mt-2 space-y-1.5 pl-4">
                    {item.items.map((subItem, subIndex) => (
                      <li key={subIndex} className="flex items-start gap-3 text-gray-300">
                        <span className="mt-2 h-1.5 w-1.5 rounded-full border border-[#0052FF] shrink-0" />
                        <span>{subItem}</span>
                      </li>
                    ))}
                  </ul>
                </span>
              )}
            </li>
          ))}
        </ol>
      );
    case 'notice':
      return (
        <div
          key={section.id}
          className="flex gap-3 bg-[#0052FF]/10 border border-[#0052FF]/30 rounded-xl p-4 mb-4"
        >
          <Info size={18} className="text-[#0052FF] shrink-0 mt-0.5" />
          <p className="text-gray-200 text-sm leading-relaxed whitespace-pre-line">{section.text}</p>
        </div>
      );
    case 'tip':
      return (
        <div
          key={section.id}
          className="flex gap-3 bg-[#00FF94]/10 border border-[#00FF94]/30 rounded-xl p-4 mb-4"
        >
          <CheckCircle size={18} className="text-[#00FF94] shrink-0 mt-0.5" />
          <p className="text-gray-200 text-sm leading-relaxed whitespace-pre-line">{section.text}</p>
        </div>
      );
    case 'warning':
      return (
        <div
          key={section.id}
          className="flex gap-3 bg-yellow-500/10 border border-yellow-500/30 rounded-xl p-4 mb-4"
        >
          <AlertCircle size={18} className="text-yellow-400 shrink-0 mt-0.5" />
          <p className="text-gray-200 text-sm leading-relaxed whitespace-pre-line">{section.text}</p>
        </div>
      );
    case 'faq':
      return (
        <div key={section.id} className="border-b border-[#2a2a3a] py-[18px]">
          <div className="mb-[7px] flex gap-[9px] text-[15px] font-semibold text-white">
            <span className="font-mono font-bold text-[#00FF94]">Q</span>
            <h3>{section.heading}</h3>
          </div>
          <p className="pl-[22px] text-sm leading-[1.6] text-gray-400 whitespace-pre-line">{section.text}</p>
        </div>
      );
    case 'table':
      return (
        <div key={section.id} className="mb-5 overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr>
                {section.columns?.map((column) => (
                  <th
                    key={column}
                    className="border border-[#2a2a3a] bg-[#1a1a24] px-4 py-3 text-left text-xs font-semibold uppercase tracking-[0.05em] text-gray-500"
                  >
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {section.rows?.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {row.map((cell, cellIndex) => (
                    <td
                      key={`${rowIndex}-${cellIndex}`}
                      className="border border-[#2a2a3a] px-4 py-3 text-gray-300"
                    >
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    case 'code':
      return (
        <pre
          key={section.id}
          className="bg-[#0d0d14] border border-[#2a2a3a] rounded-xl p-4 mb-4 text-sm text-[#00FF94] overflow-x-auto whitespace-pre-wrap font-mono"
        >
          {section.text}
        </pre>
      );
    case 'image':
      return (
        <figure
          key={section.id}
          className={`mb-5 overflow-hidden rounded-xl border border-[#2a2a3a] bg-[#12121c] ${
            section.narrow ? 'max-w-sm' : 'max-w-full'
          }`}
        >
          <img src={section.src} alt={section.alt ?? ''} className="w-full object-cover" />
          {section.caption && (
            <figcaption className="border-t border-[#2a2a3a] bg-[#1a1a24] px-4 py-2 text-xs text-gray-500">
              {section.caption}
            </figcaption>
          )}
        </figure>
      );
    case 'cta':
      return (
        <div
          key={section.id}
          className="mt-10 rounded-2xl border border-[#2a2a3a] bg-gradient-to-br from-[#0052FF]/10 to-[#00FF94]/10 p-8 text-center"
        >
          <h3 className="mb-2 text-xl font-bold text-white">{section.heading}</h3>
          <p className="mb-5 text-sm text-gray-300">{section.text}</p>
          {section.href && section.buttonLabel && (
            <Link
              to={section.href}
              className="inline-flex rounded-xl bg-gradient-to-r from-[#0052FF] to-[#00FF94] px-6 py-3 text-sm font-bold text-white transition-all hover:shadow-lg hover:shadow-[#0052FF]/30"
            >
              {section.buttonLabel}
            </Link>
          )}
        </div>
      );
    default:
      return null;
  }
}

export function HelpCenterPage() {
  const navigate = useNavigate();
  const { locale } = useLocale();
  const { ui, categories } = helpCenterTranslations[locale] ?? helpCenterTranslations.en;
  const helpData: Category[] = categories.map((category) => ({
    ...category,
    icon: CATEGORY_ICONS[category.id] ?? <HelpCircle size={16} />,
  }));
  const { slug } = useParams();
  const [expandedCategories, setExpandedCategories] = useState<Record<string, boolean>>({
    'quick-start': true,
  });
  const [activeArticleId, setActiveArticleId] = useState<string>('qs-getting-started');
  const [activeSectionId, setActiveSectionId] = useState<string>('');
  const [feedbackGiven, setFeedbackGiven] = useState<ArticleFeedback | null>(() =>
    getStoredArticleFeedback('qs-getting-started'),
  );
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [showBackToTop, setShowBackToTop] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const GNB_HEIGHT = 80; // AlphaNavigation is h-20
  const searchBarRef = useRef<HTMLDivElement>(null);
  const [searchBarHeight, setSearchBarHeight] = useState(0);
  // Total sticky offset: GNB + search bar — used for sidebars and scroll-spy
  const STICKY_TOP = GNB_HEIGHT + searchBarHeight;

  const activeArticle =
    helpData.flatMap((c) => c.articles).find((a) => a.id === activeArticleId) ||
    helpData[0].articles[0];

  useEffect(() => {
    const articleId = slug ? ARTICLE_IDS_BY_SLUG[slug] : undefined;

    if (!articleId) {
      return;
    }

    const category = helpData.find((cat) =>
      cat.articles.some((article) => article.id === articleId),
    );

    if (!category) {
      return;
    }

    setActiveArticleId(articleId);
    setExpandedCategories((prev) => ({ ...prev, [category.id]: true }));
    setFeedbackGiven(getStoredArticleFeedback(articleId));
  }, [slug]);

  const tocItems = activeArticle.content.filter((s) => s.type === 'h2' || s.type === 'h3');

  // Debounce: update debouncedQuery 300ms after the user stops typing
  useEffect(() => {
    const t = setTimeout(() => setDebouncedQuery(searchQuery.trim()), 300);
    return () => clearTimeout(t);
  }, [searchQuery]);

  const toggleCategory = (id: string) => {
    setExpandedCategories((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const selectArticle = (articleId: string, categoryId: string) => {
    const nextSlug = ARTICLE_SLUGS[articleId];

    setActiveArticleId(articleId);
    setExpandedCategories((prev) => ({ ...prev, [categoryId]: true }));
    setFeedbackGiven(getStoredArticleFeedback(articleId));
    setMobileDrawerOpen(false);
    if (nextSlug) {
      navigate(`/help-center/${nextSlug}`);
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleArticleFeedback = (feedback: ArticleFeedback) => {
    storeArticleFeedback(activeArticleId, feedback);
    setFeedbackGiven(feedback);
  };

  const scrollToSection = (id: string) => {
    const el = document.getElementById(id);
    if (el) {
      const y = el.getBoundingClientRect().top + window.scrollY - STICKY_TOP - 16;
      window.scrollTo({ top: y, behavior: 'smooth' });
    }
  };

  useEffect(() => {
    const handleScroll = () => {
      const scrollY = window.scrollY;
      setShowBackToTop(scrollY > 300);
      const sectionEls = tocItems.map((t) => ({ id: t.id, el: document.getElementById(t.id) }));
      let current = '';
      for (const { id, el } of sectionEls) {
        if (el) {
          const rect = el.getBoundingClientRect();
          if (rect.top <= STICKY_TOP + 32) current = id;
        }
      }
      setActiveSectionId(current);
    };
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, [activeArticleId, tocItems, STICKY_TOP]);

  // Keep STICKY_TOP in sync as the search bar resizes (e.g. mobile button appears)
  useEffect(() => {
    const el = searchBarRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setSearchBarHeight(el.offsetHeight));
    ro.observe(el);
    setSearchBarHeight(el.offsetHeight);
    return () => ro.disconnect();
  }, []);

  // Fuzzy-tolerant token search: split query into words, require all words to
  // appear somewhere in the article (title OR any content field OR bullet items).
  const tokenSearch = (article: Article, q: string): boolean => {
    const tokens = q.toLowerCase().split(/\s+/).filter(Boolean);
    const haystack = [
      article.title,
      ...article.content.flatMap((s) => [s.heading ?? '', s.text ?? '', ...(s.items ?? [])]),
    ]
      .join(' ')
      .toLowerCase();
    return tokens.every((tok) => haystack.includes(tok));
  };

  const filteredData = debouncedQuery
    ? helpData
        .map((cat) => ({
          ...cat,
          articles: cat.articles.filter((a) => tokenSearch(a, debouncedQuery)),
        }))
        .filter((cat) => cat.articles.length > 0)
    : helpData;

  const searchResultArticles: Article[] = debouncedQuery
    ? filteredData.flatMap((c) => c.articles)
    : [];

  // When search results appear, auto-expand matching categories and jump to first hit
  useEffect(() => {
    if (!debouncedQuery) return;
    if (searchResultArticles.length === 0) return;
    const newExpanded: Record<string, boolean> = {};
    filteredData.forEach((cat) => {
      newExpanded[cat.id] = true;
    });
    setExpandedCategories((prev) => ({ ...prev, ...newExpanded }));
    // Navigate to first result automatically
    const first = searchResultArticles[0];
    const cat = filteredData.find((c) => c.articles.some((a) => a.id === first.id));
    if (cat) {
      setActiveArticleId(first.id);
      setFeedbackGiven(getStoredArticleFeedback(first.id));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedQuery]);

  const LeftSidebar = (
    <nav className="space-y-1">
      {filteredData.map((cat) => (
        <div key={cat.id}>
          <button
            onClick={() => toggleCategory(cat.id)}
            className="w-full flex items-center justify-between px-3 py-2.5 rounded-lg hover:bg-[#1a1a28] transition-colors group"
          >
            <div className="flex items-center gap-2.5">
              <span className="text-[#0052FF] group-hover:text-[#00FF94] transition-colors">
                {cat.icon}
              </span>
              <span className="text-gray-200 text-sm">{cat.label}</span>
            </div>
            <ChevronDown
              size={14}
              className={`text-gray-500 transition-transform duration-200 ${expandedCategories[cat.id] ? 'rotate-180' : ''}`}
            />
          </button>
          <AnimatePresence initial={false}>
            {expandedCategories[cat.id] && (
              <motion.div
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: 'auto', opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.2 }}
                className="overflow-hidden"
              >
                <div className="pl-3 mt-0.5 space-y-0.5">
                  {cat.articles.map((article) => (
                    <button
                      key={article.id}
                      onClick={() => selectArticle(article.id, cat.id)}
                      className={`w-full text-left px-3 py-2 rounded-lg text-sm transition-colors flex items-start gap-2 ${
                        activeArticleId === article.id
                          ? 'bg-[#0052FF]/15 text-[#6699FF] border-l-2 border-[#0052FF]'
                          : 'text-gray-400 hover:text-gray-200 hover:bg-[#1a1a28]'
                      }`}
                    >
                      <ChevronRight size={12} className="mt-0.5 shrink-0 opacity-60" />
                      <span className="leading-snug">{article.title}</span>
                    </button>
                  ))}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen bg-[#0a0a0f] flex flex-col">
      {/* Global Navigation Bar */}
      <AlphaNavigation />

      {/* Mobile Help Center Category Drawer */}
      <AnimatePresence>
        {mobileDrawerOpen && (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 bg-black/60 z-40 lg:hidden"
              onClick={() => setMobileDrawerOpen(false)}
            />
            <motion.div
              initial={{ x: '-100%' }}
              animate={{ x: 0 }}
              exit={{ x: '-100%' }}
              transition={{ type: 'tween', duration: 0.25 }}
              className="fixed top-0 left-0 bottom-0 w-72 bg-[#0f0f1a] border-r border-[#2a2a3a] z-50 lg:hidden flex flex-col"
            >
              <div className="flex items-center justify-between px-4 py-4 border-b border-[#2a2a3a]">
                <span className="text-white text-sm">{ui.categories}</span>
                <button
                  onClick={() => setMobileDrawerOpen(false)}
                  className="text-gray-400 hover:text-white"
                >
                  <X size={18} />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto p-3">{LeftSidebar}</div>
            </motion.div>
          </>
        )}
      </AnimatePresence>

      {/* Main Content Area */}
      <main className="flex-1 pt-20">
        {/* Search Bar — sticky below GNB */}
        <div
          ref={searchBarRef}
          className="sticky z-40 border-b border-[#2a2a3a] bg-[#0d0d14]/95 backdrop-blur-xl"
          style={{ top: `${GNB_HEIGHT}px` }}
        >
          <div className="max-w-screen-2xl mx-auto px-4 sm:px-6 py-6">
            <div className="max-w-2xl mx-auto">
              <h1 className="text-center text-white text-2xl mb-4">{ui.pageTitle}</h1>
              <div className="relative">
                <Search
                  size={18}
                  className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-500"
                />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder={ui.searchPlaceholder}
                  className="w-full bg-[#12121c] border border-[#2a2a3a] focus:border-[#0052FF] rounded-xl pl-11 pr-4 py-3 text-white placeholder-gray-500 outline-none transition-colors text-sm"
                />
                {searchQuery && (
                  <button
                    onClick={() => setSearchQuery('')}
                    className="absolute right-4 top-1/2 -translate-y-1/2 text-gray-500 hover:text-white"
                  >
                    <X size={16} />
                  </button>
                )}
              </div>
              {/* Mobile category browse button */}
              <button
                onClick={() => setMobileDrawerOpen(true)}
                className="lg:hidden mt-3 w-full flex items-center justify-center gap-2 py-2.5 rounded-xl border border-[#2a2a3a] text-gray-400 hover:text-white hover:border-[#0052FF]/50 transition-colors text-sm"
              >
                <Search size={14} />
                {ui.browseCategories}
              </button>
            </div>
          </div>
        </div>

        {/* 3-Column Layout */}
        <div className="max-w-screen-2xl mx-auto flex items-start">
          {/* Column 1: Left Sidebar — sticky, scrolls independently if content overflows */}
          <aside
            className="hidden lg:flex flex-col w-64 xl:w-72 shrink-0 border-r border-[#2a2a3a] bg-[#0d0d14] sticky overflow-y-auto"
            style={{ top: `${STICKY_TOP}px`, height: `calc(100vh - ${STICKY_TOP}px)` }}
          >
            <div className="p-4 border-b border-[#2a2a3a] shrink-0">
              <p className="text-xs text-gray-500 uppercase tracking-widest">{ui.categories}</p>
            </div>
            <div className="p-3 flex-1 overflow-y-auto">{LeftSidebar}</div>
          </aside>

          {/* Column 2: Main Article Panel — natural flow, no scroll container */}
          <div className="flex-1 min-w-0">
            {/* No-results zero state */}
            {debouncedQuery && searchResultArticles.length === 0 && (
              <div className="max-w-3xl mx-auto px-4 sm:px-8 py-20 flex flex-col items-center text-center gap-4">
                <div className="w-14 h-14 rounded-full bg-[#1a1a28] flex items-center justify-center mb-2">
                  <Search size={24} className="text-gray-500" />
                </div>
                <h2 className="text-white text-xl">{ui.noResultsTitle(debouncedQuery)}</h2>
                <p className="text-gray-400 text-sm max-w-sm">
                  {ui.noResultsDesc}
                </p>
                <div className="flex flex-wrap gap-2 justify-center mt-1">
                  {ui.popularSearches.map((s) => (
                    <button
                      key={s}
                      onClick={() => {
                        setSearchQuery(s);
                        setDebouncedQuery(s);
                      }}
                      className="px-3 py-1.5 text-xs rounded-full border border-[#2a2a3a] text-gray-400 hover:border-[#0052FF]/60 hover:text-white transition-colors"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Article view — shown when not in a zero-results state */}
            {(!debouncedQuery || searchResultArticles.length > 0) && (
              <article className="max-w-3xl mx-auto px-4 sm:px-8 py-8">
                {/* Breadcrumb */}
                <div className="flex items-center gap-2 text-xs text-gray-500 mb-6">
                  <span>{ui.breadcrumbRoot}</span>
                  <ChevronRight size={12} />
                  <span className="text-gray-400">{activeArticle.title}</span>
                </div>

                {/* Article Header */}
                <header className="mb-8">
                  <h1 className="text-2xl sm:text-3xl text-white mb-4 leading-tight">
                    {activeArticle.title}
                  </h1>
                </header>

                {/* Article Body */}
                <div className="prose-custom">
                  {activeArticle.id === 'sup-faq' ? (
                    <HelpCenterFAQPage />
                  ) : (
                    activeArticle.content.map((section) => renderSection(section, ui.faqSectionHeading))
                  )}
                </div>

                {activeArticle.id !== 'sup-faq' && (
                  <>
                    {/* Feedback */}
                    <div className="mt-12 pt-8 border-t border-[#2a2a3a]">
                      {feedbackGiven === null ? (
                        <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4">
                          <p className="text-gray-400 text-sm">{ui.feedbackQuestion}</p>
                          <div className="flex gap-3">
                            <button
                              onClick={() => handleArticleFeedback('yes')}
                              className="flex items-center gap-2 px-4 py-2 border border-[#2a2a3a] rounded-lg text-sm text-gray-300 hover:border-[#00FF94] hover:text-[#00FF94] transition-colors"
                            >
                              <ThumbsUp size={14} /> {ui.feedbackYes}
                            </button>
                            <button
                              onClick={() => handleArticleFeedback('no')}
                              className="flex items-center gap-2 px-4 py-2 border border-[#2a2a3a] rounded-lg text-sm text-gray-300 hover:border-red-400 hover:text-red-400 transition-colors"
                            >
                              <ThumbsDown size={14} /> {ui.feedbackNo}
                            </button>
                          </div>
                        </div>
                      ) : (
                        <motion.div
                          initial={{ opacity: 0, y: 8 }}
                          animate={{ opacity: 1, y: 0 }}
                          className="flex items-center gap-2 text-sm"
                        >
                          <CheckCircle size={16} className="text-[#00FF94]" />
                          <span className="text-gray-300">
                            {feedbackGiven === 'yes'
                              ? ui.feedbackThanks
                              : ui.feedbackImprove}
                          </span>
                        </motion.div>
                      )}
                    </div>

                    {/* Related Articles */}
                    <div className="mt-10">
                      <h3 className="text-gray-500 text-xs uppercase tracking-widest mb-4">
                        {ui.moreInCategory}
                      </h3>
                      <div className="space-y-2">
                        {helpData
                          .find((c) => c.articles.some((a) => a.id === activeArticleId))
                          ?.articles.filter((a) => a.id !== activeArticleId)
                          .slice(0, 3)
                          .map((related) => (
                            <button
                              key={related.id}
                              onClick={() => {
                                const cat = helpData.find((c) =>
                                  c.articles.some((a) => a.id === related.id),
                                );
                                if (cat) selectArticle(related.id, cat.id);
                              }}
                              className="w-full text-left flex items-center gap-3 px-4 py-3 rounded-xl border border-[#2a2a3a] hover:border-[#0052FF]/50 hover:bg-[#0052FF]/5 transition-all group"
                            >
                              <BookOpen
                                size={14}
                                className="text-gray-500 group-hover:text-[#0052FF] shrink-0"
                              />
                              <span className="text-gray-300 group-hover:text-white text-sm transition-colors">
                                {related.title}
                              </span>
                              <ChevronRight
                                size={14}
                                className="ml-auto text-gray-600 group-hover:text-[#0052FF]"
                              />
                            </button>
                          ))}
                      </div>
                    </div>
                  </>
                )}
              </article>
            )}
          </div>

          {/* Column 3: Right TOC — sticky, scrolls independently if TOC is long */}
          <aside
            className="hidden xl:flex flex-col w-56 shrink-0 border-l border-[#2a2a3a] bg-[#0d0d14] sticky overflow-y-auto"
            style={{ top: `${STICKY_TOP}px`, height: `calc(100vh - ${STICKY_TOP}px)` }}
          >
            <div className="p-4 shrink-0 border-b border-[#2a2a3a]">
              <p className="text-xs text-gray-500 uppercase tracking-widest">{ui.onThisPage}</p>
            </div>
            <nav className="p-4 space-y-1 overflow-y-auto">
              {tocItems.map((item) => (
                <button
                  key={item.id}
                  onClick={() => scrollToSection(item.id)}
                  className={`w-full text-left text-xs leading-snug px-2 py-1.5 rounded transition-colors ${
                    item.type === 'h3' ? 'pl-4' : ''
                  } ${
                    activeSectionId === item.id
                      ? 'text-[#6699FF] bg-[#0052FF]/10'
                      : 'text-gray-500 hover:text-gray-300'
                  }`}
                >
                  {item.heading}
                </button>
              ))}
            </nav>
          </aside>
        </div>
      </main>

      {/* Footer */}
      <footer className="border-t border-[#2a2a3a] bg-[#0a0a0f] py-6">
        <div className="max-w-screen-2xl mx-auto px-4 sm:px-6 flex flex-col sm:flex-row items-center justify-between gap-4">
          <p className="text-gray-600 text-xs">© 2026 KORVEX LTD. All rights reserved</p>
          <div className="flex items-center gap-6">
            <Link to="/" className="text-gray-600 hover:text-gray-400 text-xs transition-colors">
              {ui.footerHome}
            </Link>
            <Link
              to="/login"
              className="text-gray-600 hover:text-gray-400 text-xs transition-colors"
            >
              {ui.footerLogin}
            </Link>
            <Link
              to="/signup"
              className="text-gray-600 hover:text-gray-400 text-xs transition-colors"
            >
              {ui.footerSignUp}
            </Link>
          </div>
        </div>
      </footer>

      {/* Back to Top Button */}
      <AnimatePresence>
        {showBackToTop && (
          <motion.button
            initial={{ opacity: 0, scale: 0.8 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.8 }}
            transition={{ duration: 0.2, ease: 'easeOut' }}
            onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
            aria-label={ui.backToTop}
            className="fixed z-[99] bottom-5 right-5 sm:bottom-8 sm:right-8 w-11 h-11 rounded-full bg-[#1a1a28] border border-[#2a2a3a] text-gray-400 flex items-center justify-center shadow-lg hover:bg-[#0052FF] hover:border-[#0052FF] hover:text-white transition-colors duration-200"
          >
            <ArrowUp size={18} />
          </motion.button>
        )}
      </AnimatePresence>
    </div>
  );
}
