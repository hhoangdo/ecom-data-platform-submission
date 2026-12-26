resource "google_service_account" "jenkins" {
  account_id   = "edai2-jenkins"
  display_name = "EDAI2 Jenkins VM"
}
# The VM has its own network. The default network allows SSH from any address.
resource "google_compute_network" "jenkins" {
  name                    = "edai2-jenkins"
  auto_create_subnetworks = false
}
resource "google_compute_subnetwork" "jenkins" {
  name                     = "edai2-jenkins"
  region                   = var.region
  network                  = google_compute_network.jenkins.id
  ip_cidr_range            = "10.90.0.0/28"
  private_ip_google_access = true
}
resource "google_compute_firewall" "iap_ssh" {
  name                    = "edai2-jenkins-iap-ssh"
  network                 = google_compute_network.jenkins.id
  source_ranges           = ["35.235.240.0/20"]
  target_service_accounts = [google_service_account.jenkins.email]
  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}
# Outbound only: packages, GitHub and the cluster endpoint.
resource "google_compute_router" "jenkins" {
  name    = "edai2-jenkins"
  region  = var.region
  network = google_compute_network.jenkins.id
}
resource "google_compute_router_nat" "jenkins" {
  name                               = "edai2-jenkins"
  router                             = google_compute_router.jenkins.name
  region                             = var.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}
# Jenkins history lives here and survives a VM replacement.
resource "google_compute_disk" "data" {
  name = "edai2-jenkins-data"
  zone = var.zone
  type = "pd-balanced"
  size = var.data_disk_gb
}
resource "google_compute_instance" "jenkins" {
  name                      = "edai2-jenkins"
  zone                      = var.zone
  machine_type              = var.machine_type
  allow_stopping_for_update = true
  boot_disk {
    initialize_params {
      image = "ubuntu-os-cloud/ubuntu-2404-lts-amd64"
      type  = "pd-balanced"
      size  = 50
    }
  }
  attached_disk {
    source      = google_compute_disk.data.id
    device_name = "jenkins-data"
  }
  # The VM gets no public address.
  network_interface {
    subnetwork = google_compute_subnetwork.jenkins.id
  }
  service_account {
    email  = google_service_account.jenkins.email
    scopes = ["cloud-platform"]
  }
  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }
  metadata = {
    enable-oslogin         = "TRUE"
    block-project-ssh-keys = "TRUE"
  }
  lifecycle {
    # A newer image in the family must not replace a working VM.
    ignore_changes = [boot_disk[0].initialize_params[0].image]
  }
}
