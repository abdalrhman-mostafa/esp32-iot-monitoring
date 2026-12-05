output "iot_policy_name" {
  description = "Name of the least-privilege AWS IoT policy for ESP32 devices"
  value       = aws_iot_policy.esp32_least_privilege.name
}

output "telemetry_sqs_queue_url" {
  description = "SQS queue URL consumed by the Python telemetry processor"
  value       = aws_sqs_queue.telemetry_ingest.url
}

output "telemetry_archive_bucket" {
  description = "S3 bucket storing historical raw telemetry JSON objects"
  value       = aws_s3_bucket.telemetry_archive.bucket
}
