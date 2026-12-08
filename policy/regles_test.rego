package main

import rego.v1

# Tests des règles R1 à R5 : chaque règle refuse le cas dangereux et accepte le cas conforme.

plan(type, after) := {"resource_changes": [{"address": sprintf("%s.test", [type]), "type": type, "change": {"actions": ["create"], "after": after}}]}

compte_ok := {
	"min_tls_version": "TLS1_2", "https_traffic_only_enabled": true,
	"allow_nested_items_to_be_public": false, "shared_access_key_enabled": false,
}

image_ok := "ghcr.io/efrei-st2dso/st2dso-2026-projet-groupe-6@sha256:14c36348ab1bb7bfa2a659cd2e869b072ed9ef0ba4bcbe6971249950a309dbd2"

app(insecure, image) := {
	"ingress": [{"external_enabled": true, "allow_insecure_connections": insecure}],
	"template": [{"container": [{"image": image}]}],
}

# R1
test_r1_refuse_http if count(deny) == 1 with input as plan("azurerm_container_app", app(true, image_ok))
test_r1_accepte_https if count(deny) == 0 with input as plan("azurerm_container_app", app(false, image_ok))

# R2
test_r2_accepte_compte_conforme if count(deny) == 0 with input as plan("azurerm_storage_account", compte_ok)
test_r2_refuse_tls10 if count(deny) == 1 with input as plan("azurerm_storage_account", object.union(compte_ok, {"min_tls_version": "TLS1_0"}))
test_r2_refuse_http if count(deny) == 1 with input as plan("azurerm_storage_account", object.union(compte_ok, {"https_traffic_only_enabled": false}))

# R3
test_r3_refuse_conteneur_public if count(deny) == 1 with input as plan("azurerm_storage_container", {"container_access_type": "blob"})
test_r3_accepte_conteneur_prive if count(deny) == 0 with input as plan("azurerm_storage_container", {"container_access_type": "private"})
test_r3_refuse_compte_qui_autorise_le_public if count(deny) == 1 with input as plan("azurerm_storage_account", object.union(compte_ok, {"allow_nested_items_to_be_public": true}))

# R4
test_r4_refuse_cle_partagee if count(deny) == 1 with input as plan("azurerm_storage_account", object.union(compte_ok, {"shared_access_key_enabled": true}))
test_r4_refuse_cle_partagee_par_defaut if count(deny) == 1 with input as plan("azurerm_storage_account", object.remove(compte_ok, ["shared_access_key_enabled"]))

# R5
test_r5_refuse_tag_latest if count(deny) == 1 with input as plan("azurerm_container_app", app(false, "ghcr.io/efrei-st2dso/st2dso-2026-projet-groupe-6:latest"))
test_r5_refuse_autre_registre if count(deny) == 1 with input as plan("azurerm_container_app", app(false, "docker.io/pirate/coffre@sha256:14c36348ab1bb7bfa2a659cd2e869b072ed9ef0ba4bcbe6971249950a309dbd2"))
test_r5_accepte_digest if count(deny) == 0 with input as plan("azurerm_container_app", app(false, image_ok))
