locals {
  topic22_required_services = toset([
    "artifactregistry.googleapis.com",
    "billingbudgets.googleapis.com",
    "cloudbilling.googleapis.com",
    "cloudkms.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "compute.googleapis.com",
    "container.googleapis.com",
    "iam.googleapis.com",
    "iap.googleapis.com",
    "monitoring.googleapis.com",
    "secretmanager.googleapis.com",
    "serviceusage.googleapis.com",
    "storage.googleapis.com",
  ])
}

resource "google_project_service" "topic22" {
  for_each           = local.topic22_required_services
  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

module "gke" {
  source                  = "../modules/gke"
  project_id              = var.project_id
  zone                    = var.zone
  cluster_name            = var.cluster_name
  tools_machine_type      = var.tools_machine_type
  tools_max_nodes         = var.tools_max_nodes
  agents_machine_type     = var.agents_machine_type
  agents_max_nodes        = var.agents_max_nodes
  agents_min_cpu_platform = var.agents_min_cpu_platform
  depends_on              = [google_project_service.topic22]
}
module "artifact_registry" {
  source        = "../modules/artifact_registry"
  project_id    = var.project_id
  region        = var.region
  writer_member = module.jenkins_vm.member
  depends_on    = [google_project_service.topic22]
}
module "gcs" {
  source      = "../modules/gcs"
  project_id  = var.project_id
  bucket_name = var.bucket_name
  region      = var.region
  kms_key_id  = module.kms.key_id
  depends_on  = [google_project_service.topic22, module.kms]
}
module "kms" {
  source     = "../modules/kms"
  project_id = var.project_id
  region     = var.region
  depends_on = [google_project_service.topic22]
}
module "iam" {
  source      = "../modules/iam"
  project_id  = var.project_id
  bucket_name = var.bucket_name
  # The workload identity pool exists only after the cluster does.
  depends_on = [google_project_service.topic22, module.gcs, module.gke]
}
module "budget" {
  source              = "../modules/budget"
  billing_account_id  = var.billing_account_id
  project_id          = var.project_id
  notification_target = var.budget_notification_target
  budget_currency     = var.budget_currency
  trial_credit_vnd    = var.trial_credit_vnd
  depends_on          = [google_project_service.topic22]
}
resource "google_compute_address" "ingress" {
  name         = "edai2-ingress"
  region       = var.region
  address_type = "EXTERNAL"
  depends_on   = [google_project_service.topic22]
}
module "jenkins_vm" {
  source       = "../modules/jenkins_vm"
  region       = var.region
  zone         = var.zone
  machine_type = var.jenkins_machine_type
  data_disk_gb = var.jenkins_data_disk_gb
  depends_on   = [google_project_service.topic22]
}
# This role finds the cluster and connects to it. It grants no access to Kubernetes objects.
# A RoleBinding in the cluster gives the VM identity its deploy rights in each namespace.
resource "google_project_iam_member" "jenkins_cluster_viewer" {
  project    = var.project_id
  role       = "roles/container.clusterViewer"
  member     = module.jenkins_vm.member
  depends_on = [google_project_service.topic22]
}
module "secrets" {
  source         = "../modules/secrets"
  project_id     = var.project_id
  jenkins_member = module.jenkins_vm.member
  # The workload identity pool exists only after the cluster does.
  depends_on = [google_project_service.topic22, module.gke]
}
