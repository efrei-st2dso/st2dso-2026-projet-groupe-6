package main

import rego.v1

# R2 (E5) – Le stockage impose HTTPS et TLS 1.2 minimum. Attribut absent : refusé.
versions_tls := {"TLS1_2", "TLS1_3"}

deny contains msg if {
	some r in input.resource_changes
	r.type == "azurerm_storage_account"
	r.change.after != null
	not object.get(r.change.after, "min_tls_version", "") in versions_tls
	msg := sprintf("R2 – %s : TLS 1.2 minimum exigé (min_tls_version)", [r.address])
}

deny contains msg if {
	some r in input.resource_changes
	r.type == "azurerm_storage_account"
	r.change.after != null
	object.get(r.change.after, "https_traffic_only_enabled", false) != true
	msg := sprintf("R2 – %s : HTTPS obligatoire (https_traffic_only_enabled doit valoir true)", [r.address])
}
