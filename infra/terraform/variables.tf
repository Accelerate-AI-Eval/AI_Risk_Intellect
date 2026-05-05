# variables.tf — User-configurable inputs

variable "aws_region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
  default     = "dev"
}

variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
  default     = "airisk"
}

# --- Database ---

variable "db_password" {
  description = "RDS master password"
  type        = string
  sensitive   = true
}

variable "db_username" {
  description = "RDS master username"
  type        = string
  default     = "airisk_admin"
}

variable "db_name" {
  description = "Initial database name"
  type        = string
  default     = "airisk_db"
}

variable "db_instance_class" {
  description = "RDS instance class"
  type        = string
  default     = "db.t3.micro"
}

# --- Container Image ---

variable "image_tag" {
  description = "Docker image tag to deploy"
  type        = string
  default     = "latest"
}

# --- ECS Task Sizing ---

variable "web_cpu" {
  description = "CPU units for web task (256 = 0.25 vCPU)"
  type        = number
  default     = 512
}

variable "web_memory" {
  description = "Memory (MiB) for web task"
  type        = number
  default     = 1024
}

variable "worker_cpu" {
  description = "CPU units for worker task"
  type        = number
  default     = 2048
}

variable "worker_memory" {
  description = "Memory (MiB) for worker task. Default 4096 is sized for the agentic pipeline (triage/router/critic + 5 in-process validators + tool-use message history) when use_bedrock=true. Raise only if you observe OOMs in CloudWatch."
  type        = number
  default     = 4096
}

variable "discovery_cpu" {
  description = "CPU units for discovery task"
  type        = number
  default     = 512
}

variable "discovery_memory" {
  description = "Memory (MiB) for discovery task"
  type        = number
  default     = 1024
}

# --- LLM Configuration ---

variable "use_bedrock" {
  description = "Use AWS Bedrock for LLM inference"
  type        = bool
  default     = true
}

variable "bedrock_model" {
  description = "Bedrock model ID"
  type        = string
  default     = "claude-3-5-haiku"
}

variable "local_model_id" {
  description = "HuggingFace model ID for local inference (used when use_bedrock=false)"
  type        = string
  default     = "Qwen/Qwen2.5-1.5B-Instruct"
}

# --- Scaling ---

variable "web_desired_count" {
  description = "Number of web tasks"
  type        = number
  default     = 1
}

variable "worker_desired_count" {
  description = "Number of worker tasks"
  type        = number
  default     = 1
}

variable "discovery_desired_count" {
  description = "Number of discovery tasks"
  type        = number
  default     = 1
}

# --- Cost & Reliability ---

variable "use_spot_for_worker" {
  description = "Run the worker on Fargate Spot (~70% cheaper, may be interrupted with 2-min warning). Worker is fault-tolerant since interrupted jobs return to 'pending' status."
  type        = bool
  default     = true
}

variable "enable_multi_az" {
  description = "Enable RDS Multi-AZ deployment for failover (~doubles RDS cost). Default true for production safety; override to false for dev/staging to save cost."
  type        = bool
  default     = true
}

# --- HTTPS ---

variable "certificate_arn" {
  description = "ACM certificate ARN for HTTPS. Leave empty to keep HTTP-only behavior. When set, ALB redirects HTTP -> HTTPS."
  type        = string
  default     = ""
}

# --- Monitoring ---

variable "alarm_email" {
  description = "Email address to receive CloudWatch alarm notifications. Leave empty to create alarms without an email subscription."
  type        = string
  default     = ""
}

# --- Auto-Scaling ---

variable "enable_autoscaling" {
  description = "Enable Application Auto Scaling for web and worker services."
  type        = bool
  default     = false
}

variable "web_max_count" {
  description = "Maximum number of web tasks when autoscaling is enabled."
  type        = number
  default     = 4
}

variable "worker_max_count" {
  description = "Maximum number of worker tasks when autoscaling is enabled."
  type        = number
  default     = 2
}

# --- Cost guardrails ---

variable "monthly_budget_usd" {
  description = "AWS monthly budget in USD. Alerts fire at 80%% forecast and 100%% actual via the alarms SNS topic."
  type        = number
  default     = 150
}

# --- WAF ---

variable "enable_waf" {
  description = "Attach an AWS WAFv2 web ACL (managed common + known-bad-inputs rules) to the ALB. Adds ~$5/month + ~$1 per million requests."
  type        = bool
  default     = true
}
