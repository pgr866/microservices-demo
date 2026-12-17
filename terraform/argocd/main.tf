module "argocd" {
  source   = "../modules/argocd"
  aks      = true
  revision = var.revision
}

variable "revision" {
  description = "What Argo CD deploys: main, with the images that the CD signed (ADR 0027), or in the campaign its tag."
  type        = string
}
