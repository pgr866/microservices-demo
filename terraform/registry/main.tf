data "azurerm_client_config" "this" {}

resource "azurerm_container_registry" "this" {
  # Unique in all of Azure, always the same for this subscription, and it can't be read from it.
  name                = "boutique${substr(sha256(data.azurerm_client_config.this.subscription_id), 0, 8)}"
  resource_group_name = "boutique-registry" # ../bootstrap.sh
  location            = var.location
  sku                 = "Basic" # 10 GB: the ten images take 0.3

  # Without the user and password that it can have: in comes somebody of the directory, or the cluster with its
  # permission to read (../cluster/main.tf).
  admin_enabled = false
}

output "login_server" {
  description = "The name that the images start with. ../push-images.sh asks for it."
  value       = azurerm_container_registry.this.login_server
}

output "name" {
  description = "For az acr login, which lets docker in with who is in Azure."
  value       = azurerm_container_registry.this.name
}
