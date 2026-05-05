# backend.tf — Terraform remote state (commented out by default)
#
# By default, Terraform stores state locally in terraform.tfstate. This is
# convenient but risky: losing the file orphans your infrastructure, and two
# people running `terraform apply` simultaneously can corrupt state.
#
# Uncomment the block below to use an S3 + DynamoDB remote backend.
# REQUIRED: Run the bootstrap commands first (Terraform cannot create the
# backend storage it depends on).
#
# Bootstrap (run once per AWS account):
#
#   AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
#   REGION=us-east-1
#
#   # 1. Create the S3 bucket for state (with versioning + encryption)
#   aws s3api create-bucket \
#     --bucket airisk-tfstate-${AWS_ACCOUNT_ID} \
#     --region $REGION
#
#   aws s3api put-bucket-versioning \
#     --bucket airisk-tfstate-${AWS_ACCOUNT_ID} \
#     --versioning-configuration Status=Enabled
#
#   aws s3api put-bucket-encryption \
#     --bucket airisk-tfstate-${AWS_ACCOUNT_ID} \
#     --server-side-encryption-configuration \
#       '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
#
#   aws s3api put-public-access-block \
#     --bucket airisk-tfstate-${AWS_ACCOUNT_ID} \
#     --public-access-block-configuration \
#       BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
#
#   # 2. Create the DynamoDB table for state locking
#   aws dynamodb create-table \
#     --table-name airisk-terraform-locks \
#     --attribute-definitions AttributeName=LockID,AttributeType=S \
#     --key-schema AttributeName=LockID,KeyType=HASH \
#     --billing-mode PAY_PER_REQUEST \
#     --region $REGION
#
#   # 3. Update the bucket name below, uncomment the backend block, then:
#   terraform init -migrate-state
#
# terraform {
#   backend "s3" {
#     bucket         = "airisk-tfstate-CHANGE_ME"  # Replace with your bucket
#     key            = "prod/terraform.tfstate"
#     region         = "us-east-1"
#     dynamodb_table = "airisk-terraform-locks"
#     encrypt        = true
#   }
# }
