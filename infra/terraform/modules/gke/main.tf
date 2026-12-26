resource "google_container_cluster" "edai2" {
  name                     = var.cluster_name
  location                 = var.zone
  remove_default_node_pool = true
  initial_node_count       = 1
  networking_mode          = "VPC_NATIVE"
  # Without this setting the cluster accepts NetworkPolicy objects and ignores them.
  datapath_provider = "ADVANCED_DATAPATH"
  workload_identity_config { workload_pool = "${var.project_id}.svc.id.goog" }
}
# Both pools start empty. initial_node_count leaves later sizes to the autoscaler.
resource "google_container_node_pool" "tools" {
  name               = "tools"
  location           = var.zone
  cluster            = google_container_cluster.edai2.name
  initial_node_count = 0
  node_config {
    machine_type = var.tools_machine_type
    image_type   = "COS_CONTAINERD"
    labels       = { "edai2.pool" = "tools" }
  }
  autoscaling {
    min_node_count = 0
    max_node_count = var.tools_max_nodes
  }
}
resource "google_container_node_pool" "agents" {
  name               = "agents"
  location           = var.zone
  cluster            = google_container_cluster.edai2.name
  initial_node_count = 0
  node_config {
    machine_type     = var.agents_machine_type
    min_cpu_platform = var.agents_min_cpu_platform
    image_type       = "COS_CONTAINERD"
    labels           = { "edai2.pool" = "agents" }
    # Only the model, the agent workers and the Substrate node program accept this mark.
    taint {
      key    = "edai2.pool"
      value  = "agents"
      effect = "NO_SCHEDULE"
    }
  }
  autoscaling {
    min_node_count = 0
    max_node_count = var.agents_max_nodes
  }
}
