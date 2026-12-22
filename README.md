# Task Tracker | SDI 4213 DevOps Final Project

Jesse Mazariegos

A small Flask application that stores tasks in Redis. The app is stateless, runs as a non-root user, and can serve requests from two Kubernetes replicas. Redis retains tasks using an append-only file on a persistent volume.

## Prerequisites (macOS)

- Docker Desktop running, Docker Compose v2, Git and a GitHub account
- Python 3.12 or 3.13 (CI uses 3.13)
- kubectl and Minikube, installed with `brew install kubectl minikube`
- A GitHub repository with Actions enabled

Record the actual versions used:

```sh
docker version
docker compose version
python3 --version
kubectl version --client
minikube version
```

Cluster: Minikube with the Docker driver. **Record actual Minikube and Kubernetes versions here after testing.**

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

### Demonstrate a genuine CI failure gate
Create a temporary branch, add a deliberately failing test, commit, push, and open a pull request targeting main. Wait until the test job fails and the image job is skipped. Capture 06-ci-fail-gate.png. Do not merge failing code.

```sh
git switch -c demo/failure-gate
printf '\ndef test_intentional_failure():\n    assert False, "Intentional CI gate demonstration"\n' >> tests/test_app.py
git add tests/test_app.py
git commit -m "Demonstrate CI test failure gate"
git push -u origin demo/failure-gate
```

After capturing the failed run, restore the test file on the branch and push; then merge the PR after checks pass, or close the PR and return to main without merging it. Capture a successful main workflow, the scan severity summary and GHCR package with the SHA tag (05, 07, 08). If Trivy reports critical findings, update the affected packages/base image and rerun rather than suppressing the gate.

For public reproducibility, open the package settings in GitHub and make the container package public only if appropriate for this coursework. Otherwise authenticate to GHCR and configure a Kubernetes image-pull Secret for private access (never commit tokens). The local-build path below also works without registry credentials.

Use the **SHA from a successful main workflow**:

```sh
export IMAGE=ghcr.io/REPLACE_OWNER/REPLACE_REPOSITORY:REPLACE_WITH_SUCCESSFUL_MAIN_SHA
docker pull "$IMAGE"
```

Use lowercase repository and owner names.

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

Context must be `task-tracker`. Confirm Ready node and a default storage class (09). Record actual cluster versions above.

## 5. Deploy the published image

Create a fresh, local secret using an ephemeral file that is removed automatically. Do not apply secret-template.yaml directly and do not regenerate the password on an already-running installation unless rotating both tiers.

```sh
SECRET_FILE=$(mktemp)
chmod 600 "$SECRET_FILE"
printf '%s' "$(openssl rand -hex 24)" > "$SECRET_FILE"
kubectl create secret generic task-secret --from-file=REDIS_PASSWORD="$SECRET_FILE"
rm -f "$SECRET_FILE"
unset SECRET_FILE
```

The committed secret-template.yaml contains only placeholders. It is not part of Kustomize.

For a public GHCR image, use an ignored copy of the manifests to set the exact published tag:

```sh
mkdir -p k8s-local
cp k8s/*.yaml k8s-local/
(cd k8s-local && kubectl kustomize . | sed "s|image: task-tracker:1.0.0|image: $IMAGE|" | kubectl apply -f -)
```

Alternatively, build the same source locally on your Mac and load the local image:

```sh
docker build -t task-tracker:1.0.0 .
minikube -p task-tracker image load task-tracker:1.0.0
kubectl apply -k k8s/
```

Use only one of these image deployment methods.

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
curl -fsS -H 'Content-Type: application/json' -d '{"task":"Persistence demonstration record"}' http://localhost:8080/api/tasks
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
kubectl logs availability-probe | grep -c FAILED || true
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
kubectl top pods
```

Metrics may take a few minutes to become available. If top is unavailable, use logs and describe, and document it. Review Events and interpret what happened. Capture 17-operations.png and write the real observation in REPORT.md.

When all evidence has been captured:
```sh
minikube delete -p task-tracker
docker compose down
```

Cluster deletion removes its persistent data. Do not delete until recovery evidence is finished. See evidence/README.md for screenshot filenames.
