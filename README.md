# Task Tracker | SDI 4213 DevOps Final Project

Jesse Mazariegos

A small Flask application that stores tasks in Redis. The app is stateless, runs as a non-root user, and can serve requests from two Kubernetes replicas. Redis retains tasks using an append-only file on a persistent volume.

## Prerequisites (macOS)

- Docker Desktop running, Docker Compose v2, Git and a GitHub account
- Python 3.14.2 was used locally and CI uses 3.13
- kubectl and Minikube, installed with `brew install kubectl minikube`
- A GitHub repository with Actions enabled

Tested on macOS ARM64 with Minikube v1.39.0, Docker driver, Kubernetes v1.37.0 and kubectl v1.37.2. Start Docker Desktop before running the commands. The project uses the default namespace of a dedicated Minikube profile.

```sh
git clone https://github.com/LittleBingus/DevOps-Final-Project.git
cd DevOps-Final-Project
```

Check the tools locally.

```sh
docker version
docker compose version
python3 --version
kubectl version --client
minikube version
```

See [the technical report](REPORT.md) for results and [the evidence index](evidence/README.md) for screenshots.

## 1. Run locally

From a clean clone of this repository:

```sh
umask 077
printf 'REDIS_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env
docker compose build
docker images task-tracker
docker compose up -d
docker compose ps
curl -fsS http://localhost:8080/ready
curl -fsS -H 'Content-Type: application/json' -d '{"task":"Local test task"}' http://localhost:8080/api/tasks
curl -fsS http://localhost:8080/api/tasks
docker compose exec app id
```

Open http://localhost:8080 and add a task. Screenshots 01, 03 and 04 show the application, image build/tag and non-root UID 10001. The .env file is ignored. Do not show it.

To stop local containers (preserving Redis volume):
```sh
docker compose down
```

## 2. Run automated tests

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m ruff check app tests
python -m pytest -v
```

Unit tests use an isolated fake datastore so the tests require no external service. The live local run and Kubernetes recovery tests verify real Redis integration. Screenshot 02 should show the suite passing.

## 3. CI/CD, security and GHCR

The workflow runs lint and tests on pull requests and pushes to main. If these succeed, it builds amd64 and arm64 container images, scans both with Trivy, and blocks publishing if either has a CRITICAL finding. On a successful main push it publishes both architecture images and a combined image tagged with the full Git commit SHA to GHCR. No registry password is committed; the workflow uses the built-in GitHub token.

The [failed PR](https://github.com/LittleBingus/DevOps-Final-Project/pull/1) demonstrates the test gate. The [successful main run](https://github.com/LittleBingus/DevOps-Final-Project/actions/runs/50960976943) published the public image below. Run the following in the same shell for the registry deployment, or skip the pull if using the local image.

```sh
export IMAGE=ghcr.io/littlebingus/devops-final-project:9e3a6764e04620df88647341e7c1976945d4e087
docker pull "$IMAGE"
```

## 4. Start the Kubernetes cluster
Stop Compose before using port 8080.

```sh
docker compose down
minikube start --profile=task-tracker --driver=docker
kubectl config current-context
kubectl get nodes
kubectl get storageclass
minikube version
kubectl version
```

Context must be `task-tracker`. Confirm Ready node and a default storage class (09). 

## 5. Deploy to Minikube

Use the ignored .env generated in step 1, which contains only REDIS_PASSWORD. Run once per fresh cluster. The placeholder template is excluded from Kustomize.

```sh
kubectl create secret generic task-secret --from-env-file=.env
```

Choose one deployment method. The local method below was used for the recovery tests. Step 1 built the image.

```sh
minikube -p task-tracker image load task-tracker:1.0.0
kubectl apply -k k8s/
```

Alternatively, deploy the published SHA from step 3 directly. This substitutes the image reference in the rendered manifests without editing the repository.

```sh
kubectl kustomize k8s/ | sed "s|image: task-tracker:1.0.0|image: ${IMAGE:?Set IMAGE in step 3}|" | kubectl apply -f -
```

Verify the deployment.

```sh
kubectl rollout status deployment/redis --timeout=180s
kubectl rollout status deployment/task-tracker --timeout=180s
kubectl get pods,svc,pvc
kubectl get configmap task-config
kubectl get secret task-secret
kubectl describe deployment task-tracker
```

Capture 10-12. Do not run `kubectl get secret -o yaml`.

Reach the app:
```sh
kubectl port-forward svc/task-tracker 8080:80
```

Leave this running in a terminal and open http://localhost:8080.

## 6. Persistence, availability and recovery

In a second terminal:

```sh
kubectl get pvc
curl -fsS -H 'Content-Type: application/json' -d '{"task":"Jesse Persistence Test"}' http://localhost:8080/api/tasks
curl -fsS http://localhost:8080/api/tasks
```

Capture PVC Bound and the record in 13-pvc-bound.png.

### Application pod deletion
A port-forward session is tied to a chosen pod, so it can disconnect even when the Service remains available. Test actual Service availability from a separate temporary in-cluster pod instead.

```sh
kubectl run availability-probe --image=busybox:1.37.0 --restart=Never --command -- sh -c 'i=1; while [ "$i" -le 120 ]; do if result=$(wget -qO- -T 3 http://task-tracker/api/tasks); then echo "$(date +%T) OK $result"; else echo "$(date +%T) FAILED"; fi; i=$((i+1)); sleep 1; done'
kubectl wait --for=condition=Ready pod/availability-probe --timeout=120s
kubectl logs -f availability-probe
```

In another terminal, while requests are continuously logged:

```sh
kubectl get pods -l app=task-tracker
POD=$(kubectl get pods -l app=task-tracker -o jsonpath='{.items[0].metadata.name}')
kubectl delete pod "$POD"
kubectl rollout status deployment/task-tracker --timeout=120s
kubectl get pods -l app=task-tracker
```

Capture the deletion and ongoing request results side-by-side as 14-zero-downtime.png. Capture two Running/Ready pods with the new pod name and desired replica status as 15-self-healing.png. Report any observed failed requests honestly rather than claiming zero downtime if some failed. After the probe finishes, inspect all results:
```sh
kubectl logs availability-probe | awk '{n++} /FAILED/{f++} END {print n+0,"samples,", f+0,"failures"}'
kubectl delete pod availability-probe
```

### Redis pod replacement
Restart the port-forward if it disconnected. Verify the same record before deleting Redis.

```sh
curl -fsS http://localhost:8080/api/tasks
kubectl get pods -l app=redis
kubectl delete pod -l app=redis
kubectl rollout status deployment/redis --timeout=180s
kubectl wait --for=condition=Ready pod -l app=redis --timeout=180s
kubectl get pods -l app=redis
kubectl get pvc
```

Wait for application readiness to recover, restart port-forward as needed, and query again:
```sh
kubectl get pods -l app=task-tracker
curl -fsS http://localhost:8080/api/tasks
```

Capture the replacement and same record as 16-data-persistence.png. Redis is a single instance, so requests may briefly receive 503 while it restarts; this is expected and is different from deleting one redundant app replica.

## 7. Operations and cleanup

```sh
kubectl logs -l app=task-tracker --tail=50 --prefix
kubectl describe pod "$(kubectl get pods -l app=task-tracker -o jsonpath='{.items[0].metadata.name}')"
minikube -p task-tracker addons enable metrics-server
kubectl rollout status deployment/metrics-server -n kube-system --timeout=120s
kubectl describe deployment task-tracker
kubectl top pods
```

Metrics may take a few minutes to become available. If top is unavailable, use logs and describe, and document it. Review Events and interpret what happened. Capture 17-operations.png and compare with REPORT.md.

When all evidence has been captured:
```sh
minikube delete -p task-tracker
docker compose down
```

Cluster deletion removes its persistent data. Do not delete until recovery evidence is finished. See evidence/README.md for screenshot filenames.
