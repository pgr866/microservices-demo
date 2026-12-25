variable "revision" {
  description = "The branch, tag or commit of this repository that Argo CD deploys. It has to be on GitHub."
  type        = string
  default     = "main"
}

variable "aks" {
  description = "Whether the cluster is the one of AKS: with the values of values/aks/ over those of values/, and an entrance from the internet."
  type        = bool
  default     = false
}
