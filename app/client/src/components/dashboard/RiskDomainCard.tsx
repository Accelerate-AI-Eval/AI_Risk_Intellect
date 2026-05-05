import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Network } from "lucide-react";
import { cn } from "@/lib/utils";

export type RiskDomain = 
  | "discrimination_toxicity"
  | "privacy_security"
  | "misinformation"
  | "malicious_actors"
  | "human_computer_interaction"
  | "socioeconomic_environmental"
  | "ai_system_safety";

interface RiskDomainCardProps {
  domains: Record<RiskDomain, number>;
  isLoading?: boolean;
  onDomainClick?: (domain: RiskDomain) => void;
}

const domainConfig: Record<RiskDomain, { title: string; color: string }> = {
  discrimination_toxicity: { 
    title: "1. Discrimination & Toxicity", 
    color: "hsl(0, 70%, 50%)"
  },
  privacy_security: { 
    title: "2. Privacy & Security", 
    color: "hsl(280, 70%, 50%)"
  },
  misinformation: { 
    title: "3. Misinformation", 
    color: "hsl(30, 90%, 50%)"
  },
  malicious_actors: { 
    title: "4. Malicious Actors", 
    color: "hsl(350, 80%, 45%)"
  },
  human_computer_interaction: { 
    title: "5. Human-Computer Interaction", 
    color: "hsl(200, 70%, 50%)"
  },
  socioeconomic_environmental: { 
    title: "6. Socioeconomic & Environmental", 
    color: "hsl(120, 60%, 45%)"
  },
  ai_system_safety: { 
    title: "7. AI System Safety, Failures, & Limitations", 
    color: "hsl(260, 70%, 50%)"
  },
};

export function RiskDomainCard({ 
  domains, 
  isLoading,
  onDomainClick 
}: RiskDomainCardProps) {
  const total = Object.values(domains).reduce((a, b) => a + b, 0);
  
  // Sort domains by count (highest first)
  const sortedDomains = (Object.keys(domains) as RiskDomain[])
    .map(domain => ({
      domain,
      ...domainConfig[domain],
      count: domains[domain],
    }))
    .sort((a, b) => b.count - a.count);

  const maxCount = sortedDomains[0]?.count || 1;

  if (isLoading) {
    return (
      <Card className="p-6 bg-card/50 backdrop-blur-sm border-border">
        <div className="animate-pulse space-y-4">
          <div className="h-5 w-48 bg-muted rounded" />
          <div className="space-y-3">
            {[...Array(7)].map((_, i) => (
              <div key={i} className="h-16 bg-muted rounded" />
            ))}
          </div>
        </div>
      </Card>
    );
  }

  return (
    <Card className="p-6 bg-card/50 backdrop-blur-sm border-border">
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-2">
          <Network className="w-4 h-4 text-primary" />
          <h3 className="font-semibold text-foreground text-sm uppercase tracking-wider">
            Risk Database Taxonomy (7 Domains)
          </h3>
        </div>
        <span className="text-xs text-muted-foreground">
          Total: <span className="font-semibold text-foreground">{total.toLocaleString()}</span> risks
        </span>
      </div>

      <div className="space-y-3">
        {sortedDomains.map(({ domain, title, count, color }) => {
          const percentage = total > 0 ? ((count / total) * 100) : 0;
          const widthPercent = maxCount > 0 ? ((count / maxCount) * 100) : 0;

          return (
            <div 
              key={domain}
              className={cn(
                "group p-4 rounded-lg border border-border/50 transition-all hover:border-border hover:bg-muted/20",
                onDomainClick && "cursor-pointer"
              )}
              onClick={() => onDomainClick?.(domain)}
            >
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-3">
                  <div 
                    className="w-3 h-3 rounded-full shrink-0" 
                    style={{ backgroundColor: color }}
                  />
                  <span className="text-sm font-semibold text-foreground">
                    {title}
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <Badge variant="secondary" className="text-xs">
                    {percentage.toFixed(1)}%
                  </Badge>
                  <span className="text-sm font-mono font-bold text-foreground w-16 text-right">
                    {count.toLocaleString()}
                  </span>
                </div>
              </div>
              
              {/* Progress bar */}
              <div className="w-full h-2 bg-muted rounded-full overflow-hidden">
                <div 
                  className="h-full rounded-full transition-all duration-500" 
                  style={{ 
                    width: `${widthPercent}%`,
                    backgroundColor: color
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>

      <p className="text-[10px] text-muted-foreground mt-4 pt-4 border-t border-border">
        Click any domain to filter and view associated risks
      </p>
    </Card>
  );
}
