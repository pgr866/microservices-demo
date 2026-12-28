# Apart from the cluster, and after it: otherwise Terraform would have to enter a cluster that doesn't exist yet. It goes with
# the cluster, without destroying it: the next time, Terraform sees that it isn't there, and installs it.
terraform {
  required_version = "~> 1.17.3"

  required_providers {
    helm = {
      source  = "hashicorp/helm"
      version = "3.3.0"
    }
  }

  # As in ../cluster/versions.tf.
  backend "azurerm" {
    container_name   = "tfstate"
    key              = "argocd.tfstate"
    use_azuread_auth = true
  }
}

# The cluster by its name, and never «the one that kubectl is on»: that one is usually kind.
provider "helm" {
  kubernetes = {
    config_path    = "~/.kube/config"
    config_context = "boutique-aks" # the credentials of ../cluster
  }
}
