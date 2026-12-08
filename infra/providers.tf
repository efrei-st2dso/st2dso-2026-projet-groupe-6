terraform {
  required_version = ">= 1.6"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.10"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # État Terraform dans le stockage commun du cours. Accès par l'identité du pipeline (OIDC),
  # jamais par la clé du compte de stockage (E2). Emplacement passé par -backend-config.
  backend "azurerm" {
    use_oidc         = true
    use_azuread_auth = true
    key              = "projet.tfstate"
  }
}

provider "azurerm" {
  features {}
  use_oidc                        = true
  resource_provider_registrations = "none" # l'identité n'a de droits que sur son resource group
  storage_use_azuread             = true   # le compte n'accepte pas de clé partagée : Terraform passe par Entra ID
}
