# The warning of what is spent. Free, and apart from everything else: it has to be there while the rest comes and
# goes, and if this account doesn't let it be created, nothing else notices.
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
    key              = "budget.tfstate"
    use_azuread_auth = true
  }
}

# The subscription comes from the environment, ARM_SUBSCRIPTION_ID, and who enters, from az login or from GitHub.
# Its services are turned on by ../bootstrap.sh, not from here.
provider "azurerm" {
  features {}
}
