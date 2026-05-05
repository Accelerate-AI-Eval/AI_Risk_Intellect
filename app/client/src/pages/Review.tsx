import React, { useState, useEffect, useCallback } from "react";
import {
  CheckCircle,
  XCircle,
  PenLine,
  ChevronDown,
  ChevronUp,
  RefreshCw,
  ClipboardCheck,
  AlertTriangle,
  Layers,
  Star,
  Archive,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";
import {
  fetchPendingReviews,
  fetchPendingCount,
  submitVerdict,
  fetchSamples,
  promoteSample,
  retireSample,
  fetchPromptVersions,
  activatePromptVersion,
  type PendingRisk,
  type FeedbackSample,
  type PromptVersion,
  type VerdictPayload,
} from "@/lib/api";

// ─── Score badge ──────────────────────────────────────────────────────────────

function ScoreBadge({ score }: { score: number | null }) {
  if (score === null) return <Badge variant="outline">No score</Badge>;
  const color =
    score >= 70 ? "bg-green-500/20 text-green-400 border-green-500/30" :
    score >= 50 ? "bg-yellow-500/20 text-yellow-400 border-yellow-500/30" :
                  "bg-red-500/20 text-red-400 border-red-500/30";
  return (
    <span className={cn("text-xs font-mono px-2 py-0.5 rounded border", color)}>
      {score.toFixed(0)}/100
    </span>
  );
}

function ConfidenceBadge({ level }: { level: string | null }) {
  if (!level) return null;
  const color =
    level === "high"   ? "bg-green-500/20 text-green-400" :
    level === "medium" ? "bg-yellow-500/20 text-yellow-400" :
                         "bg-red-500/20 text-red-400";
  return (
    <span className={cn("text-xs px-2 py-0.5 rounded capitalize", color)}>
      {level}
    </span>
  );
}

function TierBadge({ tier }: { tier: string }) {
  const color =
    tier === "gold"   ? "bg-yellow-500/20 text-yellow-400 border-yellow-500/30" :
    tier === "silver" ? "bg-slate-400/20 text-slate-300 border-slate-400/30" :
                        "bg-orange-800/20 text-orange-400 border-orange-500/30";
  return (
    <span className={cn("text-xs px-2 py-0.5 rounded border capitalize", color)}>
      {tier}
    </span>
  );
}

// ─── Correction form ──────────────────────────────────────────────────────────

interface CorrectionFormProps {
  risk: PendingRisk;
  onSubmit: (payload: VerdictPayload) => void;
  onCancel: () => void;
  submitting: boolean;
}

function CorrectionForm({ risk, onSubmit, onCancel, submitting }: CorrectionFormProps) {
  const [title,       setTitle]       = useState(risk.risk_title       ?? "");
  const [primaryRisk, setPrimaryRisk] = useState(risk.primary_risk     ?? "");
  const [domains,     setDomains]     = useState(risk.domains           ?? "");
  const [description, setDescription] = useState(risk.description      ?? "");
  const [corrType,    setCorrType]    = useState("misclassification");
  const [notes,       setNotes]       = useState("");

  const handleSubmit = () => {
    onSubmit({
      verdict: "corrected",
      reviewer_role: "qa",
      corrected_risk_title:    title     !== risk.risk_title    ? title     : undefined,
      corrected_primary_risk:  primaryRisk !== risk.primary_risk ? primaryRisk : undefined,
      corrected_domains:       domains   !== risk.domains       ? domains.split(",").map(s => s.trim()) : undefined,
      corrected_description:   description !== risk.description ? description : undefined,
      correction_type: corrType,
      notes,
    });
  };

  const field = "w-full bg-background border border-border rounded px-3 py-2 text-sm text-foreground placeholder-muted-foreground focus:outline-none focus:border-primary";

  return (
    <div className="mt-4 space-y-3 border-t border-border pt-4">
      <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
        Corrections
      </p>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="text-xs text-muted-foreground mb-1 block">Risk Title</label>
          <input className={field} value={title} onChange={e => setTitle(e.target.value)} />
        </div>
        <div>
          <label className="text-xs text-muted-foreground mb-1 block">Primary Risk</label>
          <input className={field} value={primaryRisk} onChange={e => setPrimaryRisk(e.target.value)} />
        </div>
      </div>

      <div>
        <label className="text-xs text-muted-foreground mb-1 block">Domains (comma-separated)</label>
        <input className={field} value={domains} onChange={e => setDomains(e.target.value)} />
      </div>

      <div>
        <label className="text-xs text-muted-foreground mb-1 block">Description</label>
        <textarea className={cn(field, "resize-none h-24")} value={description} onChange={e => setDescription(e.target.value)} />
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="text-xs text-muted-foreground mb-1 block">Correction Type</label>
          <select className={field} value={corrType} onChange={e => setCorrType(e.target.value)}>
            <option value="misclassification">Misclassification</option>
            <option value="hallucination">Hallucination</option>
            <option value="incomplete">Incomplete</option>
            <option value="other">Other</option>
          </select>
        </div>
        <div>
          <label className="text-xs text-muted-foreground mb-1 block">Notes</label>
          <input className={field} value={notes} onChange={e => setNotes(e.target.value)} placeholder="Optional reviewer notes" />
        </div>
      </div>

      <div className="flex gap-2 pt-1">
        <Button size="sm" onClick={handleSubmit} disabled={submitting}
          className="bg-blue-600 hover:bg-blue-700 text-white">
          <PenLine className="w-3.5 h-3.5 mr-1.5" />
          Submit Correction
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel} disabled={submitting}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

// ─── Risk card ────────────────────────────────────────────────────────────────

interface RiskCardProps {
  risk: PendingRisk;
  onVerdictSubmitted: () => void;
}

function RiskCard({ risk, onVerdictSubmitted }: RiskCardProps) {
  const { toast } = useToast();
  const [expanded,    setExpanded]    = useState(false);
  const [correcting,  setCorrecting]  = useState(false);
  const [submitting,  setSubmitting]  = useState(false);

  const handleVerdict = async (payload: VerdictPayload) => {
    setSubmitting(true);
    try {
      await submitVerdict(risk.risk_id, payload);
      toast({ title: `Risk ${payload.verdict}`, description: `#${risk.risk_id} — ${risk.risk_title}` });
      onVerdictSubmitted();
    } catch {
      toast({ title: "Error", description: "Failed to submit verdict", variant: "destructive" });
    } finally {
      setSubmitting(false);
      setCorrecting(false);
    }
  };

  const selfAssessment = (risk.justification as any)?.self_assessment ?? null;

  return (
    <Card className="bg-card border-border p-4">
      {/* Header row */}
      <div className="flex items-start justify-between gap-4">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap mb-1">
            <span className="text-xs text-muted-foreground font-mono">#{risk.risk_id}</span>
            <ScoreBadge score={risk.total_accuracy_score} />
            <ConfidenceBadge level={risk.model_confidence_level} />
          </div>
          <h3 className="font-semibold text-foreground text-sm leading-snug">
            {risk.risk_title ?? "Untitled Risk"}
          </h3>
          <p className="text-xs text-muted-foreground mt-0.5">
            {risk.primary_risk && <span className="mr-2">{risk.primary_risk}</span>}
            {risk.domains && <span className="opacity-70">{risk.domains}</span>}
          </p>
        </div>

        {/* Action buttons */}
        <div className="flex items-center gap-1.5 flex-shrink-0">
          <Button
            size="sm"
            disabled={submitting || correcting}
            className="bg-green-600 hover:bg-green-700 text-white h-8 px-3 text-xs"
            onClick={() => handleVerdict({ verdict: "approved", reviewer_role: "qa" })}
          >
            <CheckCircle className="w-3.5 h-3.5 mr-1" /> Approve
          </Button>
          <Button
            size="sm"
            disabled={submitting || correcting}
            className="bg-blue-600 hover:bg-blue-700 text-white h-8 px-3 text-xs"
            onClick={() => { setCorrecting(true); setExpanded(true); }}
          >
            <PenLine className="w-3.5 h-3.5 mr-1" /> Correct
          </Button>
          <Button
            size="sm"
            disabled={submitting || correcting}
            className="bg-red-600/80 hover:bg-red-700 text-white h-8 px-3 text-xs"
            onClick={() => handleVerdict({ verdict: "rejected", reviewer_role: "qa" })}
          >
            <XCircle className="w-3.5 h-3.5 mr-1" /> Reject
          </Button>
          <Button
            size="icon"
            variant="ghost"
            className="h-8 w-8 text-muted-foreground"
            onClick={() => setExpanded(e => !e)}
          >
            {expanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
          </Button>
        </div>
      </div>

      {/* Expanded details */}
      {expanded && (
        <div className="mt-4 space-y-3 text-xs">
          {risk.description && (
            <div>
              <p className="text-muted-foreground font-semibold uppercase tracking-wider mb-1">Description</p>
              <p className="text-foreground/80 leading-relaxed">{risk.description}</p>
            </div>
          )}

          {/* Self-assessment breakdown */}
          {selfAssessment && (
            <div>
              <p className="text-muted-foreground font-semibold uppercase tracking-wider mb-1">LLM Self-Assessment</p>
              <div className="grid grid-cols-2 gap-x-6 gap-y-1 font-mono text-foreground/70">
                {Object.entries(selfAssessment).map(([k, v]) => (
                  <span key={k}><span className="text-muted-foreground">{k}:</span> {String(v)}</span>
                ))}
              </div>
            </div>
          )}

          {/* Analysis reasoning */}
          {risk.analysis_json && (
            <div>
              <p className="text-muted-foreground font-semibold uppercase tracking-wider mb-1">Analysis</p>
              <pre className="bg-muted/30 rounded p-2 text-foreground/70 whitespace-pre-wrap overflow-auto max-h-40 font-mono text-[11px]">
                {JSON.stringify(risk.analysis_json, null, 2)}
              </pre>
            </div>
          )}

          {/* Correction form */}
          {correcting && (
            <CorrectionForm
              risk={risk}
              onSubmit={handleVerdict}
              onCancel={() => setCorrecting(false)}
              submitting={submitting}
            />
          )}
        </div>
      )}
    </Card>
  );
}

// ─── Samples tab ──────────────────────────────────────────────────────────────

function SamplesTab() {
  const { toast } = useToast();
  const [samples, setSamples] = useState<FeedbackSample[]>([]);
  const [loading, setLoading] = useState(false);
  const [statusFilter, setStatusFilter] = useState("raw");

  const load = useCallback(async () => {
    setLoading(true);
    try { setSamples(await fetchSamples(statusFilter)); }
    catch { toast({ title: "Error loading samples", variant: "destructive" }); }
    finally { setLoading(false); }
  }, [statusFilter, toast]);

  useEffect(() => { load(); }, [load]);

  const handlePromote = async (id: number) => {
    try {
      await promoteSample(id);
      toast({ title: "Sample promoted to in_use" });
      load();
    } catch { toast({ title: "Error", variant: "destructive" }); }
  };

  const handleRetire = async (id: number) => {
    try {
      await retireSample(id);
      toast({ title: "Sample retired" });
      load();
    } catch { toast({ title: "Error", variant: "destructive" }); }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <select
          value={statusFilter}
          onChange={e => setStatusFilter(e.target.value)}
          className="bg-background border border-border rounded px-3 py-1.5 text-sm text-foreground"
        >
          <option value="">All</option>
          <option value="raw">Raw</option>
          <option value="in_use">In Use</option>
          <option value="retired">Retired</option>
        </select>
        <Button size="sm" variant="outline" onClick={load} disabled={loading}>
          <RefreshCw className={cn("w-3.5 h-3.5 mr-1.5", loading && "animate-spin")} />
          Refresh
        </Button>
        <span className="text-sm text-muted-foreground">{samples.length} samples</span>
      </div>

      {samples.length === 0 && !loading && (
        <p className="text-muted-foreground text-sm">No samples found.</p>
      )}

      {samples.map(s => (
        <Card key={s.id} className="bg-card border-border p-4">
          <div className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs font-mono text-muted-foreground">#{s.id}</span>
              <TierBadge tier={s.quality_tier} />
              <Badge variant="outline" className="text-xs">{s.sample_status}</Badge>
              {s.verdict && <Badge variant="outline" className="text-xs capitalize">{s.verdict}</Badge>}
              {s.correction_type && <Badge variant="outline" className="text-xs">{s.correction_type}</Badge>}
            </div>
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
              {s.source_domain && <span>{s.source_domain}</span>}
              {s.llm_score != null && <ScoreBadge score={s.llm_score} />}
              <span className="font-mono">{s.llm_model_name}</span>
            </div>
            <div className="flex gap-1.5 flex-shrink-0">
              {s.sample_status === "raw" && (
                <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => handlePromote(s.id)}>
                  <Star className="w-3 h-3 mr-1" /> Promote
                </Button>
              )}
              {s.sample_status !== "retired" && (
                <Button size="sm" variant="ghost" className="h-7 text-xs text-muted-foreground" onClick={() => handleRetire(s.id)}>
                  <Archive className="w-3 h-3 mr-1" /> Retire
                </Button>
              )}
            </div>
          </div>
        </Card>
      ))}
    </div>
  );
}

// ─── Prompt versions tab ──────────────────────────────────────────────────────

function PromptVersionsTab() {
  const { toast } = useToast();
  const [versions, setVersions] = useState<PromptVersion[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try { setVersions(await fetchPromptVersions()); }
    catch { toast({ title: "Error loading versions", variant: "destructive" }); }
    finally { setLoading(false); }
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const handleActivate = async (id: number, tag: string) => {
    try {
      await activatePromptVersion(id);
      toast({ title: `Activated ${tag}` });
      load();
    } catch { toast({ title: "Error", variant: "destructive" }); }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3">
        <Button size="sm" variant="outline" onClick={load} disabled={loading}>
          <RefreshCw className={cn("w-3.5 h-3.5 mr-1.5", loading && "animate-spin")} />
          Refresh
        </Button>
        <span className="text-sm text-muted-foreground">{versions.length} versions</span>
      </div>

      {versions.length === 0 && !loading && (
        <p className="text-muted-foreground text-sm">No prompt versions saved yet.</p>
      )}

      {versions.map(v => (
        <Card key={v.id} className={cn("bg-card border-border p-4", v.is_active && "border-primary/40")}>
          <div className="flex items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-sm text-foreground">{v.version_tag}</span>
                {v.is_active && (
                  <span className="text-xs bg-primary/20 text-primary border border-primary/30 px-2 py-0.5 rounded">
                    Active
                  </span>
                )}
              </div>
              {v.rationale && <p className="text-xs text-muted-foreground mt-0.5">{v.rationale}</p>}
              <p className="text-xs text-muted-foreground/60 mt-0.5 font-mono">{v.created_at}</p>
            </div>
            {!v.is_active && (
              <Button
                size="sm"
                variant="outline"
                className="h-7 text-xs flex-shrink-0"
                onClick={() => handleActivate(v.id, v.version_tag)}
              >
                Activate (rollback)
              </Button>
            )}
          </div>
        </Card>
      ))}
    </div>
  );
}

// ─── Main page ────────────────────────────────────────────────────────────────

type Tab = "queue" | "samples" | "versions";

export default function Review() {
  const { toast } = useToast();
  const [tab,           setTab]           = useState<Tab>("queue");
  const [risks,         setRisks]         = useState<PendingRisk[]>([]);
  const [pendingCount,  setPendingCount]  = useState<number>(0);
  const [loading,       setLoading]       = useState(false);
  const [queueError,    setQueueError]    = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setQueueError(null);
    try {
      const [items, countData] = await Promise.all([
        fetchPendingReviews(),
        fetchPendingCount(),
      ]);
      setRisks(items);
      setPendingCount(countData.pending_count);
    } catch (err: any) {
      const msg = err?.response?.data?.detail || err?.message || "Could not reach the backend";
      setQueueError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadQueue(); }, [loadQueue]);

  const tabBtn = (t: Tab, label: string, icon: React.ReactNode, count?: number) => (
    <button
      onClick={() => setTab(t)}
      className={cn(
        "flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-lg transition-colors",
        tab === t
          ? "bg-primary/10 text-primary border border-primary/20"
          : "text-muted-foreground hover:text-foreground hover:bg-muted/50"
      )}
    >
      {icon}
      {label}
      {count !== undefined && count > 0 && (
        <span className="ml-1 text-xs bg-red-500/80 text-white px-1.5 py-0.5 rounded-full leading-none">
          {count}
        </span>
      )}
    </button>
  );

  return (
    <div className="p-6 space-y-6">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-foreground flex items-center gap-2">
            <ClipboardCheck className="w-6 h-6 text-primary" />
            Human Review
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Verify LLM extractions, curate feedback samples, and manage prompt versions.
          </p>
        </div>
        {tab === "queue" && (
          <Button size="sm" variant="outline" onClick={loadQueue} disabled={loading}>
            <RefreshCw className={cn("w-3.5 h-3.5 mr-1.5", loading && "animate-spin")} />
            Refresh
          </Button>
        )}
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-2">
        {tabBtn("queue",    "Review Queue",    <AlertTriangle className="w-4 h-4" />, pendingCount)}
        {tabBtn("samples",  "Feedback Samples", <Layers className="w-4 h-4" />)}
        {tabBtn("versions", "Prompt Versions",  <Star className="w-4 h-4" />)}
      </div>

      {/* Queue tab */}
      {tab === "queue" && (
        <div className="space-y-3">
          {loading && (
            <p className="text-muted-foreground text-sm">Loading...</p>
          )}
          {!loading && queueError && (
            <Card className="bg-card border-red-500/30 border p-8 text-center">
              <XCircle className="w-10 h-10 text-red-500 mx-auto mb-3" />
              <p className="text-foreground font-medium">Failed to load review queue</p>
              <p className="text-muted-foreground text-sm mt-1">{queueError}</p>
              <Button size="sm" variant="outline" className="mt-4" onClick={loadQueue}>
                Retry
              </Button>
            </Card>
          )}
          {!loading && !queueError && risks.length === 0 && (
            <Card className="bg-card border-border p-8 text-center">
              <CheckCircle className="w-10 h-10 text-green-500 mx-auto mb-3" />
              <p className="text-foreground font-medium">Queue is clear</p>
              <p className="text-muted-foreground text-sm mt-1">
                All extractions are above the confidence threshold or have been reviewed.
              </p>
            </Card>
          )}
          {risks.map(r => (
            <RiskCard key={r.risk_id} risk={r} onVerdictSubmitted={loadQueue} />
          ))}
        </div>
      )}

      {tab === "samples"  && <SamplesTab />}
      {tab === "versions" && <PromptVersionsTab />}
    </div>
  );
}
