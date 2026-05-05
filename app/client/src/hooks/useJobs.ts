import { useState, useEffect, useCallback } from 'react';
import { api } from '@/lib/api';

// Types based on your API
export interface Job {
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

export interface JobsResponse {
  jobs: Job[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface JobStats {
  total: number;
  by_status: Record<string, number>;
  by_kind: Record<string, number>;
  by_source: Record<string, number>;
  avg_processing_time_seconds: number;
  recent_activity: {
    last_24h: number;
    completed_24h: number;
  };
  processing_stats: {
    completed_jobs_analyzed: number;
    total_completed_jobs: number;
    jobs_with_accurate_timing: number;
  };
}

export interface JobFilters {
  status?: string;
  kind?: string;
  source?: string;
  order?: 'asc' | 'desc';
  limit?: number;
  offset?: number;
}

export interface UseJobsReturn {
  // Data
  jobs: Job[];
  stats: JobStats | null;
  
  // Loading states
  loading: boolean;
  statsLoading: boolean;
  
  // Error states
  error: string | null;
  statsError: string | null;
  
  // Pagination
  total: number;
  hasMore: boolean;
  currentPage: number;
  totalPages: number;
  
  // Filters
  filters: JobFilters;
  setFilters: (filters: Partial<JobFilters>) => void;
  
  // Actions
  refresh: () => Promise<void>;
  refreshStats: () => Promise<void>;
  createJob: (jobData: { url: string; kind?: string; source?: string }) => Promise<Job>;
  deleteJob: (jobId: number) => Promise<void>;
  retryJob: (jobId: number) => Promise<Job>;
  updateJobStatus: (jobId: number, status: string) => Promise<Job>;
  
  // Pagination actions
  nextPage: () => void;
  prevPage: () => void;
  goToPage: (page: number) => void;
}

const DEFAULT_FILTERS: JobFilters = {
  status: undefined,
  kind: undefined,
  source: undefined,
  order: 'desc',
  limit: 50,
  offset: 0,
};

export function useJobs(initialFilters: Partial<JobFilters> = {}): UseJobsReturn {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [stats, setStats] = useState<JobStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [statsLoading, setStatsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statsError, setStatsError] = useState<string | null>(null);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [filters, setFiltersState] = useState<JobFilters>({
    ...DEFAULT_FILTERS,
    ...initialFilters,
  });

  // Pagination calculations
  const currentPage = Math.floor((filters.offset || 0) / (filters.limit || 50)) + 1;
  const totalPages = Math.ceil(total / (filters.limit || 50));

  // Fetch jobs
  const fetchJobs = useCallback(async () => {
    setLoading(true);
    setError(null);
    
    try {
      const params = new URLSearchParams();
      
      if (filters.status && filters.status !== 'all') {
        params.append('status', filters.status);
      }
      if (filters.kind && filters.kind !== 'all') {
        params.append('kind', filters.kind);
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

      const response = await api.get<JobsResponse>(`/api/jobs?${params.toString()}`);
      
      setJobs(response.data.jobs);
      setTotal(response.data.total);
      setHasMore(response.data.has_more);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to fetch jobs');
      setJobs([]);
      setTotal(0);
      setHasMore(false);
    } finally {
      setLoading(false);
    }
  }, [filters]);

  // Fetch job statistics
  const fetchStats = useCallback(async () => {
    setStatsLoading(true);
    setStatsError(null);
    
    try {
      const response = await api.get<JobStats>('/api/jobs/stats');
      setStats(response.data);
    } catch (err: any) {
      setStatsError(err.response?.data?.detail || err.message || 'Failed to fetch job stats');
      setStats(null);
    } finally {
      setStatsLoading(false);
    }
  }, []);

  // Set filters with reset to first page
  const setFilters = useCallback((newFilters: Partial<JobFilters>) => {
    setFiltersState(prev => ({
      ...prev,
      ...newFilters,
      offset: newFilters.offset !== undefined ? newFilters.offset : 0, // Reset to first page unless explicitly set
    }));
  }, []);

  // Refresh functions
  const refresh = useCallback(async () => {
    await fetchJobs();
  }, [fetchJobs]);

  const refreshStats = useCallback(async () => {
    await fetchStats();
  }, [fetchStats]);

  // Job actions
  const createJob = useCallback(async (jobData: { url: string; kind?: string; source?: string }) => {
    try {
      const response = await api.post<{ job: Job; note: string }>('/api/jobs', jobData);
      await refresh(); // Refresh the list
      return response.data.job;
    } catch (err: any) {
      throw new Error(err.response?.data?.detail || err.message || 'Failed to create job');
    }
  }, [refresh]);

  const deleteJob = useCallback(async (jobId: number) => {
    try {
      await api.delete(`/api/jobs/${jobId}`);
      await refresh(); // Refresh the list
      await refreshStats(); // Refresh stats
    } catch (err: any) {
      throw new Error(err.response?.data?.detail || err.message || 'Failed to delete job');
    }
  }, [refresh, refreshStats]);

  const retryJob = useCallback(async (jobId: number) => {
    try {
      const response = await api.post<{ job: Job; message: string }>(`/api/jobs/${jobId}/retry`);
      await refresh(); // Refresh the list
      await refreshStats(); // Refresh stats
      return response.data.job;
    } catch (err: any) {
      throw new Error(err.response?.data?.detail || err.message || 'Failed to retry job');
    }
  }, [refresh, refreshStats]);

  const updateJobStatus = useCallback(async (jobId: number, status: string) => {
    try {
      const response = await api.patch<Job>(`/api/jobs/${jobId}/status`, { status });
      await refresh(); // Refresh the list
      await refreshStats(); // Refresh stats
      return response.data;
    } catch (err: any) {
      throw new Error(err.response?.data?.detail || err.message || 'Failed to update job status');
    }
  }, [refresh, refreshStats]);

  // Pagination actions
  const nextPage = useCallback(() => {
    if (hasMore) {
      setFilters({ offset: (filters.offset || 0) + (filters.limit || 50) });
    }
  }, [hasMore, filters.offset, filters.limit, setFilters]);

  const prevPage = useCallback(() => {
    const newOffset = Math.max(0, (filters.offset || 0) - (filters.limit || 50));
    setFilters({ offset: newOffset });
  }, [filters.offset, filters.limit, setFilters]);

  const goToPage = useCallback((page: number) => {
    const newOffset = (page - 1) * (filters.limit || 50);
    setFilters({ offset: newOffset });
  }, [filters.limit, setFilters]);

  // Effects
  useEffect(() => {
    fetchJobs();
  }, [fetchJobs]);

  useEffect(() => {
    fetchStats();
  }, [fetchStats]);

  return {
    // Data
    jobs,
    stats,
    
    // Loading states
    loading,
    statsLoading,
    
    // Error states
    error,
    statsError,
    
    // Pagination
    total,
    hasMore,
    currentPage,
    totalPages,
    
    // Filters
    filters,
    setFilters,
    
    // Actions
    refresh,
    refreshStats,
    createJob,
    deleteJob,
    retryJob,
    updateJobStatus,
    
    // Pagination actions
    nextPage,
    prevPage,
    goToPage,
  };
}