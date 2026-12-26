locals {
  repositories = toset(["edai2-rag-index", "edai2-retrieval-agent", "edai2-drift-agent", "edai2-coordinator", "edai2-feast-offline-writer", "edai2-feast-online-writer"])
}
resource "google_artifact_registry_repository" "images" {
  for_each      = local.repositories
  location      = var.region
  repository_id = each.value
  format        = "DOCKER"
  docker_config { immutable_tags = true }
}
resource "google_artifact_registry_repository_iam_member" "writer" {
  for_each   = google_artifact_registry_repository.images
  location   = each.value.location
  repository = each.value.name
  role       = "roles/artifactregistry.writer"
  member     = var.writer_member
}
