package main

import rego.v1

# R1 (E5, M2) – L'application exposée sur Internet refuse le HTTP : les jetons d'agent
# et les liens de dépôt ne doivent jamais circuler en clair.
deny contains msg if {
	some r in input.resource_changes
	r.type == "azurerm_container_app"
	some ingress in r.change.after.ingress
	ingress.external_enabled == true
	object.get(ingress, "allow_insecure_connections", false) != false
	msg := sprintf("R1 – %s : l'application exposée accepte le HTTP (allow_insecure_connections doit valoir false)", [r.address])
}
