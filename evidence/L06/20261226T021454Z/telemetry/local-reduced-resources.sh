# Installs the five pinned charts with the committed values. Only the resource sizes are reduced.
set -e
H="helm --kubeconfig tmp/l06/kubeconfig --kube-context kind-edai2-l06 -n l06-telemetry"
C=tmp/l06/charts; V=infra/helm/edai2/values
$H upgrade --install loki $C/loki-7.3.0.tgz -f $V/loki.yaml --set singleBinary.resources.requests.memory=128Mi,singleBinary.resources.limits.memory=384Mi
$H upgrade --install tempo $C/tempo-1.24.4.tgz -f $V/tempo.yaml --set tempo.resources.requests.memory=128Mi,tempo.resources.limits.memory=384Mi
$H upgrade --install prometheus $C/prometheus-29.36.1.tgz -f $V/prometheus.yaml --set server.resources.requests.memory=256Mi,server.resources.limits.memory=512Mi
$H upgrade --install alloy $C/alloy-1.13.1.tgz -f $V/alloy.yaml --set alloy.resources.limits.memory=256Mi
$H upgrade --install grafana $C/grafana-10.5.15.tgz -f $V/grafana.yaml --set resources.requests.memory=128Mi,resources.limits.memory=384Mi
