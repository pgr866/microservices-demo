# The registry of images. Apart from the cluster, so that destroying the cluster doesn't take the images that the
# campaign measures; and it costs every day, used or not: it is created when somebody needs it.
terraform {
  required_version = "~> 1.17.3"

  required_providers {
    # The exact version, and .terraform.lock.hcl its fingerprint: a new one may change a default, and with it what
    # is measured.
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "5.16.0"
    }
  }

  # Where what was created is written down. The name of the account isn't here: it is in state.tfbackend, which
  # ../bootstrap.sh writes (terraform init -backend-config=../state.tfbackend).
  backend "azurerm" {
    container_name   = "tfstate"
    key              = "registry.tfstate"
    use_azuread_auth = true
  }
}

# The subscription comes from the environment, ARM_SUBSCRIPTION_ID, and who enters, from az login or from GitHub.
# Its services are turned on by ../bootstrap.sh, not from here.
provider "azurerm" {
  features {}
}
