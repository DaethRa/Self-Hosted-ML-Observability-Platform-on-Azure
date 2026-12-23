variable "monthly_budget" {
  description = "Monthly Azure project budget"
  type        = number
  default     = 30
}

resource "azurerm_consumption_budget_resource_group" "mlops_budget" {
  name              = "mlops-monthly-budget"
  resource_group_id = azurerm_resource_group.mlops_rg.id

  amount     = var.monthly_budget
  time_grain = "Monthly"

  time_period {
    start_date = "2026-12-01T00:00:00Z"
    end_date   = "2027-12-01T00:00:00Z"
  }

  notification {
    enabled        = true
    threshold      = 80.0
    operator       = "GreaterThan"
    threshold_type = "Actual"

    contact_emails = [var.ops_alert_email]
  }

  notification {
    enabled        = true
    threshold      = 100.0
    operator       = "GreaterThan"
    threshold_type = "Actual"

    contact_emails = [var.ops_alert_email]
  }
}