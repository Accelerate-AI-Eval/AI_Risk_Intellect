import { useState, useEffect, useCallback } from 'react';
import { api } from '@/lib/api';

// Types based on your analytics API
export interface Article {
  id: number;
  title: string;
  url: string;
  sha256: string;
  raw_text: string | null;
  created_at: string;
  extraction_count: number;
}

export interface ArticlesResponse {
  articles: Article[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface Risk {
  risk_id: number;
  risk_title: string;
  domains: string;
  description: string;
  attack_vector: string;
  observable_indicators: string;
  data_to_identify_risk: string;
  evidence_sources: string;
  intent: string;
  timing: string;
  risk_type_detected: string;
  primary_risk: string;
  secondary_risks: string;
  sector: string;
  industry: string;
  
  // Analysis fields
  analysis_json?: any;
  justification?: any;
  total_accuracy_score?: number;
  context_clarity_score?: number;
  keyword_score?: number;
  tagging_accuracy_score?: number;
  evidence_strength_score?: number;
  model_confidence_level?: string;
  model_name?: string;
  
  created_at: string;
}

export interface RisksResponse {
  risks: Risk[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface RiskDetail extends Risk {
  articles: Article[];
  evidence: {
    snippet: string;
  };
  analysis?: any;
  justification?: any;
}

export interface RecentRisks {
  risks: Risk[];
  days: number;
  count: number;
}

export interface Categories {
  risk_types: Array<{
    risk_type: string;
    count: number;
  }>;
  primary_risks: Array<{
    primary_risk: string;
    count: number;
  }>;
  tags: Array<{
    namespace: string;
    name: string;
    tag: string;
    count: number;
  }>;
}

export interface SeverityAnalysis {
  severity_distribution: Record<string, {
    count: number;
    label: string;
    description: string;
  }>;
  likelihood_distribution: Record<string, {
    count: number;
    label: string;
    description: string;
  }>;
  severity_likelihood_matrix: Array<{
    severity: number;
    likelihood: number;
    count: number;
    severity_label: string;
    likelihood_label: string;
  }>;
  high_severity_risks: Risk[];
}

export interface AnalyticsSummary {
  totals: {
    articles: number;
    risks: number;
    recent_articles: number;
    recent_risks: number;
  };
  top_taxonomy_labels: Array<{
    label: string;
    count: number;
  }>;
  top_tags: Array<{
    tag: string;
    count: number;
  }>;
  severity_distribution: Record<string, {
    count: number;
    label: string;
    description: string;
  }>;
}

export interface ArticleFilters {
  source?: string;
  order?: 'asc' | 'desc';
  limit?: number;
  offset?: number;
}

export interface RiskFilters {
  risk_type?: string;
  primary_risk?: string;
  tag?: string;
  order?: 'asc' | 'desc';
  limit?: number;
  offset?: number;
}

export interface UseAnalyticsReturn {
  // Data
  articles: Article[];
  risks: Risk[];
  summary: AnalyticsSummary | null;
  categories: Categories | null;
  severityAnalysis: SeverityAnalysis | null;
  recentRisks: RecentRisks | null;
  
  // Loading states
  articlesLoading: boolean;
  risksLoading: boolean;
  summaryLoading: boolean;
  categoriesLoading: boolean;
  severityLoading: boolean;
  recentRisksLoading: boolean;
  
  // Error states
  articlesError: string | null;
  risksError: string | null;
  summaryError: string | null;
  categoriesError: string | null;
  severityError: string | null;
  recentRisksError: string | null;
  
  // Pagination
  articlesTotal: number;
  risksTotal: number;
  articlesHasMore: boolean;
  risksHasMore: boolean;
  
  // Filters
  articleFilters: ArticleFilters;
  riskFilters: RiskFilters;
  setArticleFilters: (filters: Partial<ArticleFilters>) => void;
  setRiskFilters: (filters: Partial<RiskFilters>) => void;
  
  // Actions
  refreshArticles: () => Promise<void>;
  refreshRisks: () => Promise<void>;
  refreshSummary: () => Promise<void>;
  refreshCategories: () => Promise<void>;
  refreshSeverityAnalysis: () => Promise<void>;
  refreshRecentRisks: (days?: number) => Promise<void>;
  getArticleDetails: (articleId: number) => Promise<Article & { extractions: Risk[] }>;
  getRiskDetails: (riskId: number) => Promise<RiskDetail>;
  
  // Pagination actions
  nextArticlesPage: () => void;
  prevArticlesPage: () => void;
  nextRisksPage: () => void;
  prevRisksPage: () => void;
}

const DEFAULT_ARTICLE_FILTERS: ArticleFilters = {
  order: 'desc',
  limit: 25,
  offset: 0,
};

const DEFAULT_RISK_FILTERS: RiskFilters = {
  order: 'desc',
  limit: 50,
  offset: 0,
};

export function useAnalytics(
  initialArticleFilters: Partial<ArticleFilters> = {},
  initialRiskFilters: Partial<RiskFilters> = {}
): UseAnalyticsReturn {
  // Data state
  const [articles, setArticles] = useState<Article[]>([]);
  const [risks, setRisks] = useState<Risk[]>([]);
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [categories, setCategories] = useState<Categories | null>(null);
  const [severityAnalysis, setSeverityAnalysis] = useState<SeverityAnalysis | null>(null);
  const [recentRisks, setRecentRisks] = useState<RecentRisks | null>(null);
  
  // Loading states
  const [articlesLoading, setArticlesLoading] = useState(false);
  const [risksLoading, setRisksLoading] = useState(false);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [categoriesLoading, setCategoriesLoading] = useState(false);
  const [severityLoading, setSeverityLoading] = useState(false);
  const [recentRisksLoading, setRecentRisksLoading] = useState(false);
  
  // Error states
  const [articlesError, setArticlesError] = useState<string | null>(null);
  const [risksError, setRisksError] = useState<string | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [categoriesError, setCategoriesError] = useState<string | null>(null);
  const [severityError, setSeverityError] = useState<string | null>(null);
  const [recentRisksError, setRecentRisksError] = useState<string | null>(null);
  
  // Pagination state
  const [articlesTotal, setArticlesTotal] = useState(0);
  const [risksTotal, setRisksTotal] = useState(0);
  const [articlesHasMore, setArticlesHasMore] = useState(false);
  const [risksHasMore, setRisksHasMore] = useState(false);
  
  // Filter state
  const [articleFilters, setArticleFiltersState] = useState<ArticleFilters>({
    ...DEFAULT_ARTICLE_FILTERS,
    ...initialArticleFilters,
  });
  const [riskFilters, setRiskFiltersState] = useState<RiskFilters>({
    ...DEFAULT_RISK_FILTERS,
    ...initialRiskFilters,
  });

  // Fetch functions
  const fetchArticles = useCallback(async () => {
    setArticlesLoading(true);
    setArticlesError(null);
    
    try {
      const params = new URLSearchParams();
      
      if (articleFilters.source) params.append('source', articleFilters.source);
      if (articleFilters.order) params.append('order', articleFilters.order);
      if (articleFilters.limit) params.append('limit', articleFilters.limit.toString());
      if (articleFilters.offset) params.append('offset', articleFilters.offset.toString());

      const response = await api.get<ArticlesResponse>(`/api/analytics/articles?${params.toString()}`);
      
      setArticles(response.data.articles);
      setArticlesTotal(response.data.total);
      setArticlesHasMore(response.data.has_more);
    } catch (err: any) {
      setArticlesError(err.response?.data?.detail || err.message || 'Failed to fetch articles');
      setArticles([]);
    } finally {
      setArticlesLoading(false);
    }
  }, [articleFilters]);

  const fetchRisks = useCallback(async () => {
    setRisksLoading(true);
    setRisksError(null);
    
    try {
      const params = new URLSearchParams();
      
      if (riskFilters.risk_type) params.append('risk_type', riskFilters.risk_type);
      if (riskFilters.primary_risk) params.append('primary_risk', riskFilters.primary_risk);
      if (riskFilters.tag) params.append('tag', riskFilters.tag);
      if (riskFilters.order) params.append('order', riskFilters.order);
      if (riskFilters.limit) params.append('limit', riskFilters.limit.toString());
      if (riskFilters.offset) params.append('offset', riskFilters.offset.toString());

      const response = await api.get<RisksResponse>(`/api/analytics/risks?${params.toString()}`);
      
      setRisks(response.data.risks);
      setRisksTotal(response.data.total);
      setRisksHasMore(response.data.has_more);
    } catch (err: any) {
      setRisksError(err.response?.data?.detail || err.message || 'Failed to fetch risks');
      setRisks([]);
    } finally {
      setRisksLoading(false);
    }
  }, [riskFilters]);

  const fetchSummary = useCallback(async () => {
    setSummaryLoading(true);
    setSummaryError(null);
    
    try {
      const response = await api.get<AnalyticsSummary>('/api/analytics/summary');
      setSummary(response.data);
    } catch (err: any) {
      setSummaryError(err.response?.data?.detail || err.message || 'Failed to fetch summary');
      setSummary(null);
    } finally {
      setSummaryLoading(false);
    }
  }, []);

  const fetchCategories = useCallback(async () => {
    setCategoriesLoading(true);
    setCategoriesError(null);
    
    try {
      const response = await api.get<Categories>('/api/analytics/categories');
      setCategories(response.data);
    } catch (err: any) {
      setCategoriesError(err.response?.data?.detail || err.message || 'Failed to fetch categories');
      setCategories(null);
    } finally {
      setCategoriesLoading(false);
    }
  }, []);

  const fetchSeverityAnalysis = useCallback(async () => {
    setSeverityLoading(true);
    setSeverityError(null);
    
    try {
      const response = await api.get<SeverityAnalysis>('/api/analytics/severity');
      setSeverityAnalysis(response.data);
    } catch (err: any) {
      setSeverityError(err.response?.data?.detail || err.message || 'Failed to fetch severity analysis');
      setSeverityAnalysis(null);
    } finally {
      setSeverityLoading(false);
    }
  }, []);

  const fetchRecentRisks = useCallback(async (days: number = 7) => {
    setRecentRisksLoading(true);
    setRecentRisksError(null);
    
    try {
      const response = await api.get<RecentRisks>(`/api/analytics/risks/recent?days=${days}`);
      setRecentRisks(response.data);
    } catch (err: any) {
      setRecentRisksError(err.response?.data?.detail || err.message || 'Failed to fetch recent risks');
      setRecentRisks(null);
    } finally {
      setRecentRisksLoading(false);
    }
  }, []);

  // Detail fetch functions
  const getArticleDetails = useCallback(async (articleId: number) => {
    const response = await api.get<Article & { extractions: Risk[] }>(`/api/analytics/articles/${articleId}`);
    return response.data;
  }, []);

  const getRiskDetails = useCallback(async (riskId: number) => {
    const response = await api.get<RiskDetail>(`/api/analytics/risks/${riskId}`);
    return response.data;
  }, []);

  // Filter setters with pagination reset
  const setArticleFilters = useCallback((newFilters: Partial<ArticleFilters>) => {
    setArticleFiltersState(prev => ({
      ...prev,
      ...newFilters,
      offset: newFilters.offset !== undefined ? newFilters.offset : 0,
    }));
  }, []);

  const setRiskFilters = useCallback((newFilters: Partial<RiskFilters>) => {
    setRiskFiltersState(prev => ({
      ...prev,
      ...newFilters,
      offset: newFilters.offset !== undefined ? newFilters.offset : 0,
    }));
  }, []);

  // Pagination actions
  const nextArticlesPage = useCallback(() => {
    if (articlesHasMore) {
      setArticleFilters({ offset: (articleFilters.offset || 0) + (articleFilters.limit || 25) });
    }
  }, [articlesHasMore, articleFilters.offset, articleFilters.limit, setArticleFilters]);

  const prevArticlesPage = useCallback(() => {
    const newOffset = Math.max(0, (articleFilters.offset || 0) - (articleFilters.limit || 25));
    setArticleFilters({ offset: newOffset });
  }, [articleFilters.offset, articleFilters.limit, setArticleFilters]);

  const nextRisksPage = useCallback(() => {
    if (risksHasMore) {
      setRiskFilters({ offset: (riskFilters.offset || 0) + (riskFilters.limit || 50) });
    }
  }, [risksHasMore, riskFilters.offset, riskFilters.limit, setRiskFilters]);

  const prevRisksPage = useCallback(() => {
    const newOffset = Math.max(0, (riskFilters.offset || 0) - (riskFilters.limit || 50));
    setRiskFilters({ offset: newOffset });
  }, [riskFilters.offset, riskFilters.limit, setRiskFilters]);

  // Effects
  useEffect(() => {
    fetchArticles();
  }, [fetchArticles]);

  useEffect(() => {
    fetchRisks();
  }, [fetchRisks]);

  return {
    // Data
    articles,
    risks,
    summary,
    categories,
    severityAnalysis,
    recentRisks,
    
    // Loading states
    articlesLoading,
    risksLoading,
    summaryLoading,
    categoriesLoading,
    severityLoading,
    recentRisksLoading,
    
    // Error states
    articlesError,
    risksError,
    summaryError,
    categoriesError,
    severityError,
    recentRisksError,
    
    // Pagination
    articlesTotal,
    risksTotal,
    articlesHasMore,
    risksHasMore,
    
    // Filters
    articleFilters,
    riskFilters,
    setArticleFilters,
    setRiskFilters,
    
    // Actions
    refreshArticles: fetchArticles,
    refreshRisks: fetchRisks,
    refreshSummary: fetchSummary,
    refreshCategories: fetchCategories,
    refreshSeverityAnalysis: fetchSeverityAnalysis,
    refreshRecentRisks: fetchRecentRisks,
    getArticleDetails,
    getRiskDetails,
    
    // Pagination actions
    nextArticlesPage,
    prevArticlesPage,
    nextRisksPage,
    prevRisksPage,
  };
}