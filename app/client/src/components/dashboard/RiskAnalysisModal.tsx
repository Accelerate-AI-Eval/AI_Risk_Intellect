import React from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Progress } from "@/components/ui/progress";
import { TaxonomyBadge } from "./TaxonomyBadge";
import {
  Shield,
  Target,
  Eye,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  TrendingUp,
  FileText,
  Brain,
  BarChart3,
  Sparkles,
} from "lucide-react";
import { cn } from "@/lib/utils";

interface RiskAnalysisModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  risk: any; // Full risk details from API
}

export function RiskAnalysisModal({
  open,
  onOpenChange,
  risk,
}: RiskAnalysisModalProps) {
  if (!risk) return null;

  // Calculate confidence color
  const getConfidenceColor = (level: string) => {
    switch (level) {
      case "high":
        return "text-green-400 bg-green-500/10 border-green-500/20";
      case "medium":
        return "text-yellow-400 bg-yellow-500/10 border-yellow-500/20";
      case "low":
        return "text-red-400 bg-red-500/10 border-red-500/20";
      default:
        return "text-gray-400 bg-gray-500/10 border-gray-500/20";
    }
  };

  // Calculate score color
  const getScoreColor = (score: number, max: number) => {
    const percentage = (score / max) * 100;
    if (percentage >= 90) return "text-green-400";
    if (percentage >= 70) return "text-yellow-400";
    return "text-red-400";
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-6xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <div className="flex items-start justify-between gap-4">
            <div className="flex-1">
              <DialogTitle className="text-2xl mb-2">
                {risk.risk_title}
              </DialogTitle>
              <DialogDescription className="text-sm">
                <span className="font-mono text-primary">
                  RISK-{risk.risk_id}
                </span>
              </DialogDescription>
            </div>
            
            {/* Model Confidence Badge */}
            {risk.model_confidence_level && (
              <Badge
                className={cn(
                  "text-sm px-3 py-1",
                  getConfidenceColor(risk.model_confidence_level)
                )}
              >
                <Sparkles className="w-4 h-4 mr-1" />
                {risk.model_confidence_level.toUpperCase()} CONFIDENCE
              </Badge>
            )}
          </div>
        </DialogHeader>

        <Tabs defaultValue="overview" className="w-full">
          <TabsList className="grid w-full grid-cols-4">
            <TabsTrigger value="overview">Overview</TabsTrigger>
            <TabsTrigger value="analysis">
              <Brain className="w-4 h-4 mr-2" />
              Analysis
            </TabsTrigger>
            <TabsTrigger value="scores">
              <BarChart3 className="w-4 h-4 mr-2" />
              Scores
            </TabsTrigger>
            <TabsTrigger value="evidence">
              <FileText className="w-4 h-4 mr-2" />
              Evidence
            </TabsTrigger>
          </TabsList>

          {/* OVERVIEW TAB */}
          <TabsContent value="overview" className="space-y-4">
            {/* Article Source */}
            {risk.articles && risk.articles.length > 0 && (
              <Card className="p-4 bg-card/50">
                <h3 className="text-sm font-semibold mb-2 flex items-center gap-2">
                  <FileText className="w-4 h-4" />
                  Source Article{risk.articles.length > 1 ? 's' : ''}
                </h3>
                {risk.articles.map((article: any, idx: number) => (
                  <div key={idx} className="space-y-2 mb-4 last:mb-0">
                    <div>
                      <p className="text-xs text-muted-foreground mb-1">Title</p>
                      <p className="text-sm font-medium">{article.title}</p>
                    </div>
                    <div>
                      <p className="text-xs text-muted-foreground mb-1">URL</p>
                      <a
                        href={article.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-sm text-primary hover:underline break-all"
                      >
                        {article.url}
                      </a>
                    </div>
                    {article.created_at && (
                      <div>
                        <p className="text-xs text-muted-foreground mb-1">
                          Ingested
                        </p>
                        <p className="text-sm">
                          {new Date(article.created_at).toLocaleString()}
                        </p>
                      </div>
                    )}
                  </div>
                ))}
              </Card>
            )}

            {/* Classification */}
            <Card className="p-4 bg-card/50">
              <h3 className="text-sm font-semibold mb-3 flex items-center gap-2">
                <Target className="w-4 h-4" />
                Classification
              </h3>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <p className="text-xs text-muted-foreground mb-1">Domain</p>
                  <TaxonomyBadge label={risk.domains || "Unknown"} />
                </div>
                <div>
                  <p className="text-xs text-muted-foreground mb-1">
                    Primary Risk
                  </p>
                  <Badge variant="outline">{risk.primary_risk}</Badge>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground mb-1">
                    Secondary Risk
                  </p>
                  <Badge variant="outline">{risk.secondary_risks}</Badge>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground mb-1">Intent</p>
                  <Badge
                    className={cn(
                      risk.intent === "Malicious" &&
                        "bg-red-500/10 text-red-400 border-red-500/20",
                      risk.intent === "Accidental" &&
                        "bg-yellow-500/10 text-yellow-400 border-yellow-500/20",
                      risk.intent === "Systemic" &&
                        "bg-purple-500/10 text-purple-400 border-purple-500/20"
                    )}
                  >
                    {risk.intent}
                  </Badge>
                </div>
              </div>
            </Card>

            {/* Descriptions */}
            <Card className="p-4 bg-card/50">
              <h3 className="text-sm font-semibold mb-3">Description</h3>
              <p className="text-sm text-muted-foreground leading-relaxed">
                {risk.description}
              </p>
            </Card>

            <div className="grid grid-cols-2 gap-4">
              <Card className="p-4 bg-card/50">
                <h3 className="text-sm font-semibold mb-2 flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4" />
                  Attack Vector
                </h3>
                <p className="text-sm text-muted-foreground">
                  {risk.attack_vector}
                </p>
              </Card>

              <Card className="p-4 bg-card/50">
                <h3 className="text-sm font-semibold mb-2 flex items-center gap-2">
                  <Eye className="w-4 h-4" />
                  Observable Indicators
                </h3>
                <p className="text-sm text-muted-foreground">
                  {risk.observable_indicators}
                </p>
              </Card>
            </div>

            {/* Context */}
            <div className="grid grid-cols-3 gap-4">
              <Card className="p-4 bg-card/50">
                <p className="text-xs text-muted-foreground mb-1">Sector</p>
                <p className="text-sm font-medium">{risk.sector}</p>
              </Card>
              <Card className="p-4 bg-card/50">
                <p className="text-xs text-muted-foreground mb-1">Industry</p>
                <p className="text-sm font-medium">{risk.industry}</p>
              </Card>
              <Card className="p-4 bg-card/50">
                <p className="text-xs text-muted-foreground mb-1">Timing</p>
                <p className="text-sm font-medium">{risk.timing}</p>
              </Card>
            </div>
          </TabsContent>

          {/* ANALYSIS TAB */}
          <TabsContent value="analysis" className="space-y-4">
            {/* Risk-Specific Analysis */}
            {risk.analysis && (
              <Card className="p-4 bg-card/50">
                <h3 className="text-sm font-semibold mb-3 flex items-center gap-2">
                  <Brain className="w-4 h-4" />
                  Risk Analysis
                </h3>
                <div className="bg-muted/30 p-3 rounded text-xs font-mono whitespace-pre-wrap">
                  {typeof risk.analysis === 'string' 
                    ? risk.analysis 
                    : JSON.stringify(risk.analysis, null, 2)}
                </div>
              </Card>
            )}

            {/* Self-Evaluation Justification */}
            {risk.justification && (
              <Card className="p-4 bg-card/50">
                <h3 className="text-sm font-semibold mb-3 flex items-center gap-2">
                  <BarChart3 className="w-4 h-4" />
                  Model Self-Evaluation
                </h3>
                <div className="bg-muted/30 p-3 rounded text-xs font-mono whitespace-pre-wrap">
                  {typeof risk.justification === 'string' 
                    ? risk.justification 
                    : JSON.stringify(risk.justification, null, 2)}
                </div>
              </Card>
            )}

            {!risk.analysis && !risk.justification && (
              <Card className="p-8 text-center bg-card/50">
                <Brain className="w-12 h-12 text-muted-foreground mx-auto mb-4" />
                <p className="text-sm text-muted-foreground">
                  No analysis data available
                </p>
              </Card>
            )}
          </TabsContent>

          {/* SCORES TAB */}
          <TabsContent value="scores" className="space-y-4">
            {/* Overall Score */}
            <Card className="p-6 bg-gradient-to-br from-primary/10 to-primary/5 border-primary/20">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-semibold">Overall Accuracy Score</h3>
                <div className="text-right">
                  <div
                    className={cn(
                      "text-4xl font-bold",
                      getScoreColor(risk.total_accuracy_score || 0, 100)
                    )}
                  >
                    {risk.total_accuracy_score || 0}
                    <span className="text-xl text-muted-foreground">/100</span>
                  </div>
                  <p className="text-xs text-muted-foreground mt-1">
                    {risk.model_confidence_level?.toUpperCase() || "UNKNOWN"}{" "}
                    CONFIDENCE
                  </p>
                </div>
              </div>
              <Progress
                value={risk.total_accuracy_score || 0}
                className="h-2"
              />
            </Card>

            {/* Score Breakdown */}
            <div className="grid grid-cols-2 gap-4">
              {/* Context Clarity */}
              <Card className="p-4 bg-card/50">
                <div className="flex items-center justify-between mb-2">
                  <h4 className="text-sm font-semibold">Context Clarity</h4>
                  <span
                    className={cn(
                      "text-lg font-bold",
                      getScoreColor(risk.context_clarity_score || 0, 45)
                    )}
                  >
                    {risk.context_clarity_score || 0}/45
                  </span>
                </div>
                <Progress
                  value={((risk.context_clarity_score || 0) / 45) * 100}
                  className="h-1.5 mb-2"
                />
              </Card>

              {/* Keyword Matching */}
              <Card className="p-4 bg-card/50">
                <div className="flex items-center justify-between mb-2">
                  <h4 className="text-sm font-semibold">Keyword Matching</h4>
                  <span
                    className={cn(
                      "text-lg font-bold",
                      getScoreColor(risk.keyword_score || 0, 20)
                    )}
                  >
                    {risk.keyword_score || 0}/20
                  </span>
                </div>
                <Progress
                  value={((risk.keyword_score || 0) / 20) * 100}
                  className="h-1.5 mb-2"
                />
              </Card>

              {/* Tagging Accuracy */}
              <Card className="p-4 bg-card/50">
                <div className="flex items-center justify-between mb-2">
                  <h4 className="text-sm font-semibold">Tagging Accuracy</h4>
                  <span
                    className={cn(
                      "text-lg font-bold",
                      getScoreColor(risk.tagging_accuracy_score || 0, 20)
                    )}
                  >
                    {risk.tagging_accuracy_score || 0}/20
                  </span>
                </div>
                <Progress
                  value={((risk.tagging_accuracy_score || 0) / 20) * 100}
                  className="h-1.5 mb-2"
                />
              </Card>

              {/* Evidence Strength */}
              <Card className="p-4 bg-card/50">
                <div className="flex items-center justify-between mb-2">
                  <h4 className="text-sm font-semibold">Evidence Strength</h4>
                  <span
                    className={cn(
                      "text-lg font-bold",
                      getScoreColor(risk.evidence_strength_score || 0, 15)
                    )}
                  >
                    {risk.evidence_strength_score || 0}/15
                  </span>
                </div>
                <Progress
                  value={((risk.evidence_strength_score || 0) / 15) * 100}
                  className="h-1.5 mb-2"
                />
              </Card>
            </div>

            {/* Justification Details */}
            {risk.justification && (
              <Card className="p-4 bg-card/50">
                <h4 className="text-sm font-semibold mb-3">
                  Score Justification
                </h4>
                <div className="bg-muted/30 p-3 rounded text-xs font-mono whitespace-pre-wrap">
                  {typeof risk.justification === 'string' 
                    ? risk.justification 
                    : JSON.stringify(risk.justification, null, 2)}
                </div>
              </Card>
            )}
          </TabsContent>

          {/* EVIDENCE TAB */}
          <TabsContent value="evidence" className="space-y-4">
            {/* Evidence Snippet */}
            {risk.evidence?.snippet && (
              <Card className="p-4 bg-card/50">
                <h4 className="text-sm font-semibold mb-2">Evidence Snippet</h4>
                <div className="bg-muted/30 p-3 rounded text-xs font-mono">
                  "{risk.evidence.snippet}"
                </div>
              </Card>
            )}

            {/* Data Sources */}
            <Card className="p-4 bg-card/50">
              <h4 className="text-sm font-semibold mb-2">Evidence Sources</h4>
              <p className="text-sm text-muted-foreground">
                {risk.evidence_sources}
              </p>
            </Card>

            <Card className="p-4 bg-card/50">
              <h4 className="text-sm font-semibold mb-2">
                Data to Identify Risk
              </h4>
              <p className="text-sm text-muted-foreground">
                {risk.data_to_identify_risk}
              </p>
            </Card>
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  );
}
