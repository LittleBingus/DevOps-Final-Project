# Evidence checklist

Use real screenshots from the actual local machine, GitHub workflow/registry, and Kubernetes cluster. No screenshot is included until the corresponding operation is verified.

- [ ] 01-local-app.png — local task creation and read
- [ ] 02-tests-pass.png — complete tests pass
- [ ] 03-image-build.png — build completes and tagged image listed
- [ ] 04-nonroot.png — docker compose exec app id
- [ ] 05-ci-pass.png — successful main workflow
- [ ] 06-ci-fail-gate.png — intentionally failing PR, image job blocked
- [ ] 07-security-scan.png — Trivy severity summary
- [ ] 08-registry-image.png — published SHA tag
- [ ] 09-cluster-ready.png — Ready node and tool/version
- [ ] 10-k8s-running.png — 2 ready app pods and services
- [ ] 11-config-secret.png — ConfigMap and Secret names, no values
- [ ] 12-probes-resources.png — deployment describe probes and CPU/memory
- [ ] 13-pvc-bound.png — Bound PVC and recognizable data
- [ ] 14-zero-downtime.png — deletion and continuous successful requests
- [ ] 15-self-healing.png — replacement and restored replica count
- [ ] 16-data-persistence.png — Redis replacement and original record
- [ ] 17-operations.png — logs, Events, and/or metrics

See README.md for exact commands. On macOS use Shift+Command+4 and choose the relevant screen area. Rename screenshots to these exact filenames and place in this folder. Do not capture secrets.
