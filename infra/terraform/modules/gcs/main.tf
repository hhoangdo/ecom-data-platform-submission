resource "google_storage_bucket" "edai2" {
  name                        = var.bucket_name
  location                    = var.region
  uniform_bucket_level_access = true
  versioning { enabled = true }
  encryption {
    default_kms_key_name = var.kms_key_id
  }
  # Agents start from the files in agent-substrate/ for as long as the release runs. The model archives stay.
  lifecycle_rule {
    condition {
      age            = 90
      matches_prefix = ["agent-substrate/", "backups/", "airflow-logs/"]
    }
    action { type = "Delete" }
  }
}
