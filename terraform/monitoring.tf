variable "ops_alert_email" {
  description = "Email for infrastructure alerts"
  type        = string
}

resource "azurerm_monitor_action_group" "mlops_alerts" {
  name                = "mlops-alerts"
  resource_group_name = azurerm_resource_group.mlops_rg.name
  short_name          = "mlopsalerts"

  email_receiver {
    name                    = "operator"
    email_address           = var.ops_alert_email
    use_common_alert_schema = true
  }
}

resource "azurerm_monitor_metric_alert" "high_cpu" {
  name                = "mlops-high-cpu"
  resource_group_name = azurerm_resource_group.mlops_rg.name
  scopes              = [azurerm_linux_virtual_machine.vm.id]

  description = "High CPU utilization on ML Observability VM"
  severity    = 2
  frequency   = "PT1M"
  window_size = "PT5M"

  criteria {
    metric_namespace = "Microsoft.Compute/virtualMachines"
    metric_name      = "Percentage CPU"
    aggregation      = "Average"
    operator         = "GreaterThan"
    threshold        = 85
  }

  action {
    action_group_id = azurerm_monitor_action_group.mlops_alerts.id
  }
}

resource "azurerm_monitor_metric_alert" "vm_unavailable" {
  name                = "mlops-vm-unavailable"
  resource_group_name = azurerm_resource_group.mlops_rg.name
  scopes              = [azurerm_linux_virtual_machine.vm.id]

  description = "Azure VM availability degraded"
  severity    = 1
  frequency   = "PT1M"
  window_size = "PT5M"

  criteria {
    metric_namespace = "Microsoft.Compute/virtualMachines"
    metric_name      = "VmAvailabilityMetric"
    aggregation      = "Average"
    operator         = "LessThan"
    threshold        = 1
  }

  action {
    action_group_id = azurerm_monitor_action_group.mlops_alerts.id
  }
}