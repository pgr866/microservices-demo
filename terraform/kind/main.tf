module "argocd" {
  source   = "../modules/argocd"
  aks      = var.aks
  revision = var.revision
}

variable "revision" {
  type    = string
  default = "main"
}

variable "aks" {
  description = "With the values of values/aks/: whether what isn't the shop fits in its machine (cluster.yaml)."
  type        = bool
  default     = true
}
