package main

import rego.v1

# R5 (E3, M8) – L'application déploie une image désignée par son digest, jamais par un tag :
# le digest désigne un contenu précis, celui dont la signature a été vérifiée.
image_par_digest(image) if regex.match(`^ghcr\.io/[^@:]+@sha256:[0-9a-f]{64}$`, image)

deny contains msg if {
	some r in input.resource_changes
	r.type == "azurerm_container_app"
	r.change.after != null
	some template in r.change.after.template
	some conteneur in template.container
	not image_par_digest(object.get(conteneur, "image", ""))
	msg := sprintf("R5 – %s : image %v non désignée par son digest (…@sha256:…)", [r.address, object.get(conteneur, "image", "absente")])
}
