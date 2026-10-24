output "instance_group" {
  value = google_compute_instance_group_manager.this.instance_group
}

output "health_check" {
  value = try(google_compute_health_check.this[0].id, null)
}

output "port_name" {
  value = var.port_name
}
