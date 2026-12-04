module "argocd" {
  source   = "../modules/argocd"
  context  = "boutique-aks"
  aks      = true
  revision = var.revision
}

variable "revision" {
  description = "What Argo CD deploys. A branch with the images of the session (../push-images.sh); in the campaign, its tag."
  type        = string

  validation {
    condition     = var.revision != "main"
    error_message = "main follows every change, and has no images for AKS yet: a branch or a tag."
  }
}
