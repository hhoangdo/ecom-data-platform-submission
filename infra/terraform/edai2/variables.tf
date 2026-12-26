variable "project_id" { type = string }
variable "billing_account_id" { type = string }
variable "region" {
  type    = string
  default = "us-central1"
}
variable "zone" {
  type    = string
  default = "us-central1-a"
}
variable "cluster_name" {
  type    = string
  default = "edai2"
}
variable "bucket_name" { type = string }
variable "budget_notification_target" { type = string }
variable "budget_currency" {
  type        = string
  description = "Operator-approved billing currency; Topic 22 uses VND with a separately evidenced USD normalization."
  validation {
    condition     = var.budget_currency == "VND"
    error_message = "The approved Topic 22 billing currency is VND."
  }
}
variable "trial_credit_vnd" {
  type        = number
  description = "Timestamped VND trial credit; Terraform floors trial_credit_vnd * 240 / 300 to keep the VND cap conservative."
  validation {
    condition     = var.trial_credit_vnd > 0
    error_message = "Trial credit must be positive."
  }
}
# Pool sizes are starting values. Confirm them from the local measurements before an apply.
variable "tools_machine_type" {
  type    = string
  default = "e2-highmem-4"
  validation {
    condition     = startswith(var.tools_machine_type, "e2-")
    error_message = "The tools pool uses E2 machines."
  }
}
variable "tools_max_nodes" {
  type    = number
  default = 2
}
variable "agents_machine_type" {
  type    = string
  default = "n2-standard-8"
  validation {
    condition     = startswith(var.agents_machine_type, "n2-")
    error_message = "The agents pool uses N2 machines. E2 does not support the agent sandbox."
  }
}
variable "agents_max_nodes" {
  type    = number
  default = 2
}
# Ice Lake is the newest N2 platform, so this minimum also fixes the platform.
variable "agents_min_cpu_platform" {
  type    = string
  default = "Intel Ice Lake"
}
variable "jenkins_machine_type" {
  type    = string
  default = "e2-standard-4"
}
variable "jenkins_data_disk_gb" {
  type    = number
  default = 30
}
