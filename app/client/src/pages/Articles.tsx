import { FileText, ExternalLink, Shield, Copy, Check, RefreshCw } from "lucide-react";
import { StatCard } from "@/components/dashboard/StatCard";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useAnalytics } from "@/hooks/useAnalytics";
import { formatDistanceToNow } from "date-fns";
import { useState, useEffect } from "react";
import { cn } from "@/lib/utils";
import { useToast } from "@/hooks/use-toast";

export default function Articles() {
  const { toast } = useToast();
  const [copiedId, setCopiedId] = useState<number | null>(null);
  
  const {
    articles,
    summary,
    articlesLoading,
    summaryLoading,
    articlesError,
    summaryError,
    articlesTotal,
    articlesHasMore,
    articleFilters,
    setArticleFilters,
    refreshArticles,
    refreshSummary,
    nextArticlesPage,
    prevArticlesPage,
    getArticleDetails,
  } = useAnalytics();

  // Load summary on mount
  useEffect(() => {
    refreshSummary();
  }, [refreshSummary]);

  const copyUrl = (id: number, url: string) => {
    navigator.clipboard.writeText(url);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const handleViewArticle = async (articleId: number) => {
    try {
      const details = await getArticleDetails(articleId);
      // For now, just show a toast with the number of extractions
      toast({
        title: "Article Details",
        description: `Article has ${details.extractions.length} risk extractions`,
      });
    } catch (err: any) {
      toast({
        title: "Error",
        description: err.message,
        variant: "destructive",
      });
    }
  };

  // Calculate pagination info
  const currentPage = Math.floor((articleFilters.offset || 0) / (articleFilters.limit || 25)) + 1;
  const totalPages = Math.ceil(articlesTotal / (articleFilters.limit || 25));

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Page Header */}
      <div className="flex justify-between items-start">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Articles</h1>
          <p className="text-muted-foreground mt-1">Source articles and documents</p>
        </div>
        <Button 
          onClick={() => { refreshArticles(); refreshSummary(); }} 
          variant="outline" 
          size="sm"
          disabled={articlesLoading || summaryLoading}
        >
          <RefreshCw className={cn("w-4 h-4 mr-2", (articlesLoading || summaryLoading) && "animate-spin")} />
          Refresh
        </Button>
      </div>

      {/* Error Messages */}
      {(articlesError || summaryError) && (
        <Card className="p-4 bg-destructive/10 border-destructive/20">
          <p className="text-destructive text-sm">
            {articlesError || summaryError}
          </p>
        </Card>
      )}

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <StatCard
          title="Total Articles"
          value={summaryLoading ? "..." : (summary?.totals.articles || 0).toString()}
          icon={<FileText className="w-6 h-6" />}
          variant="primary"
        />
        <StatCard
          title="Risks Extracted"
          value={summaryLoading ? "..." : (summary?.totals.risks || 0).toString()}
          icon={<Shield className="w-6 h-6" />}
          variant="warning"
        />
        <StatCard
          title="Avg Risks/Article"
          value={summaryLoading ? "..." : summary ? 
            (summary.totals.risks / Math.max(summary.totals.articles, 1)).toFixed(1) : "0"}
          icon={<FileText className="w-6 h-6" />}
        />
      </div>

      {/* Filters */}
      <Card className="p-4 bg-card/50 backdrop-blur-sm border-border">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground uppercase tracking-wider">Order:</span>
            <Select 
              value={articleFilters.order || "desc"} 
              onValueChange={(value: 'asc' | 'desc') => setArticleFilters({ order: value })}
            >
              <SelectTrigger className="w-40 bg-background/50 border-border">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="desc">Newest First</SelectItem>
                <SelectItem value="asc">Oldest First</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground uppercase tracking-wider">Per Page:</span>
            <Select 
              value={(articleFilters.limit || 25).toString()} 
              onValueChange={(value) => setArticleFilters({ limit: parseInt(value) })}
            >
              <SelectTrigger className="w-20 bg-background/50 border-border">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="10">10</SelectItem>
                <SelectItem value="25">25</SelectItem>
                <SelectItem value="50">50</SelectItem>
                <SelectItem value="100">100</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="flex-1" />

          <div className="text-sm text-muted-foreground">
            {articlesTotal > 0 && (
              <>Showing {articles.length} of {articlesTotal} articles</>
            )}
          </div>
        </div>
      </Card>

      {/* Articles Table */}
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="bg-muted/50">
              <tr className="border-b border-border">
                <th className="text-left py-3 px-4 text-xs font-medium text-muted-foreground uppercase tracking-wider">ID</th>
                <th className="text-left py-3 px-4 text-xs font-medium text-muted-foreground uppercase tracking-wider">Title</th>
                <th className="text-left py-3 px-4 text-xs font-medium text-muted-foreground uppercase tracking-wider">URL</th>
                <th className="text-left py-3 px-4 text-xs font-medium text-muted-foreground uppercase tracking-wider">Risks</th>
                <th className="text-left py-3 px-4 text-xs font-medium text-muted-foreground uppercase tracking-wider">Created</th>
                <th className="text-left py-3 px-4 text-xs font-medium text-muted-foreground uppercase tracking-wider">Actions</th>
              </tr>
            </thead>
            <tbody>
              {articlesLoading ? (
                <tr>
                  <td colSpan={6} className="text-center py-12">
                    <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2 text-muted-foreground" />
                    <p className="text-muted-foreground text-sm">Loading articles...</p>
                  </td>
                </tr>
              ) : articles.length === 0 ? (
                <tr>
                  <td colSpan={6} className="text-center py-12">
                    <FileText className="w-12 h-12 text-muted-foreground mx-auto mb-4" />
                    <p className="text-muted-foreground">No articles found</p>
                  </td>
                </tr>
              ) : (
                articles.map((article) => (
                  <tr key={article.id} className="border-b border-border/50 hover:bg-muted/30 transition-colors">
                    <td className="py-3 px-4">
                      <span className="font-mono text-sm text-primary">#{article.id}</span>
                    </td>
                    <td className="py-3 px-4">
                      <span className="text-sm text-foreground font-medium line-clamp-2 max-w-md">
                        {article.title}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2 max-w-xs">
                        <span className="text-sm text-muted-foreground truncate">
                          {new URL(article.url).hostname}
                        </span>
                        <Button
                          variant="ghost"
                          size="icon"
                          className="h-6 w-6 shrink-0"
                          onClick={() => copyUrl(article.id, article.url)}
                        >
                          {copiedId === article.id ? (
                            <Check className="w-3 h-3 text-success" />
                          ) : (
                            <Copy className="w-3 h-3" />
                          )}
                        </Button>
                        <a
                          href={article.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="shrink-0"
                        >
                          <ExternalLink className="w-3 h-3 text-muted-foreground hover:text-foreground" />
                        </a>
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <span className={cn(
                        "inline-flex items-center px-2 py-0.5 rounded text-xs font-mono",
                        article.extraction_count >= 4 && "bg-critical/10 text-critical",
                        article.extraction_count >= 2 && article.extraction_count < 4 && "bg-warning/10 text-warning",
                        article.extraction_count < 2 && "bg-muted text-muted-foreground"
                      )}>
                        {article.extraction_count}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-sm text-muted-foreground">
                      {formatDistanceToNow(new Date(article.created_at), { addSuffix: true })}
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-1">
                        <Button 
                          variant="ghost" 
                          size="sm" 
                          className="text-primary"
                          onClick={() => handleViewArticle(article.id)}
                        >
                          View
                        </Button>
                        <Button 
                          variant="ghost" 
                          size="sm" 
                          className="text-muted-foreground"
                          onClick={() => handleViewArticle(article.id)}
                        >
                          Risks
                        </Button>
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
              Page {currentPage} of {totalPages}
            </div>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={prevArticlesPage}
                disabled={currentPage === 1}
              >
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={nextArticlesPage}
                disabled={!articlesHasMore}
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
