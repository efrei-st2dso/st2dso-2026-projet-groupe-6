output "api_url" {
  value = "https://${azurerm_container_app.coffre.ingress[0].fqdn}"
}

output "image" {
  description = "Image déployée (digest) : relue par les contrôles planifiés (E3, E4, E5)"
  value       = var.image
}

output "container_app_name" {
  value = azurerm_container_app.coffre.name
}
