import { useState, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import {
  Play,
  Square,
  RefreshCw,
  Upload,
  Download,
  AlertTriangle,
  CheckCircle,
  Loader2,
  Link,
  Database,
  Cpu,
  Search,
  Trash2,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { toast } from "sonner";

// ─── Types ────────────────────────────────────────────────────────────────────

interface ServiceStatus {
  running: boolean;
  method?: string;
}

// ─── Section header ───────────────────────────────────────────────────────────

function SectionHeader({ icon: Icon, title, description }: { icon: React.ElementType; title: string; description: string }) {
  return (
    <div className="flex items-start gap-3 mb-4">
      <div className="w-9 h-9 rounded-lg bg-primary/10 flex items-center justify-center flex-shrink-0">
        <Icon className="w-5 h-5 text-primary" />
      </div>
      <div>
        <h2 className="text-sm font-semibold text-foreground uppercase tracking-wider">{title}</h2>
        <p className="text-xs text-muted-foreground mt-0.5">{description}</p>
      </div>
    </div>
  );
}

// ─── Service control row ──────────────────────────────────────────────────────

function ServiceControl({
  label,
  statusEndpoint,
  startEndpoint,
  stopEndpoint,
}: {
  label: string;
  statusEndpoint: string;
  startEndpoint: string;
  stopEndpoint: string;
}) {
  const queryClient = useQueryClient();
  const queryKey = ["serviceStatus", statusEndpoint];

  const { data: status, isLoading: statusLoading } = useQuery<ServiceStatus>({
    queryKey,
    queryFn: async () => {
      const { data } = await api.get(statusEndpoint);
      return data;
    },
    refetchInterval: 5000,
    retry: false,
  });

  const startMutation = useMutation({
    mutationFn: () => api.post(startEndpoint),
    onSuccess: (res) => {
      const s = res.data?.status ?? "";
      if (s === "already-running") {
        toast.info(`${label} is already running`);
      } else {
        toast.success(`${label} started`);
      }
      queryClient.invalidateQueries({ queryKey });
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(`Failed to start ${label}`, { description: detail });
    },
  });

  const stopMutation = useMutation({
    mutationFn: () => api.post(stopEndpoint),
    onSuccess: () => {
      toast.success(`${label} stopped`);
      queryClient.invalidateQueries({ queryKey });
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(`Failed to stop ${label}`, { description: detail });
    },
  });

  const isRunning = status?.running ?? false;
  const isPending = startMutation.isPending || stopMutation.isPending;

  return (
    <div className="flex items-center justify-between py-3 border-b border-border last:border-0">
      <div className="flex items-center gap-3">
        <div className={`w-2 h-2 rounded-full flex-shrink-0 ${statusLoading ? "bg-muted animate-pulse" : isRunning ? "bg-green-500" : "bg-muted-foreground"}`} />
        <span className="text-sm font-medium text-foreground">{label}</span>
        {!statusLoading && (
          <span className={`text-xs px-2 py-0.5 rounded-full ${isRunning ? "bg-green-500/10 text-green-600" : "bg-muted text-muted-foreground"}`}>
            {isRunning ? "Running" : "Stopped"}
          </span>
        )}
      </div>
      <div className="flex items-center gap-2">
        <Button
          size="sm"
          variant="outline"
          className="gap-1.5 h-8"
          onClick={() => startMutation.mutate()}
          disabled={isPending || isRunning}
        >
          {startMutation.isPending ? <Loader2 className="w-3 h-3 animate-spin" /> : <Play className="w-3 h-3" />}
          Start
        </Button>
        <Button
          size="sm"
          variant="outline"
          className="gap-1.5 h-8"
          onClick={() => stopMutation.mutate()}
          disabled={isPending || !isRunning}
        >
          {stopMutation.isPending ? <Loader2 className="w-3 h-3 animate-spin" /> : <Square className="w-3 h-3" />}
          Stop
        </Button>
      </div>
    </div>
  );
}

// ─── Main Admin page ──────────────────────────────────────────────────────────

export default function Admin() {
  // URL Enqueue state
  const [enqueueUrl, setEnqueueUrl] = useState("");
  const [isEnqueueing, setIsEnqueueing] = useState(false);

  // AIID Import state
  const [isDryRun, setIsDryRun] = useState(false);
  const [isImporting, setIsImporting] = useState(false);
  const incidentsRef = useRef<HTMLInputElement>(null);
  const reportsRef = useRef<HTMLInputElement>(null);

  // DB Reset confirmation
  const [resetConfirm, setResetConfirm] = useState("");
  const [isResetting, setIsResetting] = useState(false);

  // DB Backup Restore state
  const backupRef = useRef<HTMLInputElement>(null);
  const [isRestoring, setIsRestoring] = useState(false);

  // ── URL Enqueue ────────────────────────────────────────────────────────────

  async function handleEnqueue(e: React.FormEvent) {
    e.preventDefault();
    if (!enqueueUrl.trim()) return;
    setIsEnqueueing(true);
    try {
      const formData = new FormData();
      formData.append("url", enqueueUrl.trim());
      const { data } = await axios.post(`${api.defaults.baseURL}/jobs/enqueue`, formData, {
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
      });
      if (data.note === "already queued") {
        toast.info("URL already in queue", { description: `Job #${data.job_id} (${data.status})` });
      } else {
        toast.success("URL enqueued", { description: `Job #${data.job_id} created` });
      }
      setEnqueueUrl("");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error("Failed to enqueue URL", { description: detail });
    } finally {
      setIsEnqueueing(false);
    }
  }

  // ── AIID Import ────────────────────────────────────────────────────────────

  async function handleAIIDImport(e: React.FormEvent) {
    e.preventDefault();
    const incidents = incidentsRef.current?.files?.[0];
    const reports = reportsRef.current?.files?.[0];
    if (!incidents || !reports) {
      toast.error("Both incidents.csv and reports.csv are required");
      return;
    }
    setIsImporting(true);
    try {
      const formData = new FormData();
      formData.append("incidents_file", incidents);
      formData.append("reports_file", reports);
      formData.append("dry_run", String(isDryRun));
      formData.append("use_llm", "false");
      const { data } = await api.post("/import/aiid", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      toast.success(isDryRun ? "Dry run complete" : "AIID import complete", {
        description: `Imported ${data.imported ?? "?"} incidents`,
      });
      if (incidentsRef.current) incidentsRef.current.value = "";
      if (reportsRef.current) reportsRef.current.value = "";
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error("AIID import failed", { description: detail });
    } finally {
      setIsImporting(false);
    }
  }

  // ── Export Risks ───────────────────────────────────────────────────────────

  function handleExport() {
    window.open(`${api.defaults.baseURL}/export/risks`, "_blank");
  }

  // ── DB Restore ─────────────────────────────────────────────────────────────

  async function handleRestore(e: React.FormEvent) {
    e.preventDefault();
    const file = backupRef.current?.files?.[0];
    if (!file) {
      toast.error("Please select a backup file");
      return;
    }
    setIsRestoring(true);
    try {
      const formData = new FormData();
      formData.append("backup_file", file);
      await api.post("/db/restore", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      toast.success("Database restored successfully");
      if (backupRef.current) backupRef.current.value = "";
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error("Restore failed", { description: detail ?? "Check the backup file format (.db, .sqlite, .zip, .gz)" });
    } finally {
      setIsRestoring(false);
    }
  }

  // ── DB Reset ───────────────────────────────────────────────────────────────

  async function handleReset(e: React.FormEvent) {
    e.preventDefault();
    if (resetConfirm !== "RESET") {
      toast.error('Type "RESET" to confirm database reset');
      return;
    }
    setIsResetting(true);
    try {
      const formData = new FormData();
      formData.append("confirm", "RESET");
      await axios.post(`${api.defaults.baseURL}/db/reset`, formData, {
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
      });
      toast.success("Database reset complete");
      setResetConfirm("");
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error("Reset failed", { description: detail });
    } finally {
      setIsResetting(false);
    }
  }

  // ── Render ─────────────────────────────────────────────────────────────────

  return (
    <div className="space-y-8 animate-fade-in">
      {/* Page Header */}
      <div>
        <h1 className="text-2xl font-bold text-foreground">Admin</h1>
        <p className="text-muted-foreground mt-1">System controls, ingestion, and data management</p>
      </div>

      {/* ── System Services ─────────────────────────────────────────────────── */}
      <Card className="p-6">
        <SectionHeader
          icon={Cpu}
          title="System Services"
          description="Start and stop background processing services"
        />
        <div>
          <ServiceControl
            label="Worker Service"
            statusEndpoint="/admin/worker/status"
            startEndpoint="/admin/worker/start"
            stopEndpoint="/admin/worker/stop"
          />
          <ServiceControl
            label="Discovery Service"
            statusEndpoint="/admin/discovery/status"
            startEndpoint="/admin/discovery/start"
            stopEndpoint="/admin/discovery/stop"
          />
        </div>
      </Card>

      {/* ── Content Ingestion ───────────────────────────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* URL Enqueue */}
        <Card className="p-6">
          <SectionHeader
            icon={Link}
            title="URL Ingestion"
            description="Manually queue a URL for risk extraction"
          />
          <form onSubmit={handleEnqueue} className="flex gap-2">
            <Input
              type="url"
              placeholder="https://example.com/article"
              value={enqueueUrl}
              onChange={(e) => setEnqueueUrl(e.target.value)}
              className="flex-1"
              required
            />
            <Button type="submit" disabled={isEnqueueing} className="gap-2 flex-shrink-0">
              {isEnqueueing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
              Enqueue
            </Button>
          </form>
        </Card>

        {/* AIID Import */}
        <Card className="p-6">
          <SectionHeader
            icon={Upload}
            title="AIID Import"
            description="Import AI Incident Database CSV files"
          />
          <form onSubmit={handleAIIDImport} className="space-y-3">
            <div>
              <label className="text-xs text-muted-foreground mb-1 block">incidents.csv</label>
              <Input ref={incidentsRef} type="file" accept=".csv" />
            </div>
            <div>
              <label className="text-xs text-muted-foreground mb-1 block">reports.csv</label>
              <Input ref={reportsRef} type="file" accept=".csv" />
            </div>
            <div className="flex items-center justify-between">
              <label className="flex items-center gap-2 text-sm text-muted-foreground cursor-pointer">
                <input
                  type="checkbox"
                  checked={isDryRun}
                  onChange={(e) => setIsDryRun(e.target.checked)}
                  className="rounded"
                />
                Dry run (preview only)
              </label>
              <Button type="submit" disabled={isImporting} size="sm" className="gap-2">
                {isImporting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
                Import
              </Button>
            </div>
          </form>
        </Card>
      </div>

      {/* ── Data Management ─────────────────────────────────────────────────── */}
      <Card className="p-6">
        <SectionHeader
          icon={Database}
          title="Data Management"
          description="Export, backup, restore, or reset the database"
        />

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {/* Export */}
          <div className="space-y-3">
            <h3 className="text-xs font-semibold text-foreground uppercase tracking-wider flex items-center gap-2">
              <Download className="w-3.5 h-3.5" />
              Export Risks
            </h3>
            <p className="text-xs text-muted-foreground">Download all risks as an Excel spreadsheet with Risks, Articles, and Tags sheets.</p>
            <Button variant="outline" onClick={handleExport} className="gap-2 w-full">
              <Download className="w-4 h-4" />
              Export to Excel
            </Button>
          </div>

          {/* Restore */}
          <div className="space-y-3">
            <h3 className="text-xs font-semibold text-foreground uppercase tracking-wider flex items-center gap-2">
              <RefreshCw className="w-3.5 h-3.5" />
              Restore Backup
            </h3>
            <form onSubmit={handleRestore} className="space-y-2">
              <Input ref={backupRef} type="file" accept=".db,.sqlite,.zip,.gz" className="text-xs" />
              <Button type="submit" variant="outline" disabled={isRestoring} className="gap-2 w-full">
                {isRestoring ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
                Restore
              </Button>
            </form>
          </div>

          {/* Reset */}
          <div className="space-y-3">
            <h3 className="text-xs font-semibold text-foreground uppercase tracking-wider flex items-center gap-2 text-destructive">
              <Trash2 className="w-3.5 h-3.5" />
              Reset Database
            </h3>
            <p className="text-xs text-muted-foreground">Permanently deletes all articles, risks, and jobs. This cannot be undone.</p>
            <form onSubmit={handleReset} className="space-y-2">
              <Input
                placeholder='Type "RESET" to confirm'
                value={resetConfirm}
                onChange={(e) => setResetConfirm(e.target.value)}
                className="border-destructive/50 text-xs"
              />
              <Button
                type="submit"
                variant="destructive"
                disabled={isResetting || resetConfirm !== "RESET"}
                className="gap-2 w-full"
              >
                {isResetting ? <Loader2 className="w-4 h-4 animate-spin" /> : <AlertTriangle className="w-4 h-4" />}
                Reset Database
              </Button>
            </form>
          </div>
        </div>
      </Card>
    </div>
  );
}
