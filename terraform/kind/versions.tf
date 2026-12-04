# The same Argo CD on a small cluster of kind of its own, to apply and destroy for real what ../argocd does in AKS.
# Its state is a file here, which goes with the cluster.
terraform {
  required_version = "~> 1.17.3"

  required_providers {
    helm = {
      source  = "hashicorp/helm"
      version = "3.3.0"
    }
  }
}

provider "helm" {
  kubernetes = {
    config_path    = "~/.kube/config"
    config_context = "kind-terraform"
  }
}
