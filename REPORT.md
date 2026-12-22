# Production-Ready Task Tracker
Jesse Mazariegos | SDI 4213-980

## Architecture

```mermaid
flowchart TD
  G[GitHub PR / main push] --> T[Lint and unit tests]
  T --> B[Build amd64 + arm64]
  B --> V[Trivy scan and critical gate]
  V -->|Main only if checks pass| R[GHCR: commit SHA]
  subgraph K[Minikube Kubernetes cluster]
    S[ClusterIP: task-tracker]
    A1[Flask replica 1]
    A2[Flask replica 2]
    RS[ClusterIP: redis]
    DB[Redis pod]
    P[(Redis PVC)]
    C[ConfigMap]
    Q[Secret]
    S --> A1
    S --> A2
    A1 --> RS
    A2 --> RS
    RS --> DB
    DB --> P
    C --> A1
    C --> A2
    Q --> A1
    Q --> A2
    Q --> DB
  end
  R --> A1
  R --> A2
  H[Client via port-forward] --> S
```

The Flask application accepts task entries and reads them from Redis. Both application replicas are stateless and access Redis through the same internal Service. The app's liveness endpoint only checks if the process responds, while the readiness endpoint checks connectivity to Redis.

## Engineering decisions

- I kept the application small to focus on the deployment workflow. Flask and Gunicorn provide a Python application and production HTTP server.
- The Python slim Debian image avoids the extra software of a full development image. A multi-stage build installs dependencies separately and copies only the runtime files. The app runs as UID 10001 rather than root.
- The pipeline tests and scans both Apple Silicon and x86-64 images before publishing a commit-SHA tag. Critical vulnerabilities are a blocking gate, not just a warning.
- Non-sensitive connection settings are in a ConfigMap. The Redis password is generated locally and stored in a Kubernetes Secret; the repository contains only a placeholder template. Base64 is not encryption.
- Redis uses append-only persistence on a 1 GiB PVC. A single Redis replica was chosen for simplicity; persistence across replacement is not the same as database high availability.
- The application has two replicas and explicit CPU/memory requests and limits. Readiness prevents requests being routed to an unready app.

## Verification and operations

Complete this section after running the project. Do not submit the placeholders.

- Local tests: [actual test count, outcome, screenshot 02]
- CI gate: [failed PR/run link, failure reason, skipped image job; screenshot 06]
- Final CI/scan: [successful run, critical count and published SHA; screenshots 05, 07, 08]
- Availability and self-healing: [pod name before/after, total request outcomes, recovered replica count; screenshots 14–15]
- Data persistence: [Redis pod before/after and matching task record, PVC status; screenshots 13 and 16]
- Operational troubleshooting: [what was inspected, relevant log or Events message, actual interpretation/action; screenshot 17]
- Cluster version: [actual Minikube and Kubernetes versions]
