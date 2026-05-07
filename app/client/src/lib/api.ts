import axios from "axios";

const API_BASE_URL = "";

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

// Types
export interface DashboardSummary {
  totals: {
    articles: number;
    risks: number;
  };
  top_primary_risks: [string, number][];
  top_secondary_risks: [string, number][];
  top_tags: [string, number][];
}

export interface JobsSummary {
  totals: {
    total: number;
    pending: number;
    running: number;
    done: number;
    error: number;
    skipped: number;
  };
  success_rate: number;
  recent_activity: {
    last_24h: number;
    completed_24h: number;
  };
  job_types: { ingest: number; aiid: number };
  sources: { manual: number; discovery: number };
  avg_processing_time_seconds: number;
  severity_distribution: {
    "1": number;
    "2": number;
    "3": number;
    "4": number;
    "5": number;
  };
}

export type JobStatus = "pending" | "running" | "done" | "error" | "skipped";
export type JobKind = "ingest" | "aiid" | "reextract";
export type JobSource = "manual" | "discovery" | "auto-ingest";

export interface Job {
  id: number;
  url: string;
  status: JobStatus;
  kind: JobKind;
  source: JobSource;
  created_at: string;
  updated_at: string;
  tries: number;
  last_error: string | null;
}

export type TaxonomyLabel =
  | "model_misuse"
  | "data_poisoning"
  | "misaligned_objectives"
  | "privacy_violation"
  | "fairness_bias"
  | "robustness_failure"
  | "safety_constraint_failure"
  | "disinformation"
  | "cybersecurity_vulnerability"
  | "supply_chain_risk"
  | "other";

export interface Extraction {
  id: number;
  article_id: number;
  taxonomy_label: TaxonomyLabel;
  taxonomy_subcategory: string;
  actor: string;
  asset: string;
  capability: string;
  harm: string;
  preconditions: string;
  sector: string;
  industries: string[];
  severity: 1 | 2 | 3 | 4 | 5;
  severity_rationale: string;
  likelihood: 1 | 2 | 3 | 4 | 5;
  likelihood_rationale: string;
  created_at: string;
}

export interface Article {
  id: number;
  url: string;
  title: string;
  raw_text?: string;
  sha256?: string;
  created_at: string;
  risks_count?: number;
}

export interface LoginResponse {
  ok: boolean;
  email: string;
}

// API Functions
export const loginUser = async (email: string, password: string): Promise<LoginResponse> => {
  const { data } = await api.post("/api/auth/login", { email, password });
  return data;
};

export const fetchDashboardSummary = async (): Promise<DashboardSummary> => {
  const { data } = await api.get("/dashboard/summary");
  return data;
};

export const fetchJobsSummary = async (): Promise<JobsSummary> => {
  const { data } = await api.get("/dashboard/jobs/summary");
  return data;
};

export const fetchArticles = async (): Promise<Article[]> => {
  const { data } = await api.get("/articles");
  return data;
};

export const fetchRisks = async (): Promise<Extraction[]> => {
  const { data } = await api.get("/risks");
  return data;
};

// Mock data for development
export const mockDashboardSummary: DashboardSummary = {
  totals: {
    articles: 1247,
    risks: 3892,
  },
  top_primary_risks: [
    ["Technical Risks", 2147],
    ["Operational Risks", 1089],
    ["Business Risks", 656],
  ],
  top_secondary_risks: [
    ["Security Risk", 892],
    ["Privacy Risk", 654],
    ["Compliance/Regulatory Risk", 456],
    ["Legal/Liability Risk", 342],
    ["Technical/Performance Risk", 312],
    ["Third-Party/Vendor Risk", 291],
    ["Data Risk", 289],
    ["Business/Financial Risk", 234],
    ["Reputational Risk", 189],
    ["Ethical Risk", 134],
  ],
  top_tags: [
    ["LLM", 892],
    ["Healthcare", 567],
    ["Finance", 498],
    ["Autonomous Systems", 387],
    ["Deepfakes", 312],
  ],
};

export const mockJobsSummary: JobsSummary = {
  totals: {
    total: 2847,
    pending: 23,
    running: 7,
    done: 2654,
    error: 89,
    skipped: 74,
  },
  success_rate: 93.2,
  recent_activity: {
    last_24h: 156,
    completed_24h: 148,
  },
  job_types: { ingest: 1892, aiid: 955 },
  sources: { manual: 423, discovery: 2424 },
  avg_processing_time_seconds: 12.7,
  severity_distribution: { "1": 234, "2": 567, "3": 1203, "4": 1456, "5": 432 },
};

export const mockJobs: Job[] = [
  {
    id: 1001,
    url: "https://arxiv.org/abs/2401.12345",
    status: "done",
    kind: "ingest",
    source: "discovery",
    created_at: "2024-01-15T10:30:00Z",
    updated_at: "2024-01-15T10:32:15Z",
    tries: 1,
    last_error: null,
  },
  {
    id: 1002,
    url: "https://openai.com/research/gpt-5-safety",
    status: "running",
    kind: "aiid",
    source: "manual",
    created_at: "2024-01-15T10:45:00Z",
    updated_at: "2024-01-15T10:45:30Z",
    tries: 1,
    last_error: null,
  },
  {
    id: 1003,
    url: "https://deepmind.google/safety-research",
    status: "pending",
    kind: "ingest",
    source: "discovery",
    created_at: "2024-01-15T11:00:00Z",
    updated_at: "2024-01-15T11:00:00Z",
    tries: 0,
    last_error: null,
  },
  {
    id: 1004,
    url: "https://anthropic.com/research/constitutional-ai",
    status: "error",
    kind: "ingest",
    source: "manual",
    created_at: "2024-01-15T09:15:00Z",
    updated_at: "2024-01-15T09:18:45Z",
    tries: 3,
    last_error: "Connection timeout after 30s",
  },
  {
    id: 1005,
    url: "https://microsoft.com/ai-red-team",
    status: "done",
    kind: "aiid",
    source: "discovery",
    created_at: "2024-01-15T08:30:00Z",
    updated_at: "2024-01-15T08:35:22Z",
    tries: 1,
    last_error: null,
  },
  {
    id: 1006,
    url: "https://nist.gov/ai-risk-framework",
    status: "skipped",
    kind: "ingest",
    source: "discovery",
    created_at: "2024-01-15T07:00:00Z",
    updated_at: "2024-01-15T07:00:05Z",
    tries: 0,
    last_error: "Duplicate content detected",
  },
  {
    id: 1007,
    url: "https://ieee.org/ai-ethics-standards",
    status: "done",
    kind: "ingest",
    source: "manual",
    created_at: "2024-01-14T22:30:00Z",
    updated_at: "2024-01-14T22:34:18Z",
    tries: 1,
    last_error: null,
  },
  {
    id: 1008,
    url: "https://acm.org/ai-bias-study",
    status: "done",
    kind: "aiid",
    source: "discovery",
    created_at: "2024-01-14T20:15:00Z",
    updated_at: "2024-01-14T20:19:33Z",
    tries: 2,
    last_error: null,
  },
];

export const mockRisks: Extraction[] = [
  {
    id: 100001,
    article_id: 501,
    taxonomy_label: "model_misuse",
    taxonomy_subcategory: "Prompt Injection",
    actor: "Malicious Users",
    asset: "LLM Systems",
    capability: "Bypass safety filters through crafted prompts",
    harm: "Unauthorized access to restricted content and actions",
    preconditions: "Direct API access or chat interface",
    sector: "Technology",
    industries: ["AI/ML", "SaaS"],
    severity: 5,
    severity_rationale: "Direct exploitation path with immediate impact",
    likelihood: 4,
    likelihood_rationale: "Well-documented attack vector with public examples",
    created_at: "2024-01-15T10:32:15Z",
  },
  {
    id: 100002,
    article_id: 502,
    taxonomy_label: "data_poisoning",
    taxonomy_subcategory: "Training Data Manipulation",
    actor: "Nation State Actors",
    asset: "Foundation Models",
    capability: "Inject malicious patterns into training data",
    harm: "Compromised model behavior at scale",
    preconditions: "Access to training pipeline or data sources",
    sector: "Defense",
    industries: ["Government", "Defense"],
    severity: 5,
    severity_rationale: "Critical infrastructure at risk",
    likelihood: 3,
    likelihood_rationale: "Requires significant resources and access",
    created_at: "2024-01-15T09:18:45Z",
  },
  {
    id: 100003,
    article_id: 503,
    taxonomy_label: "privacy_violation",
    taxonomy_subcategory: "Data Leakage",
    actor: "Researchers",
    asset: "User Data",
    capability: "Extract training data through model queries",
    harm: "Exposure of PII and sensitive information",
    preconditions: "API access to trained model",
    sector: "Healthcare",
    industries: ["Healthcare", "Insurance"],
    severity: 4,
    severity_rationale: "Regulatory and reputational impact",
    likelihood: 4,
    likelihood_rationale: "Proven extraction techniques exist",
    created_at: "2024-01-15T08:35:22Z",
  },
  {
    id: 100004,
    article_id: 504,
    taxonomy_label: "fairness_bias",
    taxonomy_subcategory: "Demographic Bias",
    actor: "System Operators",
    asset: "Decision Systems",
    capability: "Unintentional discrimination in outputs",
    harm: "Unfair treatment of protected groups",
    preconditions: "Biased training data or evaluation",
    sector: "Finance",
    industries: ["Banking", "Lending"],
    severity: 4,
    severity_rationale: "Legal liability and discrimination",
    likelihood: 5,
    likelihood_rationale: "Common in deployed systems",
    created_at: "2024-01-14T22:34:18Z",
  },
  {
    id: 100005,
    article_id: 505,
    taxonomy_label: "cybersecurity_vulnerability",
    taxonomy_subcategory: "Model Theft",
    actor: "Competitors",
    asset: "Proprietary Models",
    capability: "Replicate model through API queries",
    harm: "IP theft and competitive disadvantage",
    preconditions: "Public API access",
    sector: "Technology",
    industries: ["AI/ML", "Enterprise"],
    severity: 3,
    severity_rationale: "Financial impact but recoverable",
    likelihood: 4,
    likelihood_rationale: "Distillation attacks well documented",
    created_at: "2024-01-14T20:19:33Z",
  },
  {
    id: 100006,
    article_id: 506,
    taxonomy_label: "disinformation",
    taxonomy_subcategory: "Synthetic Media",
    actor: "Political Actors",
    asset: "Public Trust",
    capability: "Generate convincing fake content at scale",
    harm: "Election interference and social discord",
    preconditions: "Access to generative AI tools",
    sector: "Media",
    industries: ["Media", "Social Platforms"],
    severity: 5,
    severity_rationale: "Democratic process at risk",
    likelihood: 5,
    likelihood_rationale: "Already occurring in multiple countries",
    created_at: "2024-01-14T18:45:00Z",
  },
];

export const mockArticles: Article[] = [
  {
    id: 501,
    url: "https://arxiv.org/abs/2401.12345",
    title:
      "Prompt Injection Attacks on Large Language Models: A Comprehensive Survey",
    created_at: "2024-01-15T10:30:00Z",
    risks_count: 3,
  },
  {
    id: 502,
    url: "https://openai.com/research/gpt-5-safety",
    title:
      "Adversarial Training Data: Risks and Mitigations in Foundation Models",
    created_at: "2024-01-15T09:15:00Z",
    risks_count: 2,
  },
  {
    id: 503,
    url: "https://deepmind.google/safety-research",
    title: "Privacy-Preserving Machine Learning: Current State and Challenges",
    created_at: "2024-01-15T08:30:00Z",
    risks_count: 4,
  },
  {
    id: 504,
    url: "https://anthropic.com/research/constitutional-ai",
    title: "Measuring and Mitigating Algorithmic Bias in AI Systems",
    created_at: "2024-01-14T22:30:00Z",
    risks_count: 2,
  },
  {
    id: 505,
    url: "https://microsoft.com/ai-red-team",
    title: "Model Extraction Attacks: Techniques and Defenses",
    created_at: "2024-01-14T20:15:00Z",
    risks_count: 1,
  },
  {
    id: 506,
    url: "https://nist.gov/ai-risk-framework",
    title: "AI-Generated Disinformation: Detection and Prevention Strategies",
    created_at: "2024-01-14T18:45:00Z",
    risks_count: 5,
  },
];

// ─── Review / HITL ────────────────────────────────────────────────────────────

export type ReviewVerdict = "approved" | "rejected" | "corrected";
export type ReviewStatus  = "pending_review" | "auto_approved" | "approved" | "rejected" | "corrected";
export type QualityTier   = "gold" | "silver" | "bronze";
export type SampleStatus  = "raw" | "in_use" | "retired";

export interface PendingRisk {
  risk_id:               number;
  risk_title:            string | null;
  primary_risk:          string | null;
  domains:               string | null;
  description:           string | null;
  total_accuracy_score:  number | null;
  model_confidence_level: string | null;
  model_name:            string | null;
  analysis_json:         Record<string, unknown> | null;
  justification:         Record<string, unknown> | null;
  created_at:            string | null;
}

export interface VerdictPayload {
  verdict:                   ReviewVerdict;
  confidence?:               string;
  reviewer_role?:            string;
  corrected_risk_title?:     string;
  corrected_primary_risk?:   string;
  corrected_secondary_risks?: string[];
  corrected_domains?:        string[];
  corrected_description?:    string;
  correction_type?:          string;
  notes?:                    string;
}

export interface FeedbackSample {
  id:             number;
  source_domain:  string | null;
  llm_model_name: string | null;
  llm_score:      number | null;
  verdict:        string | null;
  correction_type: string | null;
  quality_tier:   QualityTier;
  sample_status:  SampleStatus;
  created_at:     string | null;
}

export interface PromptVersion {
  id:          number;
  version_tag: string;
  rationale:   string | null;
  is_active:   boolean;
  created_at:  string | null;
}

export const fetchPendingCount = async (): Promise<{ pending_count: number }> => {
  const { data } = await api.get("/api/review/pending/count");
  return data;
};

export const fetchPendingReviews = async (limit = 50, offset = 0): Promise<PendingRisk[]> => {
  const { data } = await api.get("/api/review/pending", { params: { limit, offset } });
  return data;
};

export const submitVerdict = async (riskId: number, payload: VerdictPayload): Promise<void> => {
  await api.post(`/api/review/${riskId}/verdict`, payload);
};

export const fetchSamples = async (status?: string, tier?: string): Promise<FeedbackSample[]> => {
  const { data } = await api.get("/api/review/samples", { params: { status, tier } });
  return data;
};

export const promoteSample = async (id: number, qualityTier?: string): Promise<void> => {
  await api.post(`/api/review/samples/${id}/promote`, { quality_tier: qualityTier });
};

export const retireSample = async (id: number): Promise<void> => {
  await api.post(`/api/review/samples/${id}/retire`);
};

export const fetchPromptVersions = async (): Promise<PromptVersion[]> => {
  const { data } = await api.get("/api/review/prompt-versions");
  return data;
};

export const activatePromptVersion = async (id: number): Promise<void> => {
  await api.post(`/api/review/prompt-versions/${id}/activate`);
};

// ─── Platform metrics ──────────────────────────────────────────────────────────

// Platform metrics
export interface PlatformMetric {
  current: number;
  previous: number;
  change: number;
  changePercent: number;
  trend: "up" | "down" | "stable";
  sparkline: number[];
  subtitle?: string;
}

export interface PlatformMetrics {
  totalArticles: PlatformMetric;
  risksMapped: PlatformMetric;
  successRate: PlatformMetric;
  activity24h: PlatformMetric;
  avgProcessingTime: PlatformMetric;
  pendingQueue: PlatformMetric;
}

export const fetchPlatformMetrics = async (): Promise<PlatformMetrics> => {
  const { data } = await api.get("/dashboard/platform-metrics");
  return data;
};

// Risk domains
export type RiskDomain = 
  | "discrimination_toxicity"
  | "privacy_security"
  | "misinformation"
  | "malicious_actors"
  | "human_computer_interaction"
  | "socioeconomic_environmental"
  | "ai_system_safety";

export const fetchRiskDomains = async (): Promise<Record<RiskDomain, number>> => {
  const { data } = await api.get("/dashboard/risk-domains");
  return data;
};

// Risk categories
export interface RiskCategoriesDistribution {
  primary: {
    technical: number;
    operational: number;
    business: number;
  };
  secondary: {
    security_risk: number;
    privacy_risk: number;
    technical_performance_risk: number;
    data_risk: number;
    compliance_regulatory_risk: number;
    legal_liability_risk: number;
    third_party_vendor_risk: number;
    business_financial_risk: number;
    reputational_risk: number;
    ethical_risk: number;
    strategic_risk: number;
  };
}

export const fetchRiskCategories = async (): Promise<RiskCategoriesDistribution> => {
  const { data } = await api.get("/dashboard/risk-categories");
  return data;
};

// Industry distribution
export interface IndustryDistribution {
  public: Record<string, number>;
  private: Record<string, number>;
  nonprofit: Record<string, number>;
}

export const fetchIndustries = async (): Promise<IndustryDistribution> => {
  const { data } = await api.get("/dashboard/industries");
  return data;
};
