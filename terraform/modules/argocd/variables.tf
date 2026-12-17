variable "context" {
  description = "The cluster, by the name that kubectl has for it."
  type        = string
}

variable "revision" {
  description = "The branch, tag or commit of this repository that Argo CD deploys. It has to be on GitHub."
  type        = string
  default     = "main"
}

variable "aks" {
  description = "Whether the cluster is the one of AKS: with the values of aks/ over those of kind/, and an entrance from the internet."
  type        = bool
  default     = false
}
