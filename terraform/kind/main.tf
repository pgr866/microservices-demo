module "argocd" {
  source   = "../modules/argocd"
  context  = "kind-terraform"
  aks      = var.aks
  revision = var.revision
}

variable "revision" {
  type    = string
  default = "main"
}

variable "aks" {
  description = "With the values of aks/: whether what isn't the shop fits in its machine (cluster.yaml)."
  type        = bool
  default     = true
}
