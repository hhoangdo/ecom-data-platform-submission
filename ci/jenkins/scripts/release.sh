#!/usr/bin/env bash
# One release step for one job, on the Jenkins VM. Usage: release.sh {test|build|scan|push|deploy|check} job
set -euo pipefail

readonly TRIVY_VERSION="trivy_0.70.0"
readonly TRIVY_SHA256="8b4376d5d6befe5c24d503f10ff136d9e0c49f9127a4279fd110b727929a5aa9"
readonly CRANE_VERSION="crane_0.21.7"
readonly CRANE_SHA256="1a57bc98207fa1c0d04bf760699099e26f8383499bfd55b99c1b919a928a7230"
# The same pin as infra/helm/edai2/releases.yaml.
readonly AIRFLOW_CHART=(airflow --repo https://airflow.apache.org --version 1.16.0)

die() { echo "$1" >&2; exit 1; }

job_settings() {
  local helm="infra/helm/edai2"
  dockerfile="containers/edai2/Dockerfile"
  case "$job" in
    edai2-rag-index)
      chart=airflow target=rag dockerfile="infra/orchestration/airflow/Dockerfile" values=("$helm/values/airflow.yaml")
      tests=(tests/unit/llm/test_indexing.py tests/unit/llm/test_operations_rag.py tests/integration/llm/test_airflow_datahub.py) ;;
    edai2-retrieval-agent)
      chart=service-agent target=retrieval_agent workload=retrieval-agent
      values=("$helm/values/retrieval-agent.yaml" "$helm/workloads/retrieval.yaml")
      tests=(tests/unit/llm/test_retrieval.py tests/unit/llm/test_safety.py tests/contract/llm/test_api_contracts.py tests/contract/llm/test_mcp_contracts.py) ;;
    edai2-drift-agent)
      chart=service-agent target=drift_agent workload=drift-agent
      values=("$helm/values/drift-agent.yaml" "$helm/workloads/drift.yaml")
      tests=(tests/unit/llm/test_drift.py tests/unit/llm/test_section03_activation.py tests/contract/llm) ;;
    edai2-coordinator)
      chart=service-agent target=coordinator workload=coordinator
      values=("$helm/values/coordinator-agent.yaml" "$helm/workloads/coordinator.yaml")
      tests=(tests/unit/llm/test_coordinator.py tests/unit/llm/test_agent_manifests.py tests/unit/llm/test_l06_request_metrics.py tests/contract/llm/test_api_contracts.py) ;;
    edai2-feast-offline-writer|edai2-feast-online-writer)
      # Both writers share one consumer and one store, so they share its tests.
      chart=worker workload="${job#edai2-}" target="${job#edai2-}" values=("$helm/workloads/${job#edai2-}.yaml")
      target="${target//-/_}"
      tests=(tests/unit/llm/test_feature_writers.py tests/integration/llm/test_streaming_writers.py) ;;
    *) die "unknown job: $job" ;;
  esac
}

require_vm_identity() {
  [[ -z "${GOOGLE_APPLICATION_CREDENTIALS:-}" ]] || die "key files are forbidden. Use the VM's service account"
  curl --fail --silent --show-error --max-time 5 --header "Metadata-Flavor: Google" --output /dev/null \
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/email" \
    || die "this machine has no attached service account"
}

verify_download() {
  local archive="$1" expected="$2"
  echo "${expected}  ${archive}" | sha256sum --check --status
}

install_tools() {
  local tools_dir="${TOOLS_DIR:-$PWD/.ci-tools}"
  local trivy_archive="${tools_dir}/trivy.tar.gz" crane_archive="${tools_dir}/crane.tar.gz"
  mkdir -p "$tools_dir/bin"
  curl --fail --silent --show-error --location "https://github.com/aquasecurity/trivy/releases/download/v${TRIVY_VERSION#trivy_}/${TRIVY_VERSION}_Linux-64bit.tar.gz" --output "$trivy_archive"
  verify_download "$trivy_archive" "$TRIVY_SHA256"
  tar --extract --gzip --file "$trivy_archive" --directory "$tools_dir/bin" trivy
  curl --fail --silent --show-error --location "https://github.com/google/go-containerregistry/releases/download/v${CRANE_VERSION#crane_}/go-containerregistry_Linux_x86_64.tar.gz" --output "$crane_archive"
  verify_download "$crane_archive" "$CRANE_SHA256"
  tar --extract --gzip --file "$crane_archive" --directory "$tools_dir/bin" crane
  # The verified copy runs before any other one.
  export PATH="$tools_dir/bin:$PATH"
}

set_image() {
  [[ "${GIT_COMMIT:-}" =~ ^[0-9a-f]{40}$ ]] || die "full lowercase GIT_COMMIT is required"
  repository="${AR_LOCATION:?}-docker.pkg.dev/${GCP_PROJECT_ID:?}/${job}/${job}"
  image="${repository}:${GIT_COMMIT}"
}

step_test() { uv run --frozen pytest -q "${tests[@]}"; }

step_build() {
  set_image
  require_vm_identity
  install_tools
  mkdir -p artifacts
  # Registry tags never change. A second run for one commit uses the image that is already there.
  if crane digest "$image" >/dev/null 2>&1; then
    crane pull "$image" "$archive"
    return
  fi
  local -a extra=()
  if [[ "$chart" == airflow ]]; then
    docker build --target client --tag vina-bim-shop/minio-client:release infra/lakehouse/minio
    docker build --file infra/spark/Dockerfile --tag vina-bim-shop/spark:4.0.0-iceberg-1.10.1 .
    extra=(--build-context minio_client=docker-image://vina-bim-shop/minio-client:release)
  fi
  # An added attestation would change the digest that the registry and the pods report.
  export BUILDX_NO_DEFAULT_ATTESTATIONS=1
  docker build --file "$dockerfile" --target "$target" "${extra[@]}" --tag "$image" .
  docker save --output "$archive" "$image"
}

step_scan() {
  install_tools
  mkdir -p reports
  export TRIVY_CACHE_DIR="${TRIVY_DB_DIR:-$HOME/.cache/trivy}"
  trivy image --download-db-only
  [[ -n "$(find "$TRIVY_CACHE_DIR" -type f -mmin -1440 -print -quit)" ]] || die "Trivy database is older than 24 hours"
  trivy image --input "$archive" --scanners vuln --format cyclonedx --output "reports/${job}-trivy.cdx.json"
  # No severity filter here. Trivy rates GPL-3.0 below CRITICAL, so the filter would hide it.
  trivy image --input "$archive" --scanners license --format json --output "reports/${job}-licenses.json"
  uv run --frozen python ci/jenkins/scripts/check_licenses.py "reports/${job}-licenses.json"
  trivy image --input "$archive" --scanners vuln,secret --severity CRITICAL --exit-code 1 --format json --output "reports/${job}-trivy.json"
}

step_push() {
  local built remote
  set_image
  require_vm_identity
  install_tools
  mkdir -p reports
  crane digest "$image" >/dev/null 2>&1 || crane push "$archive" "$image"
  built="$(crane digest --tarball "$archive")"
  remote="$(crane digest "$image")"
  [[ "$built" == "$remote" ]] || die "the scanned image and the registry image differ"
  printf '%s\n' "$remote" > "$digest_file"
}

read_release() {
  digest="$(cat "$digest_file" 2>/dev/null || true)"
  [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || die "the pushed digest is missing"
  [[ -n "${EDAI2_KUBECONFIG:-}" && -n "${EDAI2_KUBE_CONTEXT:-}" ]] || die "explicit kubeconfig and context are required"
}

check_release() {
  uv run --frozen python scripts/llm/check_release.py --job "$job" --prior "reports/${job}-prior.json" \
    --kubeconfig "$EDAI2_KUBECONFIG" --context "$EDAI2_KUBE_CONTEXT" "$@"
}

# On any failure this restores the version before it and returns an error.
check_new_release() {
  if [[ "$job" == edai2-retrieval-agent && -z "${EDAI2_SPECIALIST_A2A_KEY:-}" ]]; then
    # The key stays in this process and its child. It never reaches a command line or a file.
    # A missing key fails the check later, which restores the prior version.
    EDAI2_SPECIALIST_A2A_KEY="$(kubectl --kubeconfig "$EDAI2_KUBECONFIG" --context "$EDAI2_KUBE_CONTEXT" --namespace edai2 \
      get secret kagent-gateway-keys --output 'go-template={{index .data "coordinator-to-specialist" | base64decode}}')" || true
    export EDAI2_SPECIALIST_A2A_KEY
  fi
  check_release --digest "$digest" --output "reports/${job}-check.json" "$@"
}

step_deploy() {
  set_image
  read_release
  local -a command value_args=()
  local file
  for file in "${values[@]}"; do value_args+=(--values "$file"); done
  if [[ "$chart" == airflow ]]; then
    # Airflow is a platform release. This job changes its image and never installs or removes it.
    command=(airflow "${AIRFLOW_CHART[@]}" --namespace edai2 "${value_args[@]}"
      --set-string "images.airflow.repository=${repository}" --set-string "images.airflow.digest=${digest}")
  else
    # The charts join repository and tag with a colon. A tag with a digest pins the exact image.
    command=("$job" "infra/helm/edai2/${chart}" --install --namespace default "${value_args[@]}"
      --set-string "image.repository=${repository}" --set-string "image.tag=${GIT_COMMIT}@${digest}"
      --set-string "workload.name=${workload}")
    if [[ "$chart" == service-agent ]]; then
      command+=(--set-string "substrate.bucketName=${SUBSTRATE_BUCKET_NAME:?}")
    fi
  fi
  check_release --record-prior
  if ! helm upgrade "${command[@]}" --rollback-on-failure --wait --timeout 15m \
    --kubeconfig "$EDAI2_KUBECONFIG" --kube-context "$EDAI2_KUBE_CONTEXT"; then
    check_new_release --deploy-failed || true
    die "the deployment failed"
  fi
}

step_check() {
  read_release
  check_new_release
}

[[ $# -eq 2 && "$1" =~ ^(test|build|scan|push|deploy|check)$ ]] || { echo "usage: $0 {test|build|scan|push|deploy|check} job" >&2; exit 2; }
job="$2"
job_settings
archive="artifacts/${job}.tar"
digest_file="reports/${job}-digest.txt"
"step_$1"
