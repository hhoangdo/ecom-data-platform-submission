#!/usr/bin/env bash
# Installs one part of a rendered release. Run the phases in this order from the repository root:
#   base operators secrets telemetry data model agents airflow access scaling
# Usage: install_release.sh PHASE BUNDLE
# BUNDLE is the output folder of scripts/llm/render_release.py. Every phase can run again.
set -euo pipefail

[[ $# -eq 2 ]] || { echo "usage: $0 PHASE BUNDLE" >&2; exit 2; }
phase="$1"
bundle="$2"
: "${EDAI2_KUBECONFIG:?set the kubeconfig path}" "${EDAI2_KUBE_CONTEXT:?set the cluster context}"
[[ -d "$bundle/charts" ]] || { echo "no release in $bundle" >&2; exit 2; }
readonly GATEWAY_API="https://github.com/kubernetes-sigs/gateway-api/releases/download/v1.5.0/standard-install.yaml"
export HELM_PLUGINS="${HELM_PLUGINS:-$PWD/helm-plugins}"

k() { kubectl --kubeconfig "$EDAI2_KUBECONFIG" --context "$EDAI2_KUBE_CONTEXT" "$@"; }

# chart NAME NAMESPACE [more helm options]
chart() {
  local name="$1" namespace="$2"
  shift 2
  helm upgrade --install "$name" "$bundle/charts/$name.tgz" --namespace "$namespace" --values "$bundle/values/$name.yaml" \
    --kubeconfig "$EDAI2_KUBECONFIG" --kube-context "$EDAI2_KUBE_CONTEXT" --timeout 15m "$@"
}

apply() { k apply --server-side -f "$bundle/manifests/$1.yaml"; }

case "$phase" in
  base)
    apply namespaces
    apply limits
    k apply --server-side -f "$GATEWAY_API"
    ;;
  operators)
    for name in cert-manager external-secrets keda ingress-nginx; do chart "$name" "$name" --wait; done
    ;;
  secrets)
    # Fill the Secret Manager entries before this phase.
    apply external-secrets-entries
    for namespace in edai2 kagent; do k -n "$namespace" wait --for=condition=Ready externalsecret --all --timeout=180s; done
    ;;
  telemetry)
    apply observability
    for name in prometheus loki tempo grafana alloy; do chart "$name" edai2 --wait; done
    ;;
  data)
    apply postgres-config
    for name in postgres valkey redpanda opensearch; do chart "$name" edai2 --wait; done
    # Git Bash must not change the path inside the pod.
    MSYS_NO_PATHCONV=1 k -n edai2 exec postgres-postgresql-0 -- bash /run/topic24/bootstrap/script
    "${EDAI2_PYTHON:-.venv/Scripts/python.exe}" scripts/kafka/bootstrap_topics.py --execution gke-rpk --strict --namespace edai2 \
      --statefulset redpanda --kubeconfig "$EDAI2_KUBECONFIG" --context "$EDAI2_KUBE_CONTEXT"
    chart datahub edai2 --wait
    ;;
  model)
    # Upload the model archives to model-cache/ in the bucket before this phase.
    apply model
    k -n edai2 rollout status deployment/llmd-primary --timeout=20m
    ;;
  agents)
    chart agentgateway-crds edai2 --wait
    chart agentgateway edai2 --wait
    apply gateway
    k -n edai2 wait --for=condition=Programmed gateway/edai2-private-gateway --timeout=180s
    chart substrate-crds ate-system --wait
    k patch crd workerpools.ate.dev --type=json --patch-file "$bundle/manifests/workerpool-scale-patch.json"
    EDAI2_ATELET_WI_ANNOTATION="$(tr -d '\r\n' < "$bundle/atelet-account.txt")" \
      chart substrate ate-system --post-renderer topic24-renderer --wait
    chart kagent-crds kagent --wait
    chart kagent kagent --wait
    chart agentregistry edai2 --post-renderer topic24-renderer --wait
    apply agents
    # Substrate creates one Deployment per pool and has no setting for the node pool.
    for name in edai2-coordinator-deployment edai2-retrieval-deployment edai2-drift-deployment; do
      k -n edai2 wait --for=create "deployment/$name" --timeout=120s
      k -n edai2 patch deployment "$name" --type=merge --patch \
        '{"spec":{"template":{"spec":{"nodeSelector":{"edai2.pool":"agents"},"tolerations":[{"key":"edai2.pool","operator":"Equal","value":"agents","effect":"NoSchedule"}]}}}}'
      k -n edai2 rollout status "deployment/$name" --timeout=10m
    done
    ;;
  airflow)
    # The first install must not wait, because the database job runs only after the install.
    chart airflow edai2
    k -n edai2 rollout status deployment/airflow-webserver --timeout=15m
    ;;
  access)
    apply deploy-rights
    apply ingress
    k -n edai2 wait --for=condition=Ready certificate --all --timeout=10m
    ;;
  scaling)
    # Run this after Jenkins has deployed the services, because they publish the numbers.
    apply scaling
    k -n edai2 wait --for=condition=Ready scaledobject --all --timeout=120s
    ;;
  *) echo "unknown phase: $phase" >&2; exit 2 ;;
esac
