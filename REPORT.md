# Task Tracker deployment and recovery
Jesse Mazariegos | SDI 4213-980 | Fall 2026

I used a task tracker so I could follow the same records through two different failures. When I deleted one application pod, the service kept answering the requests I sampled. When I deleted the Redis pod, both saved tasks were still there after Redis came back.

## Architecture

```mermaid
flowchart TD
  G[GitHub pull request or main push] --> T[Ruff and pytest]
  T --> B[Build AMD64 and ARM64 images]
  B --> V[Trivy critical vulnerability check]
  V -->|Successful main push| R[GHCR image tagged by commit SHA]
  L[Local Docker build] -->|Minikube image load| D
  R -.->|Alternative deployment| D
  subgraph K[Minikube]
    D[Task Tracker Deployment] --> A[Flask pod A]
    D --> B2[Flask pod B]
    S[Task Tracker ClusterIP port 80] --> A
    S --> B2
    A --> RS[Redis ClusterIP port 6379]
    B2 --> RS
    RS --> DB[Redis with append-only logging]
    DB --> P[(redis-data PVC 1 GiB)]
  end
  Q[In-cluster availability probe] --> S
  H[Host port 8080] -->|Port-forward to a selected pod| A
```

## Engineering decisions

I used Minikube v1.39.0 with the Docker driver and Kubernetes v1.37.0. I loaded the local image, `task-tracker:1.0.0`, into Minikube. The pipeline separately published the same source revision to GHCR.

The Python 3.13 slim Debian base keeps the runtime small while supporting the Python packages I needed. The builder installs dependencies into a separate directory. The runtime copies those dependencies and the application, runs Gunicorn as UID 10001 and leaves out the tests and development tools. The base tag tracks patch releases, so rebuilding later can change the underlying image.

The ConfigMap supplies the Redis hostname and port. I generated the password locally and created a Kubernetes Secret from an ignored file. The committed template contains a placeholder. Both app pods use the same Redis instance. Redis writes its append-only log to the PVC and syncs each write. This adds disk I/O, but it makes the saved tasks recoverable after pod replacement. A single Redis instance can still interrupt requests during a restart.

## CI and recovery results

**Pipeline.** [Run 1](https://github.com/LittleBingus/DevOps-Final-Project/actions/runs/50960976943) passed linting, the 13-test suite, image builds and scans. The ARM64 Debian scan reported 211 findings, including 51 high and zero critical. The gate blocks critical findings. The high findings still need review. In [pull request 1](https://github.com/LittleBingus/DevOps-Final-Project/pull/1), I added an intentionally failing assertion. The test job failed and GitHub skipped the dependent image job. Evidence 05–08 shows both outcomes and the registry tag.

**Application pod deletion.** I ran requests against the internal Service once per second. After I deleted pod `gkk9q`, pod `t6gzb` stayed ready while the replacement `rl8qn` started. Both pods later served requests and the Deployment returned to 2/2 ready. The probe recorded zero failed requests during the observed run. Sampling once per second could miss a shorter interruption. See evidence 14–15.

**Redis pod deletion.** Before deletion, the API returned two entries named “Jesse Persistence Test.” Redis pod `lpm5x` was replaced by `pvj4h`. The 1 GiB claim stayed Bound to the same volume, and the API returned both entries again without another write. This verified persistence across pod replacement. See evidence 13 and 16.

## Operational troubleshooting

Initially, `kubectl top pods` returned “Metrics API not available.” Both replicas were returning HTTP 200 for the liveness and Redis-dependent readiness checks. I checked the metrics-server rollout and retried after it completed. The two app pods each used 2 millicores of CPU and 86–87 MiB of memory. Redis used 13 millicores and 10 MiB. The app pods were above their 64 MiB memory requests but below their 192 MiB limits in that sample. I would collect more samples under load before adjusting the requests.

The Deployment Events section showed a Normal `ScalingReplicaSet` event from 0 to 2. That confirmed the controller requested both initial replicas. I verified the later replacement separately using the changed pod name and restored ready count. See evidence 17 and the supplemental Events screenshot.

## Supporting evidence

[All 17 milestones and the supplemental deployment event](evidence/README.md)

The [local task list](evidence/01-local-app.png) shows “DevOps Final Project” saved on localhost. I ran `docker compose exec app id` and confirmed that the [running container used UID and GID 10001](evidence/04-nonroot.png).
