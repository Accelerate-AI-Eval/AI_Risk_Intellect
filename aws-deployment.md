# AWS Deployment Guide

Complete instructions for deploying the AI Risk Crawler to AWS using ECS Fargate, RDS PostgreSQL, and an Application Load Balancer.

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Prerequisites](#prerequisites)
3. [Option A: Automated Deployment (Terraform)](#option-a-automated-deployment-terraform) -- Recommended
4. [Option B: Manual Deployment (AWS Console)](#option-b-manual-deployment-aws-console)
5. [Post-Deployment: Build and Push Docker Image](#post-deployment-build-and-push-docker-image)
6. [Verification and Testing](#verification-and-testing)
7. [Day-to-Day Operations](#day-to-day-operations)
8. [Troubleshooting](#troubleshooting)
9. [Cost Breakdown](#cost-breakdown)
10. [Teardown](#teardown)

---

## Architecture Overview

```
Internet
   |
   v
[ Application Load Balancer ]  (public subnets, HTTP :80)
   |
   v
[ ECS Fargate Tasks ]          (public subnets, public IP, security group restricts to ALB only)
   |--- Web Service            (FastAPI on port 8000, behind ALB)
   |--- Worker Service         (background job processing, no LB)
   |--- Discovery Service      (RSS feed monitoring, no LB)
   |
   v
[ RDS PostgreSQL ]             (private subnets, no public access)
```

**Key design decisions:**
- **No NAT Gateway** -- ECS tasks run in public subnets with public IPs (saves ~$32/month). Security groups ensure only ALB can reach the tasks on port 8000.
- **Single Docker image** -- All three services use the same container image with different `command` overrides.
- **Bedrock for LLM** (recommended on AWS) -- Serverless, no GPU instances needed. Alternatively, the worker can run local models on CPU (Qwen2.5-1.5B-Instruct).
- **Secrets Manager** -- DATABASE_URL is stored as a secret and injected into ECS tasks at runtime.

**AWS Services Used:**

| Category | Service | Purpose |
|----------|---------|---------|
| Compute | ECS Fargate | Serverless containers (3 services) |
| Database | RDS PostgreSQL 16 | Persistent data storage |
| Networking | VPC, ALB, IGW | Network isolation + load balancing |
| Storage | ECR | Docker image registry |
| Security | Secrets Manager, IAM, Security Groups | Credentials + access control |
| Monitoring | CloudWatch Logs | Centralized logging |

---

## Prerequisites

Install the following tools on your local machine:

| Tool | Version | Installation |
|------|---------|-------------|
| AWS CLI | v2+ | https://aws.amazon.com/cli/ |
| Docker | 20+ | https://docs.docker.com/get-docker/ |
| Terraform | 1.0+ | https://developer.hashicorp.com/terraform/install |
| Git | any | https://git-scm.com/ |

**AWS Account Setup:**

1. An AWS account with permissions to create VPC, ECS, RDS, ECR, ALB, IAM, Secrets Manager, and CloudWatch resources.
2. AWS credentials configured locally:

```bash
# Option A: Environment variables (quick, session-based)
export AWS_ACCESS_KEY_ID=AKIA...
export AWS_SECRET_ACCESS_KEY=...
export AWS_SESSION_TOKEN=...     # if using SSO/temporary credentials

# Option B: AWS profile (persistent)
aws configure --profile airisk
export AWS_PROFILE=airisk
```

3. Verify your identity:

```bash
aws sts get-caller-identity
# Should return your account ID and ARN
```

---

## Option A: Automated Deployment (Terraform)

**This is the recommended approach.** The Terraform configuration in `infra/terraform/` creates all AWS infrastructure in one command.

### Step 1: Configure Variables

```bash
cd infra/terraform

# Copy the example variables file
cp terraform.tfvars.example terraform.tfvars
```

Edit `terraform.tfvars` with your values:

```hcl
# Required -- set a strong password (16+ characters, mixed case, numbers, symbols)
db_password = "YourStrongPassword123!"

# Optional -- defaults are sensible for most deployments
aws_region    = "us-east-1"
environment   = "dev"
project_name  = "airisk"

# LLM configuration
use_bedrock   = true               # Recommended for AWS (serverless, no GPUs)
bedrock_model = "claude-3-5-haiku"  # Fast and cost-effective

# Or use local models (CPU inference on Fargate):
# use_bedrock    = false
# local_model_id = "Qwen/Qwen2.5-1.5B-Instruct"

# Task sizing (defaults optimized for the crawler workload)
# web_cpu           = 512      # 0.5 vCPU
# web_memory        = 1024     # 1 GB
# worker_cpu        = 2048     # 2 vCPU (needed for CPU model inference)
# worker_memory     = 8192     # 8 GB  (needed for model weights)
# discovery_cpu     = 512
# discovery_memory  = 1024
```

### Step 2: Deploy with the Script

The easiest way to deploy is with the provided script, which handles building, pushing, and Terraform in one step:

```bash
# From the project root directory:

# Preview what will be created (dry run)
./infra/deploy.sh plan

# Deploy everything
./infra/deploy.sh apply
```

The script will:
1. Verify AWS credentials
2. Initialize Terraform
3. Build the Docker image (linux/amd64)
4. Create the ECR repository (if it doesn't exist)
5. Push the image to ECR
6. Create all infrastructure (VPC, RDS, ECS, ALB, etc.)
7. Print the application URL

**First deployment takes 10-15 minutes** (RDS creation is the bottleneck).

### Step 2 (Alternative): Deploy Manually with Terraform

If you prefer more control:

```bash
cd infra/terraform

# Initialize Terraform (downloads AWS provider)
terraform init

# Preview the plan
terraform plan

# Apply (creates ~25 resources)
terraform apply
# Type "yes" when prompted
```

Then build and push the Docker image separately (see [Build and Push Docker Image](#post-deployment-build-and-push-docker-image)).

### Step 3: Get Your Outputs

After `terraform apply` completes:

```bash
cd infra/terraform

# Application URL
terraform output alb_dns_name
# => http://airisk-alb-123456789.us-east-1.elb.amazonaws.com

# ECR repository URL (for future image pushes)
terraform output ecr_repository_url

# RDS endpoint (for debugging)
terraform output rds_endpoint

# ECS cluster name (for CLI commands)
terraform output ecs_cluster_name
```

### What Terraform Creates

| Resource | Name | Details |
|----------|------|---------|
| VPC | `airisk-vpc` | 10.0.0.0/16, DNS enabled |
| Public Subnets (2) | `airisk-public-0/1` | For ALB + ECS tasks |
| Private Subnets (2) | `airisk-private-0/1` | For RDS only |
| Internet Gateway | `airisk-igw` | Public internet access |
| Security Group | `airisk-alb-sg` | HTTP 80/443 from 0.0.0.0/0 |
| Security Group | `airisk-ecs-sg` | Port 8000 from ALB SG only |
| Security Group | `airisk-rds-sg` | Port 5432 from ECS SG only |
| ECR Repository | `airisk-crawler` | Docker image storage |
| RDS Instance | `airisk-postgres` | PostgreSQL 16, db.t3.micro, 20GB |
| Secrets Manager | `airisk/database-url` | DATABASE_URL for ECS |
| ECS Cluster | `airisk-cluster` | Fargate, Container Insights |
| ECS Task Def | `airisk-web` | 0.5 vCPU, 1 GB |
| ECS Task Def | `airisk-worker` | 2 vCPU, 8 GB |
| ECS Task Def | `airisk-discovery` | 0.5 vCPU, 1 GB |
| ECS Service | `airisk-web` | Behind ALB, 1 task |
| ECS Service | `airisk-worker` | No LB, 1 task |
| ECS Service | `airisk-discovery` | No LB, 1 task |
| ALB | `airisk-alb` | Internet-facing, HTTP :80 |
| Target Group | `airisk-web-tg` | IP type, health check /health |
| CloudWatch Logs | `/ecs/airisk` | 30-day retention |
| IAM Roles | execution + task | ECR pull, secrets, Bedrock access |

---

## Option B: Manual Deployment (AWS Console)

Use this approach if you prefer clicking through the AWS Console or cannot install Terraform.

### Step 1: Create VPC

**VPC Console -> Create VPC -> "VPC and more"**

| Setting | Value |
|---------|-------|
| Name tag | `airisk` |
| IPv4 CIDR | `10.0.0.0/16` |
| Availability Zones | 2 |
| Public subnets | 2 |
| Private subnets | 2 |
| NAT gateways | 0 (None) |
| DNS hostnames | Enabled |

**After creation, verify routes:**
- Public route table: `0.0.0.0/0 -> igw-xxxx` (Internet Gateway)
- Private route table: local routes only

### Step 2: Create Security Groups

Create 3 security groups in the VPC you just created:

**A) `alb-sg` (Application Load Balancer)**
| Direction | Port | Source | Description |
|-----------|------|--------|-------------|
| Inbound | 80 | 0.0.0.0/0 | HTTP |
| Inbound | 443 | 0.0.0.0/0 | HTTPS (optional) |
| Outbound | All | 0.0.0.0/0 | Allow all |

**B) `ecs-tasks-sg` (ECS Tasks)**
| Direction | Port | Source | Description |
|-----------|------|--------|-------------|
| Inbound | 8000 | `alb-sg` | From ALB only |
| Outbound | All | 0.0.0.0/0 | Allow all |

**C) `rds-sg` (RDS Database)**
| Direction | Port | Source | Description |
|-----------|------|--------|-------------|
| Inbound | 5432 | `ecs-tasks-sg` | From ECS only |
| Outbound | All | 0.0.0.0/0 | Allow all |

### Step 3: Create RDS PostgreSQL

**A) Create DB Subnet Group first:**
- **RDS Console -> Subnet groups -> Create**
- Name: `airisk-db-subnet-group`
- VPC: your VPC
- Subnets: select **only the 2 private subnets**

**B) Create RDS Instance:**

| Setting | Value |
|---------|-------|
| Engine | PostgreSQL 16 |
| Template | Dev/Test |
| DB identifier | `airisk-postgres` |
| Master username | `airisk_admin` |
| Master password | *(store securely)* |
| Instance class | `db.t3.micro` |
| Storage | 20 GB gp3 |
| VPC | your VPC |
| Subnet group | `airisk-db-subnet-group` |
| Public access | No |
| Security group | `rds-sg` |
| Initial database | `airisk_db` |
| Deletion protection | Disabled (enable for production) |

**C) Store DATABASE_URL in Secrets Manager:**
- **Secrets Manager -> Store a new secret**
- Secret type: Other
- Key: `DATABASE_URL`
- Value: `postgresql://airisk_admin:YOUR_PASSWORD@YOUR_RDS_ENDPOINT:5432/airisk_db`
- Secret name: `airisk/database-url`

### Step 4: Create ECR Repository

```bash
aws ecr create-repository --repository-name airisk-crawler --region us-east-1
```

### Step 5: Create ECS Cluster

**ECS Console -> Create Cluster**
- Name: `airisk-cluster`
- Infrastructure: AWS Fargate

### Step 6: Create IAM Roles

**A) ECS Task Execution Role** (`airisk-ecs-execution`):
- Trusted entity: `ecs-tasks.amazonaws.com`
- Attach policy: `AmazonECSTaskExecutionRolePolicy`
- Add inline policy for Secrets Manager access to `airisk/database-url`

**B) ECS Task Role** (`airisk-ecs-task`):
- Trusted entity: `ecs-tasks.amazonaws.com`
- Add inline policy for Bedrock (if using Bedrock):
  ```json
  {
    "Effect": "Allow",
    "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
    "Resource": ["arn:aws:bedrock:us-east-1::foundation-model/*"]
  }
  ```

### Step 7: Create Task Definitions

**Web Task Definition** (`airisk-web`):
| Setting | Value |
|---------|-------|
| Launch type | Fargate |
| CPU | 512 (0.5 vCPU) |
| Memory | 1024 MB |
| Execution role | `airisk-ecs-execution` |
| Task role | `airisk-ecs-task` |
| Container name | `web` |
| Image | `<ACCOUNT>.dkr.ecr.us-east-1.amazonaws.com/airisk-crawler:latest` |
| Port mappings | 8000 |
| Command | `uvicorn,app.main:app,--host,0.0.0.0,--port,8000` |
| Secret: DATABASE_URL | from Secrets Manager ARN |
| Env: USE_BEDROCK | `true` |
| Env: BEDROCK_MODEL | `claude-3-5-haiku` |
| Env: AWS_REGION | `us-east-1` |
| Log group | `/ecs/airisk-web` |

**Worker Task Definition** (`airisk-worker`):
| Setting | Value |
|---------|-------|
| CPU | 2048 (2 vCPU) |
| Memory | 8192 MB (8 GB) |
| Container name | `worker` |
| Command | `sh,-c,python app/preload_model.py && python app/workers/worker_service.py` |
| Env: FORCE_CPU | `true` |
| *(same secrets and other env vars as web)* |
| Log group | `/ecs/airisk-worker` |

**Discovery Task Definition** (`airisk-discovery`):
| Setting | Value |
|---------|-------|
| CPU | 512 |
| Memory | 1024 MB |
| Container name | `discovery` |
| Command | `python,app/workers/discovery_service.py` |
| Env: AUTO_INGEST_INTERVAL_MIN | `30` |
| Env: AUTO_INGEST_MAX_PER_CYCLE | `10` |
| *(same secrets and other env vars as web)* |
| Log group | `/ecs/airisk-discovery` |

### Step 8: Create ALB and Target Group

**A) Create Target Group:**
| Setting | Value |
|---------|-------|
| Name | `airisk-web-tg` |
| Target type | IP |
| Protocol | HTTP |
| Port | 8000 |
| VPC | your VPC |
| Health check path | `/health` |
| Health check interval | 30s |
| Healthy threshold | 2 |
| Unhealthy threshold | 5 |

**B) Create ALB:**
| Setting | Value |
|---------|-------|
| Name | `airisk-alb` |
| Scheme | Internet-facing |
| Subnets | both public subnets |
| Security group | `alb-sg` |
| Listener | HTTP :80 -> forward to `airisk-web-tg` |

### Step 9: Create ECS Services

**Web Service:**
| Setting | Value |
|---------|-------|
| Task definition | `airisk-web` |
| Service name | `airisk-web` |
| Tasks | 1 |
| Subnets | public subnets |
| Security group | `ecs-tasks-sg` |
| Auto-assign public IP | Enabled |
| Load balancer | `airisk-alb` -> `airisk-web-tg` |
| Health check grace period | 600s |

**Worker Service:**
| Setting | Value |
|---------|-------|
| Task definition | `airisk-worker` |
| Service name | `airisk-worker` |
| Tasks | 1 |
| Load balancer | None |

**Discovery Service:**
| Setting | Value |
|---------|-------|
| Task definition | `airisk-discovery` |
| Service name | `airisk-discovery` |
| Tasks | 1 |
| Load balancer | None |

---

## Post-Deployment: Build and Push Docker Image

If you used `./infra/deploy.sh apply`, this was handled automatically. Otherwise, follow these steps:

```bash
# 1. Build the image (must be linux/amd64 for Fargate)
docker build --platform linux/amd64 -t ai-risk-crawler .

# 2. Get your ECR repository URL
# If using Terraform:
ECR_URL=$(cd infra/terraform && terraform output -raw ecr_repository_url)
# Or manually:
ECR_URL=<ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/airisk-crawler

# 3. Authenticate Docker to ECR
aws ecr get-login-password --region us-east-1 | \
  docker login --username AWS --password-stdin "$ECR_URL"

# 4. Tag and push
docker tag ai-risk-crawler:latest "$ECR_URL:latest"
docker push "$ECR_URL:latest"

# 5. Force ECS to pull the new image
aws ecs update-service --cluster airisk-cluster --service airisk-web --force-new-deployment --region us-east-1
aws ecs update-service --cluster airisk-cluster --service airisk-worker --force-new-deployment --region us-east-1
aws ecs update-service --cluster airisk-cluster --service airisk-discovery --force-new-deployment --region us-east-1
```

---

## Verification and Testing

### 1. Check Service Health

```bash
# Get your ALB URL
ALB_URL=$(cd infra/terraform && terraform output -raw alb_dns_name)

# Basic health check (should return {"status": "healthy"})
curl "$ALB_URL/health"

# Database connectivity check
curl "$ALB_URL/health/ready"

# Detailed system status
curl "$ALB_URL/health/detailed"
```

### 2. Check ECS Services

```bash
# List services and their status
aws ecs list-services --cluster airisk-cluster --region us-east-1

# Check each service
aws ecs describe-services --cluster airisk-cluster \
  --services airisk-web airisk-worker airisk-discovery \
  --region us-east-1 \
  --query 'services[].{name:serviceName,status:status,running:runningCount,desired:desiredCount}'
```

**Expected output:**
```json
[
  {"name": "airisk-web",       "status": "ACTIVE", "running": 1, "desired": 1},
  {"name": "airisk-worker",    "status": "ACTIVE", "running": 1, "desired": 1},
  {"name": "airisk-discovery", "status": "ACTIVE", "running": 1, "desired": 1}
]
```

### 3. Check ALB Target Health

```bash
# Get target group ARN
TG_ARN=$(aws elbv2 describe-target-groups --names airisk-web-tg --region us-east-1 \
  --query 'TargetGroups[0].TargetGroupArn' --output text)

# Check target health
aws elbv2 describe-target-health --target-group-arn "$TG_ARN" --region us-east-1
```

Targets should show `"State": "healthy"`.

### 4. Check CloudWatch Logs

```bash
# Tail web service logs
aws logs tail /ecs/airisk --follow --region us-east-1

# Or check specific log streams in the AWS Console:
# CloudWatch -> Log groups -> /ecs/airisk
```

**What to look for:**
- Startup messages: "Creating database tables", "Startup complete"
- Health check responses: "http GET /health 200"
- Worker: "Polling for jobs..." or "Processing job..."
- Discovery: "Scanning RSS feeds..."

### 5. End-to-End Test

```bash
ALB_URL=$(cd infra/terraform && terraform output -raw alb_dns_name)

# Submit a test URL for ingestion
curl -X POST "$ALB_URL/ingest/url?url=https://arxiv.org/abs/2306.12001"

# Check the API docs
open "$ALB_URL/docs"

# View the dashboard
open "$ALB_URL/dashboard"
```

---

## Day-to-Day Operations

### Deploying Code Updates

After making code changes:

```bash
# Rebuild and push image
docker build --platform linux/amd64 -t ai-risk-crawler .
ECR_URL=$(cd infra/terraform && terraform output -raw ecr_repository_url)
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin "$ECR_URL"
docker tag ai-risk-crawler:latest "$ECR_URL:latest"
docker push "$ECR_URL:latest"

# Force all services to pull the new image
aws ecs update-service --cluster airisk-cluster --service airisk-web --force-new-deployment --region us-east-1
aws ecs update-service --cluster airisk-cluster --service airisk-worker --force-new-deployment --region us-east-1
aws ecs update-service --cluster airisk-cluster --service airisk-discovery --force-new-deployment --region us-east-1
```

Or use the deploy script:

```bash
./infra/deploy.sh apply
```

### Scaling

```bash
# Horizontal: increase web task count
aws ecs update-service --cluster airisk-cluster --service airisk-web \
  --desired-count 2 --region us-east-1

# Vertical: update Terraform variables and apply
# Edit infra/terraform/terraform.tfvars:
#   worker_cpu    = 4096
#   worker_memory = 16384
cd infra/terraform && terraform apply
```

### Viewing Logs

```bash
# Real-time log tailing
aws logs tail /ecs/airisk --follow --region us-east-1

# Filter for errors
aws logs filter-log-events --log-group-name /ecs/airisk \
  --filter-pattern "ERROR" --region us-east-1
```

### Database Access

RDS is in private subnets (no direct access). To connect for debugging:

```bash
# Option 1: ECS Exec (run a shell in a running task)
TASK_ID=$(aws ecs list-tasks --cluster airisk-cluster --service-name airisk-web \
  --query 'taskArns[0]' --output text --region us-east-1)
aws ecs execute-command --cluster airisk-cluster --task "$TASK_ID" \
  --container web --interactive --command "/bin/bash" --region us-east-1

# Then inside the container:
python -c "from app.db import engine; print(engine.url)"
```

### Rollback

```bash
# List task definition revisions
aws ecs list-task-definitions --family-prefix airisk-web --region us-east-1

# Roll back to a previous revision
aws ecs update-service --cluster airisk-cluster --service airisk-web \
  --task-definition airisk-web:3 --region us-east-1
```

---

## Troubleshooting

### Tasks Keep Stopping / Restarting

```bash
# Check stopped task reason
aws ecs describe-tasks --cluster airisk-cluster \
  --tasks $(aws ecs list-tasks --cluster airisk-cluster --desired-status STOPPED \
    --query 'taskArns[0]' --output text --region us-east-1) \
  --region us-east-1 --query 'tasks[0].{reason:stoppedReason,exitCode:containers[0].exitCode}'
```

**Common causes:**
| Symptom | Cause | Fix |
|---------|-------|-----|
| Exit code 137 | Out of memory | Increase `worker_memory` in tfvars |
| Exit code 1 | Application error | Check CloudWatch logs |
| "CannotPullContainerError" | ECR auth expired | Re-push image, check IAM |
| "ResourceInitializationError" | Secret not found | Verify Secrets Manager ARN |

### Health Checks Failing

| Check | Fix |
|-------|-----|
| ALB targets "unhealthy" | Increase health check grace period (600s for ML apps) |
| `/health` returns 503 | Check database connectivity (RDS security group) |
| Connection refused on 8000 | Verify ECS security group allows ALB inbound |

### Tasks Can't Reach Internet

- Verify public subnets have a route to the Internet Gateway (`0.0.0.0/0 -> igw-xxxx`)
- Verify ECS tasks have "auto-assign public IP" enabled
- Check security group outbound rules allow all traffic

### Database Connection Issues

- Verify RDS security group allows inbound from ECS security group on port 5432
- Verify the DATABASE_URL secret matches the actual RDS endpoint
- Check RDS is in the correct subnet group (private subnets)

---

## Cost Breakdown

Monthly costs for the default configuration (us-east-1, 24/7 operation):

| Service | Configuration | Cost/month |
|---------|--------------|------------|
| **ECS Fargate - Web** | 0.5 vCPU, 1 GB | ~$22 |
| **ECS Fargate - Worker** | 2 vCPU, 8 GB | ~$84 |
| **ECS Fargate - Discovery** | 0.5 vCPU, 1 GB | ~$22 |
| **RDS PostgreSQL** | db.t3.micro, 20 GB | ~$15 |
| **Application Load Balancer** | Fixed + LCU | ~$18 |
| **ECR** | Image storage | ~$1 |
| **Secrets Manager** | 1 secret | ~$0.50 |
| **CloudWatch Logs** | ~2-5 GB/month | ~$5 |
| **Networking** | Data transfer | ~$5 |
| **Total** | | **~$173/month** |

**Cost optimization options:**
- **Fargate Spot for the worker is now ON by default** (~70% discount): saves ~$59/month. Toggle with `use_spot_for_worker = false` in `terraform.tfvars`.
- **Worker is automatically right-sized for Bedrock**: When `use_bedrock = true`, the worker is downsized to 1 vCPU / 2 GB (saves ~$42/month). Override with explicit `worker_cpu`/`worker_memory` if needed.
- Run worker only during business hours (8h/day): saves ~$56/month
- Use `db.t4g.micro` (Graviton) for RDS: ~10% savings

With both default optimizations applied (Spot + Bedrock sizing), the worker drops from ~$84/month to ~$13/month.

---

## Teardown

### Terraform (automated)

```bash
# Destroy all resources
cd infra/terraform
terraform destroy
# Type "yes" when prompted

# Or use the deploy script
./infra/deploy.sh destroy
```

### Manual (if deployed via console)

Delete in this order to avoid dependency errors:
1. ECS Services (set desired count to 0, then delete)
2. ECS Task Definitions (deregister all revisions)
3. ECS Cluster
4. ALB + Target Group + Listener
5. RDS Instance (disable deletion protection first)
6. DB Subnet Group
7. ECR Repository
8. Secrets Manager secret
9. Security Groups (delete in order: `rds-sg`, `ecs-tasks-sg`, `alb-sg`)
10. VPC (will delete subnets, route tables, IGW)
11. IAM Roles
12. CloudWatch Log Groups

---

## LLM Configuration Options

The crawler supports multiple LLM backends. Configure via environment variables in `terraform.tfvars`:

| Backend | Variables | Cost | Notes |
|---------|-----------|------|-------|
| **AWS Bedrock** (recommended) | `use_bedrock=true`, `bedrock_model=claude-3-5-haiku` | ~$0.80/M input tokens | Serverless, no infra. Requires Bedrock access in your region. |
| **Local (CPU)** | `use_bedrock=false`, `local_model_id=Qwen/Qwen2.5-1.5B-Instruct` | $0 (just compute) | Model downloads at container start (~20-30s). 3-6 tokens/sec on 2 vCPU. |
| **OpenAI** | Set `OPENAI_API_KEY` in Secrets Manager | Varies | Requires API key. Add as additional secret in ECS task definition. |
| **SageMaker** | Set `USE_SAGEMAKER=true`, `SAGEMAKER_ENDPOINT_NAME` | ~$1.52/hr (ml.g5.2xlarge) | Requires separate SageMaker endpoint deployment. |

To switch LLM backends after deployment, update the environment variables in the ECS task definitions and force a new deployment.

---

## Production Hardening Features

The Terraform configuration now ships with several production-ready features that are off-by-default to keep the dev experience simple. Toggle them via `terraform.tfvars`.

### HTTPS / TLS

By default the ALB serves HTTP on port 80. To enable HTTPS:

1. Create or import an ACM certificate in the same region as your ALB.
2. Set in `terraform.tfvars`:
   ```hcl
   certificate_arn = "arn:aws:acm:us-east-1:123456789012:certificate/abc-123"
   ```
3. `terraform apply` will add an HTTPS:443 listener and redirect HTTP -> HTTPS automatically.

### CloudWatch Alarms + SNS

Alarms for ALB (unhealthy hosts, 5xx), ECS (CPU/memory), and RDS (CPU, storage, connections) are created automatically. To receive email notifications, add to `terraform.tfvars`:

```hcl
alarm_email = "ops@example.com"
```

You'll receive an SNS subscription confirmation email; click the link to start receiving alerts.

### Auto-Scaling

Off by default. To enable:

```hcl
enable_autoscaling = true
web_max_count      = 4
worker_max_count   = 2
```

The web service scales on CPU (target 70%) and ALB request count (target 1000 req/target). The worker scales on CPU (target 75%).

### RDS Multi-AZ

Off by default (single-AZ). For production:

```hcl
enable_multi_az = true
```

This roughly doubles RDS cost but provides automatic failover.

### ECS Deployment Circuit Breakers

Enabled by default. If a new task definition fails to stabilize, ECS automatically rolls back to the previous version. No configuration needed.

### ECS Exec (debugging)

Enabled by default for the web service. Shell into a running container with:

```bash
TASK=$(aws ecs list-tasks --cluster airisk-cluster --service-name airisk-web --query 'taskArns[0]' --output text)
aws ecs execute-command --cluster airisk-cluster --task $TASK --container web --interactive --command /bin/bash
```

### GitHub Actions CI/CD

Two workflows are provided in `.github/workflows/`:

- **`ci.yml`** runs on every PR: pytest, client lint, terraform validate/fmt, Docker build (no push)
- **`deploy.yml`** runs on push to `main`: builds image, pushes to ECR, forces ECS rolling deploy, waits for stability, smoke-tests `/health`

Required secret: `AWS_DEPLOY_ROLE_ARN` (an IAM role assumable via GitHub OIDC). Set up the OIDC provider once per AWS account:

```bash
# 1. Create the OIDC provider for github.com
aws iam create-open-id-connect-provider \
  --url https://token.actions.githubusercontent.com \
  --client-id-list sts.amazonaws.com \
  --thumbprint-list 6938fd4d98bab03faadb97b34396831e3780aea1

# 2. Create an IAM role with a trust policy scoped to your repo
# 3. Attach permissions: ECR push, ECS update-service, ELB describe
# 4. Add the role ARN to GitHub repo secrets as AWS_DEPLOY_ROLE_ARN
```

### Terraform Remote State

Local state is fine for solo development but risky for teams. To migrate to S3 + DynamoDB locking, follow the bootstrap instructions in `infra/terraform/backend.tf`.

### Scheduled Discovery (cost optimization)

The discovery service can be converted to a scheduled ECS task instead of an always-on service. The application supports this via the `RUN_ONCE=true` environment variable. To use:

1. Set `RUN_ONCE=true` in the discovery task definition
2. Replace `aws_ecs_service.discovery` with an `aws_cloudwatch_event_rule` + `aws_cloudwatch_event_target` that runs the task every 30 minutes
3. Saves ~$20/month

This conversion isn't enabled by default; see `PIPELINE.md` for the EventBridge + scheduled task pattern.

---

## Quick Reference

```bash
# Deploy everything
./infra/deploy.sh apply

# Get app URL
cd infra/terraform && terraform output alb_dns_name

# Push new code
docker build --platform linux/amd64 -t ai-risk-crawler . && \
docker tag ai-risk-crawler $(cd infra/terraform && terraform output -raw ecr_repository_url):latest && \
docker push $(cd infra/terraform && terraform output -raw ecr_repository_url):latest && \
aws ecs update-service --cluster airisk-cluster --service airisk-web --force-new-deployment --region us-east-1

# Check health
curl $(cd infra/terraform && terraform output -raw alb_dns_name)/health

# Tail logs
aws logs tail /ecs/airisk --follow --region us-east-1

# Tear down
./infra/deploy.sh destroy
```
