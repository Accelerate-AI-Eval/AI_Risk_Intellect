import React, { useState, useEffect } from "react";
import {
  Shield,
  AlertTriangle,
  Eye,
  Download,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { StatCard } from "@/components/dashboard/StatCard";
import { SeverityIndicator } from "@/components/dashboard/SeverityIndicator";
import { TaxonomyBadge } from "@/components/dashboard/TaxonomyBadge";
import { RiskAnalysisModal } from "@/components/dashboard/RiskAnalysisModal";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAnalytics } from "@/hooks/useAnalytics";
import { cn } from "@/lib/utils";
import { useToast } from "@/hooks/use-toast";

export default function Risks() {
  const { toast } = useToast();
  const [selectedRisk, setSelectedRisk] = useState<any>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const {
    risks,
    summary,
    categories,
    risksLoading,
    summaryLoading,
    categoriesLoading,
    risksError,
    summaryError,
    categoriesError,
    risksTotal,
    risksHasMore,
    riskFilters,
    setRiskFilters,
    refreshRisks,
    refreshSummary,
    refreshCategories,
    getRiskDetails,
    nextRisksPage,
    prevRisksPage,
  } = useAnalytics();

  // Load all data on mount
  useEffect(() => {
    refreshSummary();
    refreshCategories();
  }, [refreshSummary, refreshCategories]);

  const handleViewRisk = async (riskId: number) => {
    try {
      const details = await getRiskDetails(riskId);
      setSelectedRisk(details);
      setModalOpen(true);
    } catch (err: any) {
      toast({
        title: "Error",
        description: err.message,
        variant: "destructive",
      });
    }
  };

  const handleExportAll = () => {
    const link = document.createElement("a");
    link.href = "http://localhost:8000/export/risks";
    link.download = "";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    toast({
      title: "Export Started",
      description: "Exporting all risks...",
    });
  };

  // Calculate pagination info
  const currentPage =
    Math.floor((riskFilters.offset || 0) / (riskFilters.limit || 50)) + 1;
  const totalPages = Math.ceil(risksTotal / (riskFilters.limit || 50));

  // Get unique values for filters
  const uniqueTaxonomies =
    categories?.primary_risks?.map((r) => r.primary_risk) || [];
  const uniqueSectors = [
    ...new Set(risks.map((r) => r.sector).filter(Boolean)),
  ];
  const uniqueTags = categories?.tags?.map((t) => t.tag) || [];

  // Calculate stats from severity analysis (mock data for now since endpoint doesn't exist)
  const criticalCount = 0;
  const highCount = 0;
  const totalSectors = uniqueSectors.length;

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Page Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Risks</h1>
          <p className="text-muted-foreground mt-1">
            AI risk extractions and analysis
          </p>
        </div>
        <div className="flex gap-2">
          <Button
            onClick={() => {
              refreshRisks();
              refreshSummary();
              refreshCategories();
            }}
            variant="outline"
            size="sm"
            disabled={
              risksLoading ||
              summaryLoading ||
              categoriesLoading
            }
          >
            <RefreshCw
              className={cn(
                "w-4 h-4 mr-2",
                (risksLoading ||
                  summaryLoading ||
                  categoriesLoading) &&
                  "animate-spin"
              )}
            />
            Refresh
          </Button>
          
          {/* Export All */}
          <Button 
            variant="outline" 
            size="sm"
            onClick={handleExportAll}
          >
            <Download className="w-4 h-4 mr-2" />
            Export
          </Button>
        </div>
      </div>

      {/* Error Messages */}
      {(risksError || summaryError || categoriesError) && (
        <Card className="p-4 bg-destructive/10 border-destructive/20">
          <p className="text-destructive text-sm">
            {risksError || summaryError || categoriesError}
          </p>
        </Card>
      )}

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Risks"
          value={
            summaryLoading ? "..." : (summary?.totals.risks || 0).toString()
          }
          icon={<Shield className="w-6 h-6" />}
          variant="primary"
        />
        <StatCard
          title="Technical Risks"
          value={categoriesLoading ? "..." : (categories?.primary_risks?.find(r => r.primary_risk === "Technical Risks")?.count || 0).toString()}
          icon={<AlertTriangle className="w-6 h-6" />}
          variant="warning"
        />
        <StatCard
          title="Operational Risks"
          value={categoriesLoading ? "..." : (categories?.primary_risks?.find(r => r.primary_risk === "Operational Risks")?.count || 0).toString()}
          icon={<AlertTriangle className="w-6 h-6" />}
          variant="critical"
        />
        <StatCard
          title="Business Risks"
          value={categoriesLoading ? "..." : (categories?.primary_risks?.find(r => r.primary_risk === "Business Risks")?.count || 0).toString()}
          icon={<Eye className="w-6 h-6" />}
        />
      </div>

      {/* Filters */}
      <Card className="p-4 bg-card/50 backdrop-blur-sm border-border">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground uppercase tracking-wider">
              Primary Risk:
            </span>
            <Select
              value={riskFilters.primary_risk || "all"}
              onValueChange={(value) =>
                setRiskFilters({
                  primary_risk: value === "all" ? undefined : value,
                })
              }
            >
              <SelectTrigger className="w-48 bg-background/50 border-border">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All</SelectItem>
                {uniqueTaxonomies.map((taxonomy) => (
                  <SelectItem key={taxonomy} value={taxonomy}>
                    {taxonomy}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground uppercase tracking-wider">
              Tag:
            </span>
            <Select
              value={riskFilters.tag || "all"}
              onValueChange={(value) =>
                setRiskFilters({ tag: value === "all" ? undefined : value })
              }
            >
              <SelectTrigger className="w-40 bg-background/50 border-border">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All</SelectItem>
                {uniqueTags.slice(0, 20).map((tag) => (
                  <SelectItem key={tag} value={tag}>
                    {tag}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground uppercase tracking-wider">
              Order:
            </span>
            <Select
              value={riskFilters.order || "desc"}
              onValueChange={(value: "asc" | "desc") =>
                setRiskFilters({ order: value })
              }
            >
              <SelectTrigger className="w-32 bg-background/50 border-border">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="desc">Newest</SelectItem>
                <SelectItem value="asc">Oldest</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="flex-1" />

          <div className="text-sm text-muted-foreground">
            {risksTotal > 0 && (
              <>
                Showing {risks.length} of {risksTotal} risks
              </>
            )}
          </div>

          <Button
            variant="outline"
            size="sm"
            className="border-border hover:bg-primary/10 hover:text-primary hover:border-primary/30"
            onClick={() =>
              setRiskFilters({
                primary_risk: undefined,
                tag: undefined,
              })
            }
          >
            <RefreshCw className="w-4 h-4 mr-2" />
            Clear Filters
          </Button>
        </div>
      </Card>

      {/* Risks Table */}
      <Card className="overflow-hidden bg-card/50 backdrop-blur-sm border-border">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="bg-muted/30">
              <tr className="border-b border-border">
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
                  Risk ID
                </th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
                  Title
                </th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
                  Domain
                </th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
                  Primary Risk
                </th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
                  Secondary Risk
                </th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
                  Sector
                </th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
                  Industry
                </th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
                  Intent
                </th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">
                  Quality Score
                </th>
              </tr>
            </thead>
            <tbody>
              {risksLoading ? (
                <tr>
                  <td colSpan={9} className="text-center py-12">
                    <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2 text-muted-foreground" />
                    <p className="text-muted-foreground text-sm">
                      Loading risks...
                    </p>
                  </td>
                </tr>
              ) : risks.length === 0 ? (
                <tr>
                  <td colSpan={9} className="text-center py-12">
                    <Shield className="w-12 h-12 text-muted-foreground mx-auto mb-4" />
                    <p className="text-muted-foreground text-sm">
                      No risks match the selected filters
                    </p>
                  </td>
                </tr>
              ) : (
                risks.map((risk) => (
                  <tr
                    key={risk.risk_id}
                    className="border-b border-border/30 hover:bg-primary/5 transition-colors cursor-pointer"
                    onClick={() => handleViewRisk(risk.risk_id)}
                  >
                    <td className="py-3 px-4">
                      <span className="font-mono text-xs text-primary">
                        RISK-{risk.risk_id}
                      </span>
                    </td>
                    <td
                      className="py-3 px-4 text-xs text-foreground max-w-xs truncate"
                      title={risk.risk_title}
                    >
                      {risk.risk_title || "-"}
                    </td>
                    <td className="py-3 px-4">
                      <TaxonomyBadge label={risk.domains || "Unknown"} />
                    </td>
                    <td className="py-3 px-4 text-xs text-foreground">
                      {risk.primary_risk || "-"}
                    </td>
                    <td
                      className="py-3 px-4 text-xs text-foreground max-w-xs truncate"
                      title={risk.secondary_risks}
                    >
                      {risk.secondary_risks || "-"}
                    </td>
                    <td className="py-3 px-4">
                      <span className="inline-flex items-center px-2 py-1 rounded text-xs bg-blue-500/10 text-blue-400 border border-blue-500/20">
                        {risk.sector || "-"}
                      </span>
                    </td>
                    <td
                      className="py-3 px-4 text-xs text-foreground max-w-xs truncate"
                      title={risk.industry}
                    >
                      {risk.industry || "-"}
                    </td>
                    <td className="py-3 px-4">
                      <span className={cn(
                        "inline-flex items-center px-2 py-1 rounded text-xs",
                        risk.intent === "Malicious" && "bg-red-500/10 text-red-400 border border-red-500/20",
                        risk.intent === "Accidental" && "bg-yellow-500/10 text-yellow-400 border border-yellow-500/20",
                        risk.intent === "Systemic" && "bg-purple-500/10 text-purple-400 border border-purple-500/20",
                        risk.intent === "Unknown" && "bg-gray-500/10 text-gray-400 border border-gray-500/20"
                      )}>
                        {risk.intent || "Unknown"}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      {risk.total_accuracy_score ? (
                        <div className="flex items-center gap-2">
                          <span className={cn(
                            "text-sm font-semibold",
                            risk.total_accuracy_score >= 90 && "text-green-400",
                            risk.total_accuracy_score >= 70 && risk.total_accuracy_score < 90 && "text-yellow-400",
                            risk.total_accuracy_score < 70 && "text-red-400"
                          )}>
                            {risk.total_accuracy_score}
                          </span>
                          {risk.model_confidence_level && (
                            <Sparkles className={cn(
                              "w-3 h-3",
                              risk.model_confidence_level === "high" && "text-green-400",
                              risk.model_confidence_level === "medium" && "text-yellow-400",
                              risk.model_confidence_level === "low" && "text-red-400"
                            )} />
                          )}
                        </div>
                      ) : (
                        <span className="text-xs text-muted-foreground">N/A</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Risk Analysis Modal */}
      <RiskAnalysisModal
        open={modalOpen}
        onOpenChange={setModalOpen}
        risk={selectedRisk}
      />

      {/* Pagination */}
      {totalPages > 1 && (
        <Card className="p-4 bg-card/50 backdrop-blur-sm border-border">
          <div className="flex items-center justify-between">
            <div className="text-sm text-muted-foreground">
              Page {currentPage} of {totalPages}
            </div>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={prevRisksPage}
                disabled={currentPage === 1}
              >
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={nextRisksPage}
                disabled={!risksHasMore}
              >
                Next
              </Button>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
