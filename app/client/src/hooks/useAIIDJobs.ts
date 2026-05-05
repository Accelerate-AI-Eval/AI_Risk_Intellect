import { useState, useEffect, useCallback } from 'react';
import { api } from '@/lib/api';

export interface AIIDJob {
  id: number;
  url: string;
  status: 'pending' | 'running' | 'done' | 'error' | 'skipped';
  tries: number;
  last_error: string;
  batch: string | null;
  kind: string;
  source: string;
  aiid_context: any;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface AIIDJobsResponse {
  jobs: AIIDJob[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface AIIDJobStats {
  total: number;
  by_status: Record<string, number>;
  by_source: Record<string, number>;
  avg_processing_time_seconds: number;
  recent_activity: {
    last_24h: number;
    completed_24h: number;
  };
}

export interface AIIDJobFilters {
  status?: string;
  source?: string;
  order?: 'asc' | 'desc';
  limit?: number;
  offset?: number;
}

const DEFAULT_FILTERS: AIIDJobFilters = {
  status: undefined,
  source: undefined,
  order: 'desc',
  limit: 50,
  offset: 0,
};

export function useAIIDJobs(initialFilters: Partial<AIIDJobFilters> = {}) {
  const [jobs, setJobs] = useState<AIIDJob[]>([]);
  const [stats, setStats] = useState<AIIDJobStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [statsLoading, setStatsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statsError, setStatsError] = useState<string | null>(null);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [filters, setFiltersState] = useState<AIIDJobFilters>({
    ...DEFAULT_FILTERS,
    ...initialFilters,
  });

  const currentPage = Math.floor((filters.offset || 0) / (filters.limit || 50)) + 1;
  const totalPages = Math.ceil(total / (filters.limit || 50));

  const fetchJobs = useCallback(async () => {
    setLoading(true);
    setError(null);
    
    try {
      const params = new URLSearchParams();
      
      if (filters.status && filters.status !== 'all') {
        params.append('status', filters.status);
      }
      if (filters.source && filters.source !== 'all') {
        params.append('source', filters.source);
      }
      if (filters.order) {
        params.append('order', filters.order);
      }
      if (filters.limit) {
        params.append('limit', filters.limit.toString());
      }
      if (filters.offset) {
        params.append('offset', filters.offset.toString());
      }

      const response = await api.get<AIIDJobsResponse>(`/api/aiid-jobs?${params.toString()}`);
      
      setJobs(response.data.jobs);
      setTotal(response.data.total);
      setHasMore(response.data.has_more);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to fetch AIID jobs');
      setJobs([]);
      setTotal(0);
      setHasMore(false);
    } finally {
      setLoading(false);
    }
  }, [filters]);

  const fetchStats = useCallback(async () => {
    setStatsLoading(true);
    setStatsError(null);
    
    try {
      const response = await api.get<AIIDJobStats>('/api/aiid-jobs/stats');
      setStats(response.data);
    } catch (err: any) {
      setStatsError(err.response?.data?.detail || err.message || 'Failed to fetch AIID job stats');
      setStats(null);
    } finally {
      setStatsLoading(false);
    }
  }, []);

  const setFilters = useCallback((newFilters: Partial<AIIDJobFilters>) => {
    setFiltersState(prev => ({
      ...prev,
      ...newFilters,
      offset: newFilters.offset !== undefined ? newFilters.offset : 0,
    }));
  }, []);

  const refresh = useCallback(async () => {
    await fetchJobs();
  }, [fetchJobs]);

  const refreshStats = useCallback(async () => {
    await fetchStats();
  }, [fetchStats]);

  const deleteJob = useCallback(async (jobId: number) => {
    try {
      await api.delete(`/api/aiid-jobs/${jobId}`);
      await refresh();
      await refreshStats();
    } catch (err: any) {
      throw new Error(err.response?.data?.detail || err.message || 'Failed to delete AIID job');
    }
  }, [refresh, refreshStats]);

  const retryJob = useCallback(async (jobId: number) => {
    try {
      const response = await api.post<{ job: AIIDJob; message: string }>(`/api/aiid-jobs/${jobId}/retry`);
      await refresh();
      await refreshStats();
      return response.data.job;
    } catch (err: any) {
      throw new Error(err.response?.data?.detail || err.message || 'Failed to retry AIID job');
    }
  }, [refresh, refreshStats]);

  const nextPage = useCallback(() => {
    if (hasMore) {
      setFilters({ offset: (filters.offset || 0) + (filters.limit || 50) });
    }
  }, [hasMore, filters.offset, filters.limit, setFilters]);

  const prevPage = useCallback(() => {
    const newOffset = Math.max(0, (filters.offset || 0) - (filters.limit || 50));
    setFilters({ offset: newOffset });
  }, [filters.offset, filters.limit, setFilters]);

  useEffect(() => {
    fetchJobs();
  }, [fetchJobs]);

  useEffect(() => {
    fetchStats();
  }, [fetchStats]);

  return {
    jobs,
    stats,
    loading,
    statsLoading,
    error,
    statsError,
    total,
    hasMore,
    currentPage,
    totalPages,
    filters,
    setFilters,
    refresh,
    refreshStats,
    deleteJob,
    retryJob,
    nextPage,
    prevPage,
  };
}
