variable "location" {
  description = "The region. belgiumcentral if there are no machines free in spaincentral: with those prices, 8 % more."
  type        = string
  default     = "spaincentral"

  validation {
    condition     = contains(local.regions, var.location)
    error_message = "This subscription has no machines for the cluster in ${var.location}: only in ${join(" and ", local.regions)}."
  }
}

variable "zone" {
  description = <<-EOT
    The building of the region where the three machines go, all in the same one: between two of them each call takes a
    little longer, and which pod falls where changes with each deployment. Another one if it has no machines free, and
    then also in the other session of the campaign.
  EOT
  type        = string
  default     = "1"

  validation {
    condition     = contains(["1", "2", "3"], var.zone)
    error_message = "A single zone: 1, 2 or 3."
  }
}

variable "kubernetes_version" {
  description = "With its patch, and the same as kind/cluster.yaml (ADR 0001)."
  type        = string
  default     = "1.36.4"

  validation {
    condition     = can(regex("^\\d+\\.\\d+\\.\\d+$", var.kubernetes_version))
    error_message = "With its patch, as 1.36.4: with 1.36 alone, Azure would choose it, and the two sessions of the campaign could get two."
  }
}

variable "app_size" {
  description = "The machines of the shop."
  type        = string
  default     = "Standard_D2ds_v4"

  validation {
    condition     = contains(keys(local.sizes), var.app_size)
    error_message = "${var.app_size} isn't one of ${join(", ", keys(local.sizes))}: limits.tf says why."
  }
}

variable "app_count" {
  description = "How many. Two, so that each replica of C and D has its own."
  type        = number
  default     = 2
}

variable "tools_size" {
  description = "The machine of the tools and the load."
  type        = string
  default     = "Standard_D2ds_v4"

  validation {
    condition     = contains(keys(local.sizes), var.tools_size)
    error_message = "${var.tools_size} isn't one of ${join(", ", keys(local.sizes))}: limits.tf says why."
  }
}
