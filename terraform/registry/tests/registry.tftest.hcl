mock_provider "azurerm" {
  mock_data "azurerm_client_config" {
    defaults = { subscription_id = "00000000-0000-0000-0000-000000000000" }
  }
}

run "the_registry" {
  command = plan

  assert {
    condition     = azurerm_container_registry.this.sku == "Basic"
    error_message = "The Basic one costs 0.15 € a day; the next one, four times more."
  }
  assert {
    condition     = azurerm_container_registry.this.admin_enabled == false
    error_message = "No user and password for the registry."
  }
  assert {
    condition     = can(regex("^boutique[0-9a-f]{8}$", azurerm_container_registry.this.name))
    error_message = "Its name is unique in all of Azure, and nothing of the subscription can be read from it."
  }
}

run "another_region" {
  command = plan
  variables { location = "francecentral" }
  expect_failures = [var.location]
}
