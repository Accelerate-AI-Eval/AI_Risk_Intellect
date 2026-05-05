# outputs.tf — Deployment outputs

output "alb_dns_name" {
  description = "Application URL (ALB DNS name)"
  value       = "http://${aws_lb.main.dns_name}"
}

output "ecr_repository_url" {
  description = "ECR repository URL for pushing Docker images"
  value       = aws_ecr_repository.app.repository_url
}

output "rds_endpoint" {
  description = "RDS PostgreSQL endpoint"
  value       = aws_db_instance.main.endpoint
}

output "ecs_cluster_name" {
  description = "ECS cluster name"
  value       = aws_ecs_cluster.main.name
}

output "vpc_id" {
  description = "VPC ID"
  value       = aws_vpc.main.id
}

output "alarm_topic_arn" {
  description = "SNS topic ARN for CloudWatch alarm notifications"
  value       = aws_sns_topic.alarms.arn
}

output "worker_capacity_provider" {
  description = "Capacity provider used for the worker service"
  value       = var.use_spot_for_worker ? "FARGATE_SPOT" : "FARGATE"
}

output "https_enabled" {
  description = "Whether HTTPS is enabled on the ALB"
  value       = var.certificate_arn != ""
}
