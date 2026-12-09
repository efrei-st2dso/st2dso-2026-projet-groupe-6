variable "resource_group_name" {
  description = "Resource group du projet, créé par le formateur"
  type        = string
}

variable "location" {
  description = "Région Azure"
  type        = string
  default     = "francecentral"
}

variable "container_app_environment_id" {
  description = "Environnement Container Apps partagé (lu, jamais créé)"
  type        = string
}

variable "image" {
  description = "Image à déployer, désignée par son digest signé : ghcr.io/…@sha256:…"
  type        = string
  validation {
    condition     = can(regex("^ghcr\\.io/.+@sha256:[0-9a-f]{64}$", var.image))
    error_message = "L'image doit être désignée par son digest (…@sha256:…), jamais par un tag."
  }
}

variable "agents_sha256" {
  description = "Agents autorisés : identifiant -> empreinte SHA-256 de leur jeton (aucun jeton en clair)"
  type        = map(string)
}

variable "alerte_email" {
  description = "Adresse prévenue en cas d'attaque détectée (E6)"
  type        = string
}

variable "alerte_email_2" {
  description = "Deuxième adresse prévenue en cas d'attaque détectée (E6)"
  type        = string
}
