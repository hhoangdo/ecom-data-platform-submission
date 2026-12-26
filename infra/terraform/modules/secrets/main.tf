locals {
  entries = toset([
    "edai2-platform-agentregistry",
    "edai2-platform-airflow",
    "edai2-platform-datahub",
    "edai2-platform-grafana",
    "edai2-platform-kagent",
    "edai2-platform-opensearch",
    "edai2-platform-postgres",
    "edai2-platform-postgres-app",
    "edai2-platform-redpanda",
    "edai2-platform-valkey",
    "edai2-ingress-chat-basic-auth",
    "edai2-facade-gateway-entry",
    "edai2-kagent-gateway-keys",
    "edai2-jenkins-controller",
  ])
}
data "google_project" "current" {
  project_id = var.project_id
}
# Entries only. The operator adds each value outside Terraform, so no value enters the state.
resource "google_secret_manager_secret" "edai2" {
  for_each  = local.entries
  secret_id = each.value
  replication {
    auto {}
  }
}
resource "google_secret_manager_secret_iam_member" "external_secrets" {
  for_each  = google_secret_manager_secret.edai2
  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "principal://iam.googleapis.com/projects/${data.google_project.current.number}/locations/global/workloadIdentityPools/${var.project_id}.svc.id.goog/subject/ns/external-secrets/sa/external-secrets"
}
# Jenkins needs its own admin login before any job runs.
# Release checks use keys already in the cluster, so the VM reads no other entry.
resource "google_secret_manager_secret_iam_member" "jenkins" {
  secret_id = google_secret_manager_secret.edai2["edai2-jenkins-controller"].id
  role      = "roles/secretmanager.secretAccessor"
  member    = var.jenkins_member
}
