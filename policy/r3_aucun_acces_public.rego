package main

import rego.v1

# R3 (E5, M1) – Aucun document n'est public : pas de conteneur public, et le compte interdit
# qu'un conteneur le devienne. Contrairement à Bricoleo, le coffre n'a aucune exception.
deny contains msg if {
	some r in input.resource_changes
	r.type == "azurerm_storage_container"
	r.change.after != null
	object.get(r.change.after, "container_access_type", "private") != "private"
	msg := sprintf("R3 – %s : conteneur public interdit (container_access_type doit valoir private)", [r.address])
}

deny contains msg if {
	some r in input.resource_changes
	r.type == "azurerm_storage_account"
	r.change.after != null
	object.get(r.change.after, "allow_nested_items_to_be_public", true) != false
	msg := sprintf("R3 – %s : le compte doit interdire les conteneurs publics (allow_nested_items_to_be_public = false)", [r.address])
}
