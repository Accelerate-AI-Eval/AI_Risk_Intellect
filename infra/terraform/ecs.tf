# ecs.tf — ECS Cluster, Task Definitions, Services, IAM

# --- CloudWatch Log Group ---

resource "aws_cloudwatch_log_group" "ecs" {
  name              = "/ecs/${var.project_name}"
  retention_in_days = 30

  tags = { Name = "${var.project_name}-logs" }
}

# --- ECS Cluster ---

resource "aws_ecs_cluster" "main" {
  name = "${var.project_name}-cluster"

  setting {
    name  = "containerInsights"
    value = "enabled"
  }

  configuration {
    execute_command_configuration {
      logging = "OVERRIDE"
      log_configuration {
        cloud_watch_log_group_name = aws_cloudwatch_log_group.ecs.name
      }
    }
  }

  tags = { Name = "${var.project_name}-cluster" }
}

resource "aws_ecs_cluster_capacity_providers" "main" {
  cluster_name       = aws_ecs_cluster.main.name
  capacity_providers = ["FARGATE", "FARGATE_SPOT"]

  default_capacity_provider_strategy {
    capacity_provider = "FARGATE"
    weight            = 1
  }
}

# --- IAM Roles ---

# ECS Task Execution Role (pulling images, reading secrets, writing logs)
resource "aws_iam_role" "ecs_execution" {
  name = "${var.project_name}-ecs-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ecs_execution" {
  role       = aws_iam_role.ecs_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "ecs_execution_secrets" {
  name = "${var.project_name}-secrets-access"
  role = aws_iam_role.ecs_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = [aws_secretsmanager_secret.database_url.arn]
    }]
  })
}

# ECS Task Role (application permissions — Bedrock, etc.)
resource "aws_iam_role" "ecs_task" {
  name = "${var.project_name}-ecs-task"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "ecs_exec" {
  name = "${var.project_name}-ecs-exec"
  role = aws_iam_role.ecs_task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "ssmmessages:CreateControlChannel",
        "ssmmessages:CreateDataChannel",
        "ssmmessages:OpenControlChannel",
        "ssmmessages:OpenDataChannel"
      ]
      Resource = "*"
    }]
  })
}

resource "aws_iam_role_policy" "bedrock_access" {
  count = var.use_bedrock ? 1 : 0
  name  = "${var.project_name}-bedrock-access"
  role  = aws_iam_role.ecs_task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream"
      ]
      Resource = ["arn:aws:bedrock:${var.aws_region}::foundation-model/anthropic.claude-*"]
    }]
  })
}

# --- Task Definitions ---

# Shared environment variables and conditional sizing
locals {
  # Worker sizing is now controlled exclusively by var.worker_cpu /
  # var.worker_memory. The old Bedrock-aware auto-downsize was safe when the
  # worker only did an outbound Bedrock call per job, but the agentic pipeline
  # (triage/router/critic + 5 in-process validators + tool-use message history)
  # adds real CPU and memory pressure that 1 vCPU / 2 GB cannot absorb under
  # load. Current default is 2 vCPU / 4 GB (see variables.tf worker_memory).
  worker_cpu_effective    = var.worker_cpu
  worker_memory_effective = var.worker_memory

  common_env = [
    { name = "PYTHONPATH", value = "/app" },
    { name = "MODEL_CACHE_DIR", value = "/app/models" },
    { name = "PYTHONUNBUFFERED", value = "1" },
    { name = "USE_BEDROCK", value = tostring(var.use_bedrock) },
    { name = "BEDROCK_MODEL", value = var.bedrock_model },
    { name = "AWS_REGION", value = var.aws_region },
    { name = "LOCAL_MODEL_ID", value = var.local_model_id },
    { name = "FORCE_CPU", value = "true" },
  ]

  common_secrets = [
    {
      name      = "DATABASE_URL"
      valueFrom = "${aws_secretsmanager_secret.database_url.arn}:DATABASE_URL::"
    }
  ]

  log_config = {
    logDriver = "awslogs"
    options = {
      "awslogs-group"         = aws_cloudwatch_log_group.ecs.name
      "awslogs-region"        = var.aws_region
      "awslogs-stream-prefix" = "ecs"
    }
  }
}

# Web Task Definition
resource "aws_ecs_task_definition" "web" {
  family                   = "${var.project_name}-web"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = var.web_cpu
  memory                   = var.web_memory
  execution_role_arn       = aws_iam_role.ecs_execution.arn
  task_role_arn            = aws_iam_role.ecs_task.arn

  container_definitions = jsonencode([{
    name      = "web"
    image     = "${aws_ecr_repository.app.repository_url}:${var.image_tag}"
    essential = true

    portMappings = [{ containerPort = 8000, protocol = "tcp" }]

    command = ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

    environment = concat(local.common_env, [
      { name = "CORS_ORIGINS", value = "http://${aws_lb.main.dns_name}" },
    ])
    secrets = local.common_secrets

    logConfiguration = local.log_config

    healthCheck = {
      command     = ["CMD-SHELL", "curl -f http://localhost:8000/health || exit 1"]
      interval    = 30
      timeout     = 10
      retries     = 3
      startPeriod = 30
    }
  }])
}

# Worker Task Definition
resource "aws_ecs_task_definition" "worker" {
  family                   = "${var.project_name}-worker"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = local.worker_cpu_effective
  memory                   = local.worker_memory_effective
  execution_role_arn       = aws_iam_role.ecs_execution.arn
  task_role_arn            = aws_iam_role.ecs_task.arn

  container_definitions = jsonencode([{
    name      = "worker"
    image     = "${aws_ecr_repository.app.repository_url}:${var.image_tag}"
    essential = true

    command = ["sh", "-c", "python app/preload_model.py && python app/workers/worker_service.py"]

    environment = local.common_env
    secrets     = local.common_secrets

    logConfiguration = local.log_config

    healthCheck = {
      command     = ["CMD-SHELL", "pgrep -f worker_service || exit 1"]
      interval    = 60
      timeout     = 10
      retries     = 3
      startPeriod = 120
    }
  }])
}

# Discovery Task Definition
resource "aws_ecs_task_definition" "discovery" {
  family                   = "${var.project_name}-discovery"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = var.discovery_cpu
  memory                   = var.discovery_memory
  execution_role_arn       = aws_iam_role.ecs_execution.arn
  task_role_arn            = aws_iam_role.ecs_task.arn

  container_definitions = jsonencode([{
    name      = "discovery"
    image     = "${aws_ecr_repository.app.repository_url}:${var.image_tag}"
    essential = true

    command = ["python", "app/workers/discovery_service.py"]

    environment = concat(local.common_env, [
      { name = "AUTO_INGEST_INTERVAL_MIN", value = "30" },
      { name = "AUTO_INGEST_MAX_PER_CYCLE", value = "10" },
    ])
    secrets = local.common_secrets

    logConfiguration = local.log_config

    healthCheck = {
      command     = ["CMD-SHELL", "pgrep -f discovery_service || exit 1"]
      interval    = 60
      timeout     = 10
      retries     = 3
      startPeriod = 60
    }
  }])
}

# --- ECS Services ---

resource "aws_ecs_service" "web" {
  name            = "${var.project_name}-web"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.web.arn
  desired_count   = var.web_desired_count
  launch_type     = "FARGATE"

  enable_execute_command = true

  health_check_grace_period_seconds = 600

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets          = aws_subnet.public[*].id
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.web.arn
    container_name   = "web"
    container_port   = 8000
  }

  depends_on = [aws_lb_listener.http]
}

resource "aws_ecs_service" "worker" {
  name            = "${var.project_name}-worker"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.worker.arn
  desired_count   = var.worker_desired_count

  capacity_provider_strategy {
    capacity_provider = var.use_spot_for_worker ? "FARGATE_SPOT" : "FARGATE"
    weight            = 1
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets          = aws_subnet.public[*].id
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }
}

resource "aws_ecs_service" "discovery" {
  name            = "${var.project_name}-discovery"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.discovery.arn
  desired_count   = var.discovery_desired_count
  launch_type     = "FARGATE"

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets          = aws_subnet.public[*].id
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }
}
