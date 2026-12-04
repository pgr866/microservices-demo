mock_provider "azurerm" {
  mock_data "azurerm_subscription" {
    defaults = { id = "/subscriptions/00000000-0000-0000-0000-000000000000" }
  }
}

run "the_warning" {
  command = plan

  assert {
    condition     = toset([for n in azurerm_consumption_budget_subscription.credit.notification : n.threshold]) == toset([50, 80])
    error_message = "It warns at 50 and at 80 % of the credit."
  }
  assert {
    condition     = alltrue([for n in azurerm_consumption_budget_subscription.credit.notification : length(coalesce(n.contact_emails, [])) == 0 && n.contact_roles == tolist(["Owner"])])
    error_message = "It warns the owner of the subscription, whoever it is: no address is written in a public repository."
  }
}

run "from_the_middle_of_a_month" {
  command = plan
  variables { start = "2026-12-04T00:00:00Z" }
  expect_failures = [var.start]
}
