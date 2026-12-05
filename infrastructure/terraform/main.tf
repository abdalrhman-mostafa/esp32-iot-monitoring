terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# -----------------------------------------------------------------------------
# AWS IoT Core: Thing, Restrictive Policy, and SQS/S3 Ingestion
# NOTE: Do NOT store AWS IAM credentials on the ESP32. Use X.509 mTLS certs.
# -----------------------------------------------------------------------------

resource "aws_iot_thing" "esp32_node" {
  for_each = toset(var.device_ids)
  name     = each.value
}

resource "aws_iot_policy" "esp32_least_privilege" {
  name = "${var.project_name}-${var.environment}-esp32-policy"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["iot:Connect"]
        Resource = "arn:aws:iot:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:client/$${iot:Connection.Thing.ThingName}"
      },
      {
        Effect = "Allow"
        Action = ["iot:Publish"]
        Resource = [
          "arn:aws:iot:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:topic/${var.topic_prefix}/$${iot:Connection.Thing.ThingName}/telemetry",
          "arn:aws:iot:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:topic/${var.topic_prefix}/$${iot:Connection.Thing.ThingName}/status"
        ]
      }
    ]
  })
}

# -----------------------------------------------------------------------------
# SQS Queue for Decoupled Python Telemetry Processing
# -----------------------------------------------------------------------------

resource "aws_sqs_queue" "telemetry_dlq" {
  name                      = "${var.project_name}-${var.environment}-telemetry-dlq"
  message_retention_seconds = 1209600 # 14 days
}

resource "aws_sqs_queue" "telemetry_ingest" {
  name                      = "${var.project_name}-${var.environment}-telemetry-ingest"
  visibility_timeout_seconds = 60
  message_retention_seconds = 345600 # 4 days

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.telemetry_dlq.arn
    maxReceiveCount     = 5
  })
}

# -----------------------------------------------------------------------------
# S3 Bucket for Historical Telemetry Archival
# -----------------------------------------------------------------------------

resource "aws_s3_bucket" "telemetry_archive" {
  bucket = "${var.project_name}-${var.environment}-archive-${data.aws_caller_identity.current.account_id}"
}

resource "aws_s3_bucket_public_access_block" "telemetry_archive" {
  bucket = aws_s3_bucket.telemetry_archive.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# -----------------------------------------------------------------------------
# IAM Role for AWS IoT Topic Rule -> SQS & S3
# -----------------------------------------------------------------------------

resource "aws_iam_role" "iot_rule_role" {
  name = "${var.project_name}-${var.environment}-iot-rule-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "iot.amazonaws.com" }
        Action    = "sts:AssumeRole"
      }
    ]
  })
}

resource "aws_iam_role_policy" "iot_rule_policy" {
  name = "${var.project_name}-${var.environment}-iot-rule-policy"
  role = aws_iam_role.iot_rule_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["sqs:SendMessage"]
        Resource = aws_sqs_queue.telemetry_ingest.arn
      },
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject"]
        Resource = "${aws_s3_bucket.telemetry_archive.arn}/*"
      }
    ]
  })
}

resource "aws_iot_topic_rule" "telemetry_fanout" {
  name        = replace("${var.project_name}_${var.environment}_telemetry_fanout", "-", "_")
  description = "Route ESP32 telemetry to SQS for collector processing and S3 for historical archival"
  enabled     = true
  sql         = "SELECT * FROM '${var.topic_prefix}/+/telemetry'"
  sql_version = "2016-03-23"

  sqs {
    queue_url  = aws_sqs_queue.telemetry_ingest.url
    role_arn   = aws_iam_role.iot_rule_role.arn
    use_base64 = false
  }

  s3 {
    bucket_name = aws_s3_bucket.telemetry_archive.bucket
    key         = "raw/$${topic(3)}/$${timestamp()}.json"
    role_arn    = aws_iam_role.iot_rule_role.arn
  }
}
