# Jenkins CI/CD Setup

The `jenkins/Jenkinsfile` runs independently of the `docker-compose.yml` monitoring stack and does **not** deploy to AWS.

## Required Tools on the Jenkins Agent

- `python3` (3.12+) with `venv`
- `docker` CLI (with access to a Docker daemon)
- `trivy` CLI
- `sonar-scanner` (configured in Jenkins Global Tool Configuration as `SonarScanner`)

## Option 1: Local Jenkins Installation

1. Install the **Pipeline**, **JUnit**, and **SonarQube Scanner** plugins in Jenkins.
2. Under **Manage Jenkins -> Tools**, add a SonarQube Scanner installation named `SonarScanner`.
3. Under **Manage Jenkins -> System -> SonarQube servers**, add a server named `SonarQube` with a Jenkins Secret Text credential for the token (never hardcode tokens in `Jenkinsfile`).
4. Ensure the `jenkins` user belongs to the `docker` group (`sudo usermod -aG docker jenkins`).
5. Create a Multibranch Pipeline or Pipeline job pointing to `jenkins/Jenkinsfile`.

## Option 2: Jenkins Running in a Container

If Jenkins runs inside Docker, it is not on the project's `iot_network` by default:
- Mount `/var/run/docker.sock:/var/run/docker.sock` (or use a DinD sidecar) so `docker build` and `trivy image` work.
- If SonarQube also runs in a container, attach both Jenkins and SonarQube to a shared CI network (e.g., `ci_network`) or pass SonarQube's host-accessible URL in Jenkins System Configuration.
- Ensure `trivy` is installed in the Jenkins agent image or run Trivy via `docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:latest image ...`.
