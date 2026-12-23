data "azurerm_client_config" "current" {}

resource "azurerm_key_vault" "mlops" {
  name                = "mlops-kv-${random_id.storage_id.hex}"
  location            = azurerm_resource_group.mlops_rg.location
  resource_group_name = azurerm_resource_group.mlops_rg.name

  tenant_id = data.azurerm_client_config.current.tenant_id
  sku_name  = "standard"

  enable_rbac_authorization  = true
  soft_delete_retention_days = 7
  purge_protection_enabled   = false
}

resource "azurerm_role_assignment" "vm_key_vault_access" {
  scope                = azurerm_key_vault.mlops.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_linux_virtual_machine.vm.identity[0].principal_id

  skip_service_principal_aad_check = true
}

resource "azurerm_role_assignment" "key_vault_admin" {
  scope                = azurerm_key_vault.mlops.id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = data.azurerm_client_config.current.object_id
}

output "key_vault_name" {
  value = azurerm_key_vault.mlops.name
}