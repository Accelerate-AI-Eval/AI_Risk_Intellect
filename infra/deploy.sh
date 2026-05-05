#!/usr/bin/env bash
# deploy.sh — Build, push, and deploy the AI Risk Crawler to AWS
# Usage: ./infra/deploy.sh [plan|apply|destroy]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TF_DIR="$SCRIPT_DIR/terraform"

ACTION="${1:-plan}"
IMAGE_TAG="${IMAGE_TAG:-latest}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log()  { echo -e "${GREEN}[deploy]${NC} $*"; }
warn() { echo -e "${YELLOW}[deploy]${NC} $*"; }
err()  { echo -e "${RED}[deploy]${NC} $*" >&2; }

# retry <description> <command...>
# Retries up to 4 times with exponential backoff (2s, 4s, 8s, 16s).
retry() {
  local desc="$1"; shift
  local attempt=1
  local delay=2
  local max_attempts=5
  while true; do
    if "$@"; then
      return 0
    fi
    if [ $attempt -ge $max_attempts ]; then
      err "$desc failed after $max_attempts attempts"
      return 1
    fi
    warn "$desc failed (attempt $attempt). Retrying in ${delay}s..."
    sleep "$delay"
    attempt=$((attempt + 1))
    delay=$((delay * 2))
  done
}

# --- Pre-flight checks ---
command -v aws >/dev/null 2>&1 || { err "aws CLI not found. Install: https://aws.amazon.com/cli/"; exit 1; }
command -v docker >/dev/null 2>&1 || { err "docker not found."; exit 1; }
command -v terraform >/dev/null 2>&1 || { err "terraform not found. Install: https://developer.hashicorp.com/terraform/install"; exit 1; }

# Verify AWS credentials
log "Verifying AWS credentials..."
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text 2>/dev/null) || {
  err "AWS credentials not configured. Run 'aws configure' or set AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY."
  exit 1
}
AWS_REGION=$(aws configure get region 2>/dev/null || echo "us-east-1")
log "AWS Account: $AWS_ACCOUNT_ID, Region: $AWS_REGION"

# --- Initialize Terraform ---
log "Initializing Terraform..."
cd "$TF_DIR"
terraform init -input=false

if [ ! -f terraform.tfvars ]; then
  warn "terraform.tfvars not found. Copy and edit the example:"
  warn "  cp $TF_DIR/terraform.tfvars.example $TF_DIR/terraform.tfvars"
  exit 1
fi

if [ "$ACTION" = "destroy" ]; then
  warn "Destroying all infrastructure..."
  terraform destroy
  exit 0
fi

# --- Build and Push Docker Image ---
log "Building Docker image..."
cd "$PROJECT_ROOT"
docker build --platform linux/amd64 -t ai-risk-crawler:"$IMAGE_TAG" .

# Get ECR URL from Terraform (if it exists)
cd "$TF_DIR"
ECR_URL=$(terraform output -raw ecr_repository_url 2>/dev/null || echo "")

if [ -z "$ECR_URL" ]; then
  log "ECR not yet created. Running terraform apply for ECR first..."
  terraform apply -target=aws_ecr_repository.app -auto-approve
  ECR_URL=$(terraform output -raw ecr_repository_url)
fi

log "Authenticating Docker to ECR..."
retry "ECR login" bash -c "aws ecr get-login-password --region '$AWS_REGION' | docker login --username AWS --password-stdin '$ECR_URL'"

log "Tagging and pushing image..."
docker tag ai-risk-crawler:"$IMAGE_TAG" "$ECR_URL:$IMAGE_TAG"
retry "docker push" docker push "$ECR_URL:$IMAGE_TAG"

# --- Terraform Plan/Apply ---
log "Running terraform $ACTION..."
terraform "$ACTION"

if [ "$ACTION" = "apply" ]; then
  log ""
  log "Deployment complete!"
  log "Application URL: $(terraform output -raw alb_dns_name)"
  log "ECR Repository:  $(terraform output -raw ecr_repository_url)"
  log ""
  log "To force redeploy after image update:"
  log "  aws ecs update-service --cluster $(terraform output -raw ecs_cluster_name) --service airisk-web --force-new-deployment --region $AWS_REGION"
fi
