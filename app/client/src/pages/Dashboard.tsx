import { FileText, Shield, CheckCircle, Clock, Zap, Activity, RefreshCw, Target, TrendingUp, AlertTriangle, X } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EnhancedStatCard } from "@/components/dashboard/EnhancedStatCard";
import { RiskDomainCard } from "@/components/dashboard/RiskDomainCard";
import { ExpandableRiskCategoriesCard, SecondaryRiskTag, RiskCategoryTrend } from "@/components/dashboard/ExpandableRiskCategoriesCard";
import { SeverityDistributionCard } from "@/components/dashboard/SeverityDistributionCard";
import { SectorIndustryCard } from "@/components/dashboard/SectorIndustryCard";
import { IndustryDistribution } from "@/lib/api";
import { IndustryDeepDive } from "@/components/dashboard/IndustryDeepDive";
import { WeeklyHeatmap } from "@/components/dashboard/WeeklyHeatmap";
import { useDashboardData } from "@/hooks/useDashboardData";
import { useState } from "react";

const secondaryTagLabels: Record<SecondaryRiskTag, string> = {
  security_risk: "Security Risk",
  privacy_risk: "Privacy Risk",
  technical_performance_risk: "Technical/Performance Risk",
  data_risk: "Data Risk",
  compliance_regulatory_risk: "Compliance/Regulatory Risk",
  legal_liability_risk: "Legal/Liability Risk",
  third_party_vendor_risk: "Third-Party/Vendor Risk",
  business_financial_risk: "Business/Financial Risk",
  reputational_risk: "Reputational Risk",
  ethical_risk: "Ethical Risk",
  strategic_risk: "Strategic Risk",
};

const sampleConfidence = {
  average: 87.4,
  high: 2847,
  medium: 892,
  low: 153,
};

// Mock severity distribution data
const mockSeverityData = [
  { name: "Low", value: 2139, previousValue: 1892, color: "hsl(160, 84%, 39%)" },
  { name: "Medium", value: 1756, previousValue: 1834, color: "hsl(38, 92%, 50%)" },
  { name: "High", value: 632, previousValue: 589, color: "hsl(25, 95%, 53%)" },
  { name: "Critical", value: 189, previousValue: 212, color: "hsl(0, 72%, 51%)" },
];

// Empty industries fallback
const emptyIndustries: IndustryDistribution = {
  public: {},
  private: {},
  nonprofit: {},
};

export default function Dashboard() {
  const [selectedDomain, setSelectedDomain] = useState<string | null>(null);
  const [deepDiveIndustry, setDeepDiveIndustry] = useState<{ name: string; sector: "public" | "private" | "nonprofit" } | null>(null);
  const [errorBannerDismissed, setErrorBannerDismissed] = useState(false);

  const {
    platformMetrics,
    riskDomains,
    riskCategories,
    industries,
    isLoading,
    isError,
    hasPartialErrors,
    errorDetails,
    refetch,
  } = useDashboardData();

  // Prepare primary category data with tags
  const technicalTags: SecondaryRiskTag[] = ["security_risk", "privacy_risk", "technical_performance_risk", "data_risk"];
  const operationalTags: SecondaryRiskTag[] = ["compliance_regulatory_risk", "legal_liability_risk", "third_party_vendor_risk"];
  const businessTags: SecondaryRiskTag[] = ["business_financial_risk", "reputational_risk", "ethical_risk", "strategic_risk"];

  const primaryCategoryData = riskCategories ? [
    { name: "Technical", value: riskCategories.primary.technical, color: "hsl(var(--primary))", tags: technicalTags },
    { name: "Operational", value: riskCategories.primary.operational, color: "hsl(var(--warning))", tags: operationalTags },
    { name: "Business", value: riskCategories.primary.business, color: "hsl(280, 70%, 50%)", tags: businessTags },
  ] : [];

  // Prepare trend data from secondary categories (current counts only, no historical data yet)
  const allTrendCategories: RiskCategoryTrend[] = riskCategories ? [
    { category: "security_risk", label: "Security Risk", current: riskCategories.secondary.security_risk, previous: 0, change: 0, changePercent: 0, trend: "stable" },
    { category: "privacy_risk", label: "Privacy Risk", current: riskCategories.secondary.privacy_risk, previous: 0, change: 0, changePercent: 0, trend: "stable" },
    { category: "technical_performance_risk", label: "Technical/Performance Risk", current: riskCategories.secondary.technical_performance_risk, previous: 0, change: 0, changePercent: 0, trend: "stable" },
    { category: "data_risk", label: "Data Risk", current: riskCategories.secondary.data_risk, previous: 0, change: 0, changePercent: 0, trend: "stable" },
    { category: "compliance_regulatory_risk", label: "Compliance/Regulatory Risk", current: riskCategories.secondary.compliance_regulatory_risk, previous: 0, change: 0, changePercent: 0, trend: "stable" },
    { category: "legal_liability_risk", label: "Legal/Liability Risk", current: riskCategories.secondary.legal_liability_risk, previous: 0, change: 0, changePercent: 0, trend: "stable" },
    { category: "third_party_vendor_risk", label: "Third-Party/Vendor Risk", current: riskCategories.secondary.third_party_vendor_risk, previous: 0, change: 0, changePercent: 0, trend: "stable" },
    { category: "business_financial_risk", label: "Business/Financial Risk", current: riskCategories.secondary.business_financial_risk, previous: 0, change: 0, changePercent: 0, trend: "stable" },
    { category: "reputational_risk", label: "Reputational Risk", current: riskCategories.secondary.reputational_risk, previous: 0, change: 0, changePercent: 0, trend: "stable" },
    { category: "ethical_risk", label: "Ethical Risk", current: riskCategories.secondary.ethical_risk, previous: 0, change: 0, changePercent: 0, trend: "stable" },
    { category: "strategic_risk", label: "Strategic Risk", current: riskCategories.secondary.strategic_risk, previous: 0, change: 0, changePercent: 0, trend: "stable" },
  ] : [];

  if (isLoading) {
    return (
      <div className="space-y-6 animate-fade-in">
        <div className="h-8 w-32 bg-muted rounded animate-pulse" />
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
          {[...Array(6)].map((_, i) => (
            <div key={i} className="h-28 bg-muted rounded animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  if (isError) {
    return (
      <div className="flex flex-col items-center justify-center h-96 space-y-4">
        <AlertTriangle className="w-10 h-10 text-destructive" />
        <p className="text-foreground font-semibold">Unable to load dashboard</p>
        <p className="text-muted-foreground text-sm text-center max-w-sm">
          All data endpoints are unavailable. Check that the backend is running on port 8000.
        </p>
        <Button onClick={() => refetch()} variant="outline" className="gap-2">
          <RefreshCw className="w-4 h-4" />
          Retry
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-8 animate-fade-in">
      {/* Partial Error Banner */}
      {hasPartialErrors && !errorBannerDismissed && (
        <div className="bg-destructive/10 border border-destructive/30 rounded-lg px-4 py-3">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-destructive mt-0.5 flex-shrink-0" />
              <div>
                <p className="text-sm font-medium text-destructive">Some data could not be loaded</p>
                <ul className="mt-1 space-y-0.5">
                  {errorDetails.map((err) => (
                    <li key={err.endpoint} className="text-xs text-muted-foreground">
                      <span className="font-mono text-destructive/80">{err.endpoint}</span>
                      {" — "}{err.message}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
            <div className="flex items-center gap-2 flex-shrink-0">
              <Button onClick={() => refetch()} variant="ghost" size="sm" className="text-destructive hover:text-destructive gap-1 h-7 px-2 text-xs">
                <RefreshCw className="w-3 h-3" />
                Retry
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setErrorBannerDismissed(true)}
                className="text-muted-foreground h-7 w-7 p-0"
              >
                <X className="w-3 h-3" />
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Page Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Dashboard</h1>
          <p className="text-muted-foreground mt-1">AI Risk Intelligence Platform Overview</p>
        </div>
        <Button onClick={() => { setErrorBannerDismissed(false); refetch(); }} variant="outline" size="sm" className="gap-2">
          <RefreshCw className="w-4 h-4" />
          Refresh
        </Button>
      </div>

      {/* SECTION 1: Platform Metrics */}
      <div>
        <div className="flex items-center gap-2 mb-4">
          <Target className="w-5 h-5 text-primary" />
          <h2 className="text-sm font-semibold text-foreground uppercase tracking-wider">Platform Metrics</h2>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
          <EnhancedStatCard
            title="Total Articles"
            value={platformMetrics?.totalArticles?.current?.toLocaleString() ?? "—"}
            previousValue={platformMetrics?.totalArticles?.previous}
            change={platformMetrics?.totalArticles?.change}
            changePercent={platformMetrics?.totalArticles?.changePercent}
            trend={platformMetrics?.totalArticles?.trend}
            sparklineData={platformMetrics?.totalArticles?.sparkline}
            icon={<FileText className="w-5 h-5" />}
            variant="primary"
          />
          <EnhancedStatCard
            title="Risks Mapped"
            value={platformMetrics?.risksMapped?.current?.toLocaleString() ?? "—"}
            previousValue={platformMetrics?.risksMapped?.previous}
            change={platformMetrics?.risksMapped?.change}
            changePercent={platformMetrics?.risksMapped?.changePercent}
            trend={platformMetrics?.risksMapped?.trend}
            sparklineData={platformMetrics?.risksMapped?.sparkline}
            icon={<Shield className="w-5 h-5" />}
            variant="warning"
          />
          <EnhancedStatCard
            title="Success Rate"
            value={
              platformMetrics?.successRate?.current != null
                ? `${platformMetrics.successRate.current}%`
                : "—"
            }
            change={platformMetrics?.successRate?.change}
            changePercent={platformMetrics?.successRate?.changePercent}
            trend={platformMetrics?.successRate?.trend}
            sparklineData={platformMetrics?.successRate?.sparkline}
            icon={<CheckCircle className="w-5 h-5" />}
            variant="success"
          />
          <EnhancedStatCard
            title="24h Activity"
            value={platformMetrics?.activity24h?.current ?? "—"}
            change={platformMetrics?.activity24h?.change}
            changePercent={platformMetrics?.activity24h?.changePercent}
            trend={platformMetrics?.activity24h?.trend}
            sparklineData={platformMetrics?.activity24h?.sparkline}
            subtitle={platformMetrics?.activity24h?.subtitle}
            icon={<Activity className="w-5 h-5" />}
          />
          <EnhancedStatCard
            title="Avg Processing"
            value={
              platformMetrics?.avgProcessingTime?.current != null
                ? `${platformMetrics.avgProcessingTime.current}s`
                : "—"
            }
            change={platformMetrics?.avgProcessingTime?.change}
            changePercent={platformMetrics?.avgProcessingTime?.changePercent}
            trend={platformMetrics?.avgProcessingTime?.trend}
            sparklineData={platformMetrics?.avgProcessingTime?.sparkline}
            subtitle={platformMetrics?.avgProcessingTime?.subtitle}
            icon={<Clock className="w-5 h-5" />}
          />
          <EnhancedStatCard
            title="Pending Queue"
            value={platformMetrics?.pendingQueue?.current ?? "—"}
            change={platformMetrics?.pendingQueue?.change}
            changePercent={platformMetrics?.pendingQueue?.changePercent}
            trend={platformMetrics?.pendingQueue?.trend}
            sparklineData={platformMetrics?.pendingQueue?.sparkline}
            subtitle={platformMetrics?.pendingQueue?.subtitle}
            icon={<Zap className="w-5 h-5" />}
          />
        </div>
      </div>

      {/* SECTION 2: Risk Distribution Metrics */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
        <div className="min-h-0">
          <SeverityDistributionCard
            data={mockSeverityData}
            overallConfidence={sampleConfidence.average}
            showComparison={true}
          />
        </div>

        {/* Confidence Score Card */}
        <Card className="p-6 bg-card/50 backdrop-blur-sm border-border flex flex-col min-h-0">
          <div className="flex items-center gap-2 mb-4">
            <TrendingUp className="w-4 h-4 text-primary" />
            <h3 className="font-semibold text-foreground text-sm uppercase tracking-wider">Analysis Confidence</h3>
          </div>

          <div className="flex flex-col items-center justify-center py-4 flex-1 min-h-0">
            <div className="relative w-28 h-28">
              <svg className="w-full h-full transform -rotate-90">
                <circle
                  cx="56"
                  cy="56"
                  r="48"
                  stroke="hsl(var(--muted))"
                  strokeWidth="8"
                  fill="none"
                />
                <circle
                  cx="56"
                  cy="56"
                  r="48"
                  stroke="hsl(var(--primary))"
                  strokeWidth="8"
                  fill="none"
                  strokeLinecap="round"
                  strokeDasharray={`${((sampleConfidence.average || 0) / 100) * 302} 302`}
                  className="transition-all duration-1000"
                />
              </svg>
              <div className="absolute inset-0 flex items-center justify-center">
                <span className="text-2xl font-bold text-foreground">{sampleConfidence.average.toFixed(1)}%</span>
              </div>
            </div>
            <p className="text-xs text-muted-foreground mt-3 text-center">
              Average confidence in risk classification
            </p>
          </div>

          <div className="mt-auto pt-4 border-t border-border space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-muted-foreground">High (&gt;90%)</span>
              <span className="font-mono text-success">{sampleConfidence.high.toLocaleString()}</span>
            </div>
            <div className="flex items-center justify-between text-xs">
              <span className="text-muted-foreground">Medium (70-90%)</span>
              <span className="font-mono text-warning">{sampleConfidence.medium.toLocaleString()}</span>
            </div>
            <div className="flex items-center justify-between text-xs">
              <span className="text-muted-foreground">Low (&lt;70%)</span>
              <span className="font-mono text-critical">{sampleConfidence.low.toLocaleString()}</span>
            </div>
          </div>
        </Card>
      </div>

      {/* SECTION 3: Risk Database Taxonomy - 7 Domains */}
      <RiskDomainCard
        domains={riskDomains ?? {
          discrimination_toxicity: 0,
          privacy_security: 0,
          misinformation: 0,
          malicious_actors: 0,
          human_computer_interaction: 0,
          socioeconomic_environmental: 0,
          ai_system_safety: 0,
        }}
        onDomainClick={(domain) => setSelectedDomain(domain === selectedDomain ? null : domain)}
      />

      {/* SECTION 4: Top Risk Categories (Primary + Secondary) */}
      <ExpandableRiskCategoriesCard
        primaryCategories={primaryCategoryData}
        trendCategories={allTrendCategories}
        isLoading={false}
        onCategoryClick={() => {}}
      />

      {/* SECTION 5: Industry Tagging */}
      <SectorIndustryCard
        industries={industries ?? emptyIndustries}
        onIndustryClick={(name, sector) => setDeepDiveIndustry({ name, sector })}
      />

      {/* SECTION 6: Time Based Analysis */}
      <WeeklyHeatmap isLoading={false} />

      {/* Industry Deep Dive Panel */}
      {deepDiveIndustry && (
        <IndustryDeepDive
          isOpen={!!deepDiveIndustry}
          onClose={() => setDeepDiveIndustry(null)}
          industry={deepDiveIndustry.name}
          sector={deepDiveIndustry.sector}
        />
      )}
    </div>
  );
}
