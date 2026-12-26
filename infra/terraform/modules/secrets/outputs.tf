output "entry_ids" { value = [for entry in google_secret_manager_secret.edai2 : entry.secret_id] }
