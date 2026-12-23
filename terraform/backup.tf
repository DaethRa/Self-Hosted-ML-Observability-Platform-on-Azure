resource "azurerm_storage_container" "backups" {
  name                  = "mlops-backups"
  storage_account_name  = azurerm_storage_account.mlflow_storage.name
  container_access_type = "private"
}