# rds.tf — RDS PostgreSQL in private subnets

resource "aws_db_subnet_group" "main" {
  name       = "${var.project_name}-db-subnets"
  subnet_ids = aws_subnet.private[*].id

  tags = { Name = "${var.project_name}-db-subnet-group" }
}

resource "aws_db_instance" "main" {
  identifier     = "${var.project_name}-postgres"
  engine         = "postgres"
  engine_version = "16"
  instance_class = var.db_instance_class

  allocated_storage = 20
  storage_type      = "gp3"
  storage_encrypted = true

  db_name  = var.db_name
  username = var.db_username
  password = var.db_password

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  publicly_accessible    = false

  multi_az = var.enable_multi_az

  performance_insights_enabled = true

  backup_retention_period = 7
  # Take a final snapshot on destroy so we always have a recovery point.
  skip_final_snapshot       = false
  final_snapshot_identifier = "${var.project_name}-final-${formatdate("YYYYMMDDhhmmss", timestamp())}"
  # Prevent accidental `terraform destroy` of the prod DB.
  deletion_protection = true
  # Auto-upgrade patch versions during the maintenance window so CVE fixes
  # land without manual intervention.
  auto_minor_version_upgrade = true
  copy_tags_to_snapshot      = true

  tags = { Name = "${var.project_name}-rds" }

  lifecycle {
    # `final_snapshot_identifier` uses timestamp() which changes every plan;
    # ignore it so plans are stable unless a real attribute drifts.
    ignore_changes = [final_snapshot_identifier]
  }
}

# Store DATABASE_URL in Secrets Manager
resource "aws_secretsmanager_secret" "database_url" {
  name                    = "${var.project_name}/database-url"
  recovery_window_in_days = 0

  tags = { Name = "${var.project_name}-db-secret" }
}

resource "aws_secretsmanager_secret_version" "database_url" {
  secret_id = aws_secretsmanager_secret.database_url.id
  secret_string = jsonencode({
    DATABASE_URL = "postgresql://${var.db_username}:${var.db_password}@${aws_db_instance.main.endpoint}/${var.db_name}"
  })
}
