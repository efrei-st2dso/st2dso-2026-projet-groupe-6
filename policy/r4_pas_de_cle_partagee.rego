package main

import rego.v1

# R4 (E2, M7) – Le compte de stockage n'accepte pas de clé partagée : une clé de compte est un
# secret de production qui donne tous les droits et n'expire pas (cas du TP 2). L'application
# et le pipeline n'y accèdent que par identité.
deny contains msg if {
	some r in input.resource_changes
	r.type == "azurerm_storage_account"
	r.change.after != null
	object.get(r.change.after, "shared_access_key_enabled", true) != false
	msg := sprintf("R4 – %s : l'accès par clé partagée doit être désactivé (shared_access_key_enabled = false)", [r.address])
}
