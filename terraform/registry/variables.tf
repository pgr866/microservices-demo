variable "location" {
  description = "The region, the same as that of the cluster: from another one, each download crosses Europe and is paid for."
  type        = string
  default     = "spaincentral"

  validation {
    condition     = contains(["spaincentral", "belgiumcentral"], var.location)
    error_message = "The cluster can only be in spaincentral or belgiumcentral (../cluster/limits.tf)."
  }
}
