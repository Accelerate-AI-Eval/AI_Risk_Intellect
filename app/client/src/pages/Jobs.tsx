import { useState } from "react";
import { ListTodo, CheckCircle, Clock, XCircle, SkipForward, Zap, Timer, Activity, RefreshCw, Plus, Upload } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { StatCard } from "@/components/dashboard/StatCard";
import { StatusBadge } from "@/components/dashboard/StatusBadge";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useJobs } from "@/hooks/useJobs";
import { useAIIDJobs } from "@/hooks/useAIIDJobs";
import { formatDistanceToNow } from "date-fns";
import { cn } from "@/lib/utils";
import { useToast } from "@/hooks/use-toast";
import { api } from "@/lib/api";

// Import form component
interface ImportFormProps {
  onImportSuccess: () => void;
}

function ImportForm({ onImportSuccess }: ImportFormProps) {
  const { toast } = useToast();
  const [importType, setImportType] = useState<string>("");
  const [incidentsFile, setIncidentsFile] = useState<File | null>(null);
  const [reportsFile, setReportsFile] = useState<File | null>(null);
  const [isImporting, setIsImporting] = useState(false);
  const [dryRun, setDryRun] = useState(false);
  const [useLlm, setUseLlm] = useState(false);

  const handleImportSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    
    if (!importType) {
      toast({
        title: "Error",
        description: "Please select an import type",
        variant: "destructive",
      });
      return;
    }

    if (importType === "aiid") {
      if (!incidentsFile || !reportsFile) {
        toast({
          title: "Error", 
          description: "Please select both incidents and reports files for AIID import",
          variant: "destructive",
        });
        return;
      }

      setIsImporting(true);
      
      try {
        const formData = new FormData();
        formData.append("incidents_file", incidentsFile);
        formData.append("reports_file", reportsFile);
        formData.append("dry_run", dryRun.toString());
        formData.append("use_llm", useLlm.toString());

        const response = await api.post("/import/aiid", formData, {
          headers: {
            "Content-Type": "multipart/form-data",
          },
        });

        toast({
          title: "Success",
          description: `AIID import completed successfully. ${response.data.jobs_created || 0} jobs created.`,
        });

        // Reset form
        setImportType("");
        setIncidentsFile(null);
        setReportsFile(null);
        setDryRun(false);
        setUseLlm(false);
        
        // Reset file inputs
        const fileInputs = document.querySelectorAll('input[type="file"]') as NodeListOf<HTMLInputElement>;
        fileInputs.forEach(input => input.value = "");

        onImportSuccess();
      } catch (err: any) {
        toast({
          title: "Import Failed",
          description: err.response?.data?.detail || err.message || "Failed to import AIID data",
          variant: "destructive",
        });
      } finally {
        setIsImporting(false);
      }
    }
  };

  const resetForm = () => {
    setImportType("");
    setIncidentsFile(null);
    setReportsFile(null);
    setDryRun(false);
    setUseLlm(false);
    
    // Reset file inputs
    const fileInputs = document.querySelectorAll('input[type="file"]') as NodeListOf<HTMLInputElement>;
    fileInputs.forEach(input => input.value = "");
  };

  return (
    <form onSubmit={handleImportSubmit} className="space-y-4">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Import Type Dropdown */}
        <div className="space-y-2">
          <Label htmlFor="import-type" className="text-sm font-medium text-foreground">
            Import Type
          </Label>
          <Select value={importType} onValueChange={setImportType}>
            <SelectTrigger className="bg-background/50 border-border">
              <SelectValue placeholder="Select import type..." />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="aiid">AIID (AI Incident Database)</SelectItem>
              {/* Future import types can be added here */}
              {/* <SelectItem value="agora">AGORA</SelectItem> */}
            </SelectContent>
          </Select>
        </div>

        {/* Options for AIID */}
        {importType === "aiid" && (
          <div className="space-y-2">
            <Label className="text-sm font-medium text-foreground">Options</Label>
            <div className="flex gap-4">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={dryRun}
                  onChange={(e) => setDryRun(e.target.checked)}
                  className="rounded border-border"
                />
                Dry Run
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={useLlm}
                  onChange={(e) => setUseLlm(e.target.checked)}
                  className="rounded border-border"
                />
                Use LLM
              </label>
            </div>
          </div>
        )}
      </div>

      {/* File Inputs for AIID */}
      {importType === "aiid" && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="space-y-2">
            <Label htmlFor="incidents-file" className="text-sm font-medium text-foreground">
              Incidents File (CSV)
            </Label>
            <Input
              id="incidents-file"
              type="file"
              accept=".csv"
              onChange={(e) => setIncidentsFile(e.target.files?.[0] || null)}
              className="bg-background/50 border-border file:bg-primary/10 file:text-primary file:border-0 file:rounded file:px-3 file:py-1"
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="reports-file" className="text-sm font-medium text-foreground">
              Reports File (CSV)
            </Label>
            <Input
              id="reports-file"
              type="file"
              accept=".csv"
              onChange={(e) => setReportsFile(e.target.files?.[0] || null)}
              className="bg-background/50 border-border file:bg-primary/10 file:text-primary file:border-0 file:rounded file:px-3 file:py-1"
            />
          </div>
        </div>
      )}

      {/* Action Buttons */}
      <div className="flex gap-2 pt-2">
        <Button
          type="submit"
          disabled={!importType || isImporting || (importType === "aiid" && (!incidentsFile || !reportsFile))}
          className="bg-primary hover:bg-primary/90"
        >
          {isImporting ? (
            <>
              <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
              Importing...
            </>
          ) : (
            <>
              <Upload className="w-4 h-4 mr-2" />
              Start Import
            </>
          )}
        </Button>

        <Button
          type="button"
          variant="outline"
          onClick={resetForm}
          disabled={isImporting}
          className="border-border hover:bg-primary/10"
        >
          Reset
        </Button>
      </div>
    </form>
  );
}

export default function Jobs() {
  const { toast } = useToast();
  const [activeTab, setActiveTab] = useState("regular");
  
  const {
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
  } = useJobs();

  const aiidJobs = useAIIDJobs();

  const jobsDone    = stats?.by_status.done    || 0;
  const jobsError   = stats?.by_status.error   || 0;
  const jobsSkipped = stats?.by_status.skipped || 0;
  const jobsCompleted = jobsDone + jobsError + jobsSkipped;
  const successRate = jobsCompleted > 0
    ? Math.round((jobsDone / jobsCompleted) * 100)
    : 0;
  
  const recentActivity = stats?.recent_activity?.completed_24h || 0;
  const avgProcessingTime = stats?.avg_processing_time_seconds || 0;

  // Calculate AIID success rate: done / (done + error + skipped)
  const aiidDone = aiidJobs.stats?.by_status.done || 0;
  const aiidError = aiidJobs.stats?.by_status.error || 0;
  const aiidSkipped = aiidJobs.stats?.by_status.skipped || 0;
  const aiidCompleted = aiidDone + aiidError + aiidSkipped;
  const aiidSuccessRate = aiidCompleted > 0 ? Math.round((aiidDone / aiidCompleted) * 100) : 0;
  
  const aiidRecentActivity = aiidJobs.stats?.recent_activity?.completed_24h || 0;
  const aiidAvgProcessingTime = aiidJobs.stats?.avg_processing_time_seconds || 0;


  const handleRetryJob = async (jobId: number) => {
    try {
      await retryJob(jobId);
      toast({
        title: "Success",
        description: "Job queued for retry",
      });
    } catch (err: any) {
      toast({
        title: "Error",
        description: err.message,
        variant: "destructive",
      });
    }
  };

  const handleDeleteJob = async (jobId: number) => {
    try {
      await deleteJob(jobId);
      toast({
        title: "Success",
        description: "Job deleted successfully",
      });
    } catch (err: any) {
      toast({
        title: "Error",
        description: err.message,
        variant: "destructive",
      });
    }
  };

  const handleRetryAIIDJob = async (jobId: number) => {
    try {
      await aiidJobs.retryJob(jobId);
      toast({
        title: "Success",
        description: "AIID job queued for retry",
      });
    } catch (err: any) {
      toast({
        title: "Error",
        description: err.message,
        variant: "destructive",
      });
    }
  };

  const handleDeleteAIIDJob = async (jobId: number) => {
    try {
      await aiidJobs.deleteJob(jobId);
      toast({
        title: "Success",
        description: "AIID job deleted successfully",
      });
    } catch (err: any) {
      toast({
        title: "Error",
        description: err.message,
        variant: "destructive",
      });
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Page Header */}
      <div className="flex justify-between items-start">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Jobs</h1>
          <p className="text-muted-foreground mt-1">Monitor and manage crawler jobs</p>
        </div>
        <Button 
          onClick={() => { 
            if (activeTab === "regular") {
              refresh(); 
              refreshStats(); 
            } else {
              aiidJobs.refresh();
              aiidJobs.refreshStats();
            }
          }} 
          variant="outline" 
          size="sm"
          disabled={activeTab === "regular" ? (loading || statsLoading) : (aiidJobs.loading || aiidJobs.statsLoading)}
        >
          <RefreshCw className={cn("w-4 h-4 mr-2", (activeTab === "regular" ? (loading || statsLoading) : (aiidJobs.loading || aiidJobs.statsLoading)) && "animate-spin")} />
          Refresh
        </Button>
      </div>

      <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
        <TabsList className="grid w-full max-w-md grid-cols-2">
          <TabsTrigger value="regular">Regular Jobs</TabsTrigger>
          <TabsTrigger value="aiid">AIID Jobs</TabsTrigger>
        </TabsList>

        <TabsContent value="regular" className="space-y-6 mt-6">

      {/* Error Messages */}
      {(error || statsError) && (
        <Card className="p-4 bg-destructive/10 border-destructive/20">
          <p className="text-destructive text-sm">
            {error || statsError}
          </p>
        </Card>
      )}

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Jobs"
          value={statsLoading ? "..." : (stats?.total || 0).toString()}
          icon={<ListTodo className="w-6 h-6" />}
          variant="primary"
        />
        <StatCard
          title="Success Rate"
          value={statsLoading ? "..." : `${successRate}%`}
          icon={<CheckCircle className="w-6 h-6" />}
          variant="success"
        />
        <StatCard
          title="Pending Queue"
          value={statsLoading ? "..." : (stats?.by_status.pending || 0).toString()}
          icon={<Clock className="w-6 h-6" />}
          variant="warning"
        />
        <StatCard
          title="Failed Jobs"
          value={statsLoading ? "..." : (stats?.by_status.error || 0).toString()}
          icon={<XCircle className="w-6 h-6" />}
          variant="critical"
        />
      </div>

      {/* Secondary Stats */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <StatCard
          title="Running Now"
          value={statsLoading ? "..." : (stats?.by_status.running || 0).toString()}
          icon={<Zap className="w-6 h-6" />}
        />
        <StatCard
          title="24h Completed"
          value={statsLoading ? "..." : recentActivity.toString()}
          icon={<Activity className="w-6 h-6" />}
        />
        <StatCard
          title="Avg Processing"
          value={statsLoading ? "..." : `${avgProcessingTime}s`}
          icon={<Timer className="w-6 h-6" />}
        />
        <StatCard
          title="Skipped"
          value={statsLoading ? "..." : (stats?.by_status.skipped || 0).toString()}
          icon={<SkipForward className="w-6 h-6" />}
        />
      </div>

      {/* Filters */}
      <Card className="p-4 bg-card/50 backdrop-blur-sm border-border">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground uppercase tracking-wider">Status:</span>
            <Select 
              value={filters.status || "all"} 
              onValueChange={(value) => setFilters({ status: value === "all" ? undefined : value })}
            >
              <SelectTrigger className="w-32 bg-background/50 border-border">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All</SelectItem>
                <SelectItem value="pending">Pending</SelectItem>
                <SelectItem value="running">Running</SelectItem>
                <SelectItem value="done">Done</SelectItem>
                <SelectItem value="error">Error</SelectItem>
                <SelectItem value="skipped">Skipped</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground uppercase tracking-wider">Type:</span>
            <Select 
              value={filters.kind || "all"} 
              onValueChange={(value) => setFilters({ kind: value === "all" ? undefined : value })}
            >
              <SelectTrigger className="w-32 bg-background/50 border-border">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All</SelectItem>
                <SelectItem value="ingest">Ingest</SelectItem>
                <SelectItem value="aiid">AIID</SelectItem>
                <SelectItem value="reextract">Reextract</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground uppercase tracking-wider">Source:</span>
            <Select 
              value={filters.source || "all"} 
              onValueChange={(value) => setFilters({ source: value === "all" ? undefined : value })}
            >
              <SelectTrigger className="w-36 bg-background/50 border-border">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All</SelectItem>
                <SelectItem value="manual">Manual</SelectItem>
                <SelectItem value="discovery">Discovery</SelectItem>
                <SelectItem value="auto-ingest">Auto-Ingest</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="flex-1" />

          <Button 
            variant="outline" 
            size="sm" 
            className="border-border hover:bg-primary/10 hover:text-primary hover:border-primary/30" 
            onClick={() => setFilters({ status: undefined, kind: undefined, source: undefined })}
          >
            Clear Filters
          </Button>
        </div>
      </Card>

      {/* Jobs Table */}
      <Card className="overflow-hidden bg-card/50 backdrop-blur-sm border-border">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="bg-muted/30">
              <tr className="border-b border-border">
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">ID</th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">URL</th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Status</th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Type</th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Source</th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Tries</th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Created</th>
                <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={8} className="text-center py-12">
                    <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2 text-muted-foreground" />
                    <p className="text-muted-foreground text-sm">Loading jobs...</p>
                  </td>
                </tr>
              ) : jobs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="text-center py-12">
                    <ListTodo className="w-12 h-12 text-muted-foreground mx-auto mb-4" />
                    <p className="text-muted-foreground text-sm">No jobs match the selected filters</p>
                  </td>
                </tr>
              ) : (
                jobs.map((job) => (
                  <tr key={job.id} className="border-b border-border/30 hover:bg-primary/5 transition-colors">
                    <td className="py-3 px-4">
                      <span className="font-mono text-xs text-primary">#{job.id}</span>
                    </td>
                    <td className="py-3 px-4">
                      <span className="text-xs text-foreground truncate block max-w-xs" title={job.url}>
                        {job.url}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge status={job.status} />
                    </td>
                    <td className="py-3 px-4">
                      <span className={cn(
                        "inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wide border",
                        job.kind === "ingest" && "bg-blue-500/15 text-blue-400 border-blue-500/30",
                        job.kind === "aiid" && "bg-purple-500/15 text-purple-400 border-purple-500/30",
                        job.kind === "reextract" && "bg-cyan-500/15 text-cyan-400 border-cyan-500/30"
                      )}>
                        {job.kind.toUpperCase()}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-xs text-muted-foreground capitalize">{job.source}</td>
                    <td className="py-3 px-4">
                      <span className="font-mono text-xs text-muted-foreground">{job.tries}</span>
                    </td>
                    <td className="py-3 px-4 text-xs text-muted-foreground">
                      {formatDistanceToNow(new Date(job.created_at), { addSuffix: true })}
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex gap-1">
                        {job.status === "error" || job.status === "skipped" ? (
                          <Button 
                            variant="ghost" 
                            size="sm" 
                            className="text-primary text-xs hover:bg-primary/10"
                            onClick={() => handleRetryJob(job.id)}
                          >
                            Retry
                          </Button>
                        ) : null}
                        {job.status !== "running" && (
                          <Button 
                            variant="ghost" 
                            size="sm" 
                            className="text-destructive text-xs hover:bg-destructive/10"
                            onClick={() => handleDeleteJob(job.id)}
                          >
                            Delete
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Pagination */}
      {totalPages > 1 && (
        <Card className="p-4 bg-card/50 backdrop-blur-sm border-border">
          <div className="flex items-center justify-between">
            <div className="text-sm text-muted-foreground">
              Showing {jobs.length} of {total} jobs (Page {currentPage} of {totalPages})
            </div>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={prevPage}
                disabled={currentPage === 1}
              >
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={nextPage}
                disabled={!hasMore}
              >
                Next
              </Button>
            </div>
          </div>
        </Card>
      )}
        </TabsContent>

        <TabsContent value="aiid" className="space-y-6 mt-6">
          {/* Error Messages */}
          {(aiidJobs.error || aiidJobs.statsError) && (
            <Card className="p-4 bg-destructive/10 border-destructive/20">
              <p className="text-destructive text-sm">
                {aiidJobs.error || aiidJobs.statsError}
              </p>
            </Card>
          )}

          {/* Stats Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              title="Total AIID Jobs"
              value={aiidJobs.statsLoading ? "..." : (aiidJobs.stats?.total || 0).toString()}
              icon={<ListTodo className="w-6 h-6" />}
              variant="primary"
            />
            <StatCard
              title="Success Rate"
              value={aiidJobs.statsLoading ? "..." : `${aiidSuccessRate}%`}
              icon={<CheckCircle className="w-6 h-6" />}
              variant="success"
            />
            <StatCard
              title="Pending Queue"
              value={aiidJobs.statsLoading ? "..." : (aiidJobs.stats?.by_status.pending || 0).toString()}
              icon={<Clock className="w-6 h-6" />}
              variant="warning"
            />
            <StatCard
              title="Failed Jobs"
              value={aiidJobs.statsLoading ? "..." : (aiidJobs.stats?.by_status.error || 0).toString()}
              icon={<XCircle className="w-6 h-6" />}
              variant="critical"
            />
          </div>

          {/* Secondary Stats */}
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <StatCard
              title="Running Now"
              value={aiidJobs.statsLoading ? "..." : (aiidJobs.stats?.by_status.running || 0).toString()}
              icon={<Zap className="w-6 h-6" />}
            />
            <StatCard
              title="24h Completed"
              value={aiidJobs.statsLoading ? "..." : aiidRecentActivity.toString()}
              icon={<Activity className="w-6 h-6" />}
            />
            <StatCard
              title="Avg Processing"
              value={aiidJobs.statsLoading ? "..." : `${aiidAvgProcessingTime}s`}
              icon={<Timer className="w-6 h-6" />}
            />
            <StatCard
              title="Skipped"
              value={aiidJobs.statsLoading ? "..." : (aiidJobs.stats?.by_status.skipped || 0).toString()}
              icon={<SkipForward className="w-6 h-6" />}
            />
          </div>

          {/* Import Jobs Form */}
          <Card className="p-6 bg-card/50 backdrop-blur-sm border-border">
            <div className="space-y-4">
              <div className="flex items-center gap-2">
                <Plus className="w-5 h-5 text-primary" />
                <h3 className="text-lg font-semibold text-foreground">Import AIID Jobs</h3>
              </div>
              
              <ImportForm onImportSuccess={() => { aiidJobs.refresh(); aiidJobs.refreshStats(); }} />
            </div>
          </Card>

          {/* Filters */}
          <Card className="p-4 bg-card/50 backdrop-blur-sm border-border">
            <div className="flex flex-wrap items-center gap-4">
              <div className="flex items-center gap-2">
                <span className="text-xs text-muted-foreground uppercase tracking-wider">Status:</span>
                <Select 
                  value={aiidJobs.filters.status || "all"} 
                  onValueChange={(value) => aiidJobs.setFilters({ status: value === "all" ? undefined : value })}
                >
                  <SelectTrigger className="w-32 bg-background/50 border-border">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All</SelectItem>
                    <SelectItem value="pending">Pending</SelectItem>
                    <SelectItem value="running">Running</SelectItem>
                    <SelectItem value="done">Done</SelectItem>
                    <SelectItem value="error">Error</SelectItem>
                    <SelectItem value="skipped">Skipped</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              <div className="flex items-center gap-2">
                <span className="text-xs text-muted-foreground uppercase tracking-wider">Source:</span>
                <Select 
                  value={aiidJobs.filters.source || "all"} 
                  onValueChange={(value) => aiidJobs.setFilters({ source: value === "all" ? undefined : value })}
                >
                  <SelectTrigger className="w-36 bg-background/50 border-border">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All</SelectItem>
                    <SelectItem value="manual">Manual</SelectItem>
                    <SelectItem value="discovery">Discovery</SelectItem>
                    <SelectItem value="auto-ingest">Auto-Ingest</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              <div className="flex-1" />

              <Button 
                variant="outline" 
                size="sm" 
                className="border-border hover:bg-primary/10 hover:text-primary hover:border-primary/30" 
                onClick={() => aiidJobs.setFilters({ status: undefined, source: undefined })}
              >
                Clear Filters
              </Button>
            </div>
          </Card>

          {/* AIID Jobs Table */}
          <Card className="overflow-hidden bg-card/50 backdrop-blur-sm border-border">
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead className="bg-muted/30">
                  <tr className="border-b border-border">
                    <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">ID</th>
                    <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">URL</th>
                    <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Status</th>
                    <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Source</th>
                    <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Tries</th>
                    <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Created</th>
                    <th className="text-left py-3 px-4 text-[10px] font-semibold text-muted-foreground uppercase tracking-wider">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {aiidJobs.loading ? (
                    <tr>
                      <td colSpan={7} className="text-center py-12">
                        <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2 text-muted-foreground" />
                        <p className="text-muted-foreground text-sm">Loading AIID jobs...</p>
                      </td>
                    </tr>
                  ) : aiidJobs.jobs.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="text-center py-12">
                        <ListTodo className="w-12 h-12 text-muted-foreground mx-auto mb-4" />
                        <p className="text-muted-foreground text-sm">No AIID jobs match the selected filters</p>
                      </td>
                    </tr>
                  ) : (
                    aiidJobs.jobs.map((job) => (
                      <tr key={job.id} className="border-b border-border/30 hover:bg-primary/5 transition-colors">
                        <td className="py-3 px-4">
                          <span className="font-mono text-xs text-primary">#{job.id}</span>
                        </td>
                        <td className="py-3 px-4">
                          <span className="text-xs text-foreground truncate block max-w-xs" title={job.url}>
                            {job.url}
                          </span>
                        </td>
                        <td className="py-3 px-4">
                          <StatusBadge status={job.status} />
                        </td>
                        <td className="py-3 px-4 text-xs text-muted-foreground capitalize">{job.source}</td>
                        <td className="py-3 px-4">
                          <span className="font-mono text-xs text-muted-foreground">{job.tries}</span>
                        </td>
                        <td className="py-3 px-4 text-xs text-muted-foreground">
                          {formatDistanceToNow(new Date(job.created_at), { addSuffix: true })}
                        </td>
                        <td className="py-3 px-4">
                          <div className="flex gap-1">
                            {job.status === "error" || job.status === "skipped" ? (
                              <Button 
                                variant="ghost" 
                                size="sm" 
                                className="text-primary text-xs hover:bg-primary/10"
                                onClick={() => handleRetryAIIDJob(job.id)}
                              >
                                Retry
                              </Button>
                            ) : null}
                            {job.status !== "running" && (
                              <Button 
                                variant="ghost" 
                                size="sm" 
                                className="text-destructive text-xs hover:bg-destructive/10"
                                onClick={() => handleDeleteAIIDJob(job.id)}
                              >
                                Delete
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </Card>

          {/* Pagination */}
          {aiidJobs.totalPages > 1 && (
            <Card className="p-4 bg-card/50 backdrop-blur-sm border-border">
              <div className="flex items-center justify-between">
                <div className="text-sm text-muted-foreground">
                  Showing {aiidJobs.jobs.length} of {aiidJobs.total} jobs (Page {aiidJobs.currentPage} of {aiidJobs.totalPages})
                </div>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={aiidJobs.prevPage}
                    disabled={aiidJobs.currentPage === 1}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={aiidJobs.nextPage}
                    disabled={!aiidJobs.hasMore}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </Card>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}
