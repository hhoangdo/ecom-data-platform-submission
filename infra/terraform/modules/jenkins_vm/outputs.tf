output "name" { value = google_compute_instance.jenkins.name }
output "service_account_email" { value = google_service_account.jenkins.email }
output "member" { value = google_service_account.jenkins.member }
