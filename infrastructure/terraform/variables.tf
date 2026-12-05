variable "aws_region" {
  description = "Target AWS region (verify AWS IoT Core and ECS/EC2 availability before deploying)"
  type        = string
  default     = "eu-central-1"
}

variable "project_name" {
  description = "Project identifier used for resource naming"
  type        = string
  default     = "esp32-iot"
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)"
  type        = string
  default     = "dev"
}

variable "topic_prefix" {
  description = "MQTT topic prefix shared with ESP32 firmware and Python collector"
  type        = string
  default     = "iot/devices"
}

variable "device_ids" {
  description = "List of ESP32 Thing names to register in AWS IoT Core"
  type        = list(string)
  default     = ["esp32-01", "esp32-02", "esp32-03"]
}
