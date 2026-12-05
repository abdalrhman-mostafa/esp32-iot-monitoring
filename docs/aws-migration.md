# Future AWS Architecture & Migration Guide

> **Note:** No AWS resources are deployed in the initial local implementation. This document guides the future cloud migration once physical ESP32 hardware is ready.

## Target AWS Architecture

```text
ESP32 (WiFiClientSecure + X.509 mTLS)
  |
  | MQTT over TLS (Port 8883)
  v
AWS IoT Core
  |
  v
AWS IoT Rules (SELECT * FROM 'iot/devices/+/telemetry')
  |
  +----> Amazon SQS (Decoupled ingestion buffer + DLQ)
  |
  +----> Amazon S3 (Historical raw JSON archive / lifecycle to Glacier)
  |
  v
Python Telemetry Processor (SQS consumer adapter -> MetricsRecorder)
  |
  v
Prometheus + Grafana (ECS Fargate or EC2, or Amazon Managed Service for Prometheus/Grafana)
```

## Security: AWS IoT Core Certificates & Policies

- **Never store AWS IAM access keys or secret keys in ESP32 firmware.**
- Provision a unique X.509 device certificate (`aws_iot_certificate`) per ESP32 Thing, signed by AWS IoT CA or a private CA, and flash the device certificate, private key, and Amazon Root CA 1 onto the ESP32 flash/NVS.
- Attach a restrictive IoT Policy (see `infrastructure/terraform/main.tf`) using `${iot:Connection.Thing.ThingName}` policy variables so `esp32-01` can only connect with `client_id = "esp32-01"` and can only publish to `iot/devices/esp32-01/telemetry` and `iot/devices/esp32-01/status`.

## Compute Trade-offs: ECS Fargate vs. EC2

| Dimension | ECS Fargate | EC2 (e.g. `t4g.small` / `t3.small`) |
|---|---|---|
| **Operational Overhead** | Low — serverless containers, no OS patching. | Higher — requires OS updates, Docker/systemd management, EBS snapshots. |
| **Stateful Monitoring (Prometheus/Grafana)** | Needs EFS (extra cost/latency) for persistent TSDB, or use Amazon Managed Prometheus (AMP) + Managed Grafana (AMG). | Simple local EBS volume (`gp3`) works natively with Prometheus TSDB and Grafana SQLite/Postgres. |
| **Cost at Small Scale (1-10 ESP32s)** | ~\$15–\$35/month for 24/7 tasks + ALB/NAT/EFS overhead. | ~\$12–\$18/month (`t4g.small` ARM64 + 20 GB `gp3` EBS) running Collector + Prometheus + Grafana. |
| **Scaling & Isolation** | Effortless horizontal scaling of stateless SQS-backed telemetry processors. | Manual/ASG scaling; good enough for single-node monitoring. |

**Recommendation:**
- For a **low-cost, low-volume** deployment, a single `t4g.small` EC2 instance (or ECS Fargate for the stateless Python processor paired with AMP/AMG) is practical.
- Because the Python collector separates `MetricsRecorder` from `MQTTTelemetryConsumer`, migrating from Mosquitto to SQS only requires adding an `SQSTelemetryConsumer` adapter that calls the exact same `TelemetryMessage.model_validate()` and `MetricsRecorder.record_telemetry()`.

## Cost Considerations (Estimated Monthly Baseline)

- **AWS IoT Core:** Connectivity + Messaging (per million messages). For 3 devices publishing every 5 seconds (~1.55M messages/month), IoT Core messaging + rules cost is typically ~\$2–\$4/month.
- **SQS:** First 1M requests/month free (Standard queue); ~\$0.40 per million thereafter.
- **S3:** Negligible for JSON telemetry (< \$1/month with lifecycle transition/expiration).
- **Compute & Monitoring:** Dominates cost (~\$12–\$35/month depending on EC2 vs Fargate + NAT Gateway). Avoid a NAT Gateway in dev by using VPC endpoints or public subnets with strict security groups.

## Pre-Deployment Regional Availability Checks

Before running `terraform apply`, verify in your target region (default `eu-central-1`):
1. **AWS IoT Core** endpoint availability (`aws iot describe-endpoint --endpoint-type iot:Data-ATS`).
2. **Amazon ECS Fargate / EC2 Graviton (`t4g`)** instance availability.
3. **Amazon Managed Service for Prometheus / Grafana** availability if choosing managed monitoring over self-hosted containers.
