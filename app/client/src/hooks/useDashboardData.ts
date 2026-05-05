import { useQuery } from "@tanstack/react-query";
import {
  fetchDashboardSummary,
  fetchJobsSummary,
  fetchPlatformMetrics,
  fetchRiskDomains,
  fetchRiskCategories,
  fetchIndustries,
  DashboardSummary,
  JobsSummary,
  PlatformMetrics,
  RiskDomain,
  RiskCategoriesDistribution,
  IndustryDistribution,
} from "@/lib/api";

export interface QueryError {
  endpoint: string;
  message: string;
}

export function useDashboardSummary() {
  return useQuery<DashboardSummary>({
    queryKey: ["dashboardSummary"],
    queryFn: fetchDashboardSummary,
    staleTime: 30000,
    refetchInterval: 60000,
    retry: 1,
  });
}

export function useJobsSummary() {
  return useQuery<JobsSummary>({
    queryKey: ["jobsSummary"],
    queryFn: fetchJobsSummary,
    staleTime: 30000,
    refetchInterval: 60000,
    retry: 1,
  });
}

export function usePlatformMetrics() {
  return useQuery<PlatformMetrics>({
    queryKey: ["platformMetrics"],
    queryFn: fetchPlatformMetrics,
    staleTime: 30000,
    refetchInterval: 60000,
    retry: 1,
  });
}

export function useRiskDomains() {
  return useQuery<Record<RiskDomain, number>>({
    queryKey: ["riskDomains"],
    queryFn: fetchRiskDomains,
    staleTime: 30000,
    refetchInterval: 60000,
    retry: 1,
  });
}

export function useRiskCategories() {
  return useQuery<RiskCategoriesDistribution>({
    queryKey: ["riskCategories"],
    queryFn: fetchRiskCategories,
    staleTime: 30000,
    refetchInterval: 60000,
    retry: 1,
  });
}

export function useIndustries() {
  return useQuery<IndustryDistribution>({
    queryKey: ["industries"],
    queryFn: fetchIndustries,
    staleTime: 30000,
    refetchInterval: 60000,
    retry: 1,
  });
}

function extractErrorMessage(error: unknown): string {
  if (!error) return "Unknown error";
  if (typeof error === "object" && error !== null) {
    const axiosError = error as { response?: { status?: number; data?: { detail?: string } }; message?: string };
    if (axiosError.response?.status) {
      const detail = axiosError.response?.data?.detail;
      return detail
        ? `${axiosError.response.status}: ${detail}`
        : `HTTP ${axiosError.response.status}`;
    }
    if (axiosError.message) return axiosError.message;
  }
  return String(error);
}

export function useDashboardData() {
  const dashboardSummary = useDashboardSummary();
  const jobsSummary = useJobsSummary();
  const platformMetrics = usePlatformMetrics();
  const riskDomains = useRiskDomains();
  const riskCategories = useRiskCategories();
  const industries = useIndustries();

  const isLoading =
    dashboardSummary.isLoading ||
    jobsSummary.isLoading ||
    platformMetrics.isLoading ||
    riskDomains.isLoading ||
    riskCategories.isLoading ||
    industries.isLoading;

  // All queries failed with no data — catastrophic error
  const isError =
    dashboardSummary.isError &&
    jobsSummary.isError &&
    platformMetrics.isError &&
    riskDomains.isError &&
    riskCategories.isError &&
    industries.isError;

  // Build per-endpoint error details for notification display
  const errorDetails: QueryError[] = [
    dashboardSummary.isError && {
      endpoint: "/dashboard/summary",
      message: extractErrorMessage(dashboardSummary.error),
    },
    jobsSummary.isError && {
      endpoint: "/dashboard/jobs/summary",
      message: extractErrorMessage(jobsSummary.error),
    },
    platformMetrics.isError && {
      endpoint: "/dashboard/platform-metrics",
      message: extractErrorMessage(platformMetrics.error),
    },
    riskDomains.isError && {
      endpoint: "/dashboard/risk-domains",
      message: extractErrorMessage(riskDomains.error),
    },
    riskCategories.isError && {
      endpoint: "/dashboard/risk-categories",
      message: extractErrorMessage(riskCategories.error),
    },
    industries.isError && {
      endpoint: "/dashboard/industries",
      message: extractErrorMessage(industries.error),
    },
  ].filter(Boolean) as QueryError[];

  const hasPartialErrors = errorDetails.length > 0;

  return {
    dashboardSummary: dashboardSummary.data,
    jobsSummary: jobsSummary.data,
    platformMetrics: platformMetrics.data,
    riskDomains: riskDomains.data,
    riskCategories: riskCategories.data,
    industries: industries.data,
    isLoading,
    isError,
    hasPartialErrors,
    errorDetails,
    refetch: () => {
      dashboardSummary.refetch();
      jobsSummary.refetch();
      platformMetrics.refetch();
      riskDomains.refetch();
      riskCategories.refetch();
      industries.refetch();
    },
  };
}
