#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

CLUSTER_NAME="scm-4266"
NAMESPACE="scm-4266"
IMAGE_A="library-loan-4266:1.0.2"
IMAGE_B="copy-availability-4266:1.0.0"

if [[ -z "${JWT_SECRET:-}" ]]; then
  echo "ERROR: JWT_SECRET environment variable must be set at runtime."
  echo "Example: export JWT_SECRET=\"your-runtime-secret\" && ./scripts/run_all.sh"
  exit 1
fi

echo "==> Checking kind cluster '${CLUSTER_NAME}'..."
if ! kind get clusters 2>/dev/null | grep -qx "${CLUSTER_NAME}"; then
  kind create cluster --name "${CLUSTER_NAME}"
fi

echo "==> Building Docker images..."
docker build -f Dockerfile.service_b -t "${IMAGE_B}" .
docker build -f Dockerfile.service_a -t "${IMAGE_A}" .

echo "==> Loading images into kind cluster '${CLUSTER_NAME}'..."
kind load docker-image "${IMAGE_B}" --name "${CLUSTER_NAME}"
kind load docker-image "${IMAGE_A}" --name "${CLUSTER_NAME}"

echo "==> Applying Kubernetes manifests in namespace '${NAMESPACE}'..."
kubectl apply -f k8s/namespace.yaml
kubectl create secret generic scm-4266-jwt-secret \
  --namespace "${NAMESPACE}" \
  --from-literal=JWT_SECRET="${JWT_SECRET}" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl apply -f k8s/service-b.yaml
kubectl apply -f k8s/service-a.yaml

echo "==> Waiting for deployments to become Ready..."
kubectl rollout status deployment/service-b -n "${NAMESPACE}" --timeout=120s
kubectl rollout status deployment/service-a -n "${NAMESPACE}" --timeout=120s

echo "==> Deployment complete. Pods status:"
kubectl get pods -n "${NAMESPACE}"
