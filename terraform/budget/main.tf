data "azurerm_subscription" "this" {}

# It warns, and stops nothing. What stops is the spending limit of the account: with the credit gone, Azure turns
# everything off and charges nothing. It isn't a brake for a session either: the costs arrive 8 to 24 hours late.
resource "azurerm_consumption_budget_subscription" "credit" {
  name            = "credit"
  subscription_id = data.azurerm_subscription.this.id

  # All the credit, in euros: Azure gives it in dollars, 91, and counts what is spent in the currency of the account. By
  # year and not by month: it doesn't come back. The years are those of the calendar, so on 1 January it counts from 0
  # again, without what was spent in December: a euro or two.
  amount     = var.credit
  time_grain = "Annually"
  time_period {
    start_date = var.start
    end_date   = "2027-11-01T00:00:00Z" # the credit itself expires on 12 November 2027
  }

  dynamic "notification" {
    for_each = [50, 80]
    content {
      threshold = notification.value
      operator  = "GreaterThanOrEqualTo"
      # To whoever owns the subscription, and so without writing an address anywhere.
      contact_roles = ["Owner"]
    }
  }
}
