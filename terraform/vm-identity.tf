resource "azurerm_role_assignment" "vm_acr_pull" {
  scope                = azurerm_container_registry.acr.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_linux_virtual_machine.vm.identity[0].principal_id

  skip_service_principal_aad_check = true
}

resource "azurerm_role_assignment" "vm_acr_reader" {
  scope                = azurerm_container_registry.acr.id
  role_definition_name = "Reader"
  principal_id         = azurerm_linux_virtual_machine.vm.identity[0].principal_id

  skip_service_principal_aad_check = true
}

resource "azurerm_role_assignment" "vm_blob_access" {
  scope                = azurerm_storage_account.mlflow_storage.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_linux_virtual_machine.vm.identity[0].principal_id

  skip_service_principal_aad_check = true
}