# main.tf — AI Risk Crawler AWS Infrastructure
# Deploys ECS Fargate + RDS PostgreSQL + ALB

terraform {
  required_version = ">= 1.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "ai-risk-crawler"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
