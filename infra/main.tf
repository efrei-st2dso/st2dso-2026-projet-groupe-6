locals {
  prefixe = "projet-g6"
}

data "azurerm_resource_group" "rg" {
  name = var.resource_group_name
}

resource "random_string" "suffixe" {
  length  = 6
  upper   = false
  special = false
}

# --- Stockage des documents ---------------------------------------------------------------

resource "azurerm_storage_account" "coffre" {
  name                     = "stprojetg6${random_string.suffixe.result}"
  resource_group_name      = data.azurerm_resource_group.rg.name
  location                 = var.location
  account_tier             = "Standard"
  account_replication_type = "LRS"

  min_tls_version                 = "TLS1_2" # R2
  https_traffic_only_enabled      = true     # R2
  allow_nested_items_to_be_public = false    # R3 : aucun conteneur ne peut devenir public
  shared_access_key_enabled       = false    # R4 / E2 : pas de clé de compte, accès par identité uniquement
  default_to_oauth_authentication   = true
  infrastructure_encryption_enabled = true # double chiffrement au repos (Trivy AZU-0061), sans coût
}

resource "azurerm_storage_container" "coffre" {
  name                  = "coffre"
  storage_account_id    = azurerm_storage_account.coffre.id
  container_access_type = "private" # R3
}

# M4 : les dossiers décidés (préfixe decides/) sont supprimés 30 jours après la décision.
resource "azurerm_storage_management_policy" "suppression" {
  storage_account_id = azurerm_storage_account.coffre.id

  rule {
    name    = "suppression-30-jours-apres-decision"
    enabled = true
    filters {
      prefix_match = ["coffre/decides/"]
      blob_types   = ["blockBlob"]
    }
    actions {
      base_blob {
        delete_after_days_since_modification_greater_than = 30
      }
    }
  }
}

# --- Identité de l'application : accès au seul conteneur, sans secret ----------------------

resource "azurerm_user_assigned_identity" "coffre" {
  name                = "id-${local.prefixe}-coffre"
  resource_group_name = data.azurerm_resource_group.rg.name
  location            = var.location
}

resource "azurerm_role_assignment" "coffre_blob" {
  scope                = azurerm_storage_container.coffre.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.coffre.principal_id
  principal_type       = "ServicePrincipal"
}

# --- Application ------------------------------------------------------------------------------

resource "azurerm_container_app" "coffre" {
  name                         = "${local.prefixe}-coffre"
  container_app_environment_id = var.container_app_environment_id
  resource_group_name          = data.azurerm_resource_group.rg.name
  revision_mode                = "Single"

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.coffre.id]
  }

  template {
    min_replicas = 0
    max_replicas = 2

    container {
      name   = "coffre"
      image  = var.image # digest signé et vérifié par le pipeline (E3, R5)
      cpu    = 0.25
      memory = "0.5Gi"

      env {
        name  = "STOCKAGE"
        value = "azure"
      }
      env {
        name  = "STORAGE_ACCOUNT_URL"
        value = azurerm_storage_account.coffre.primary_blob_endpoint
      }
      env {
        name  = "CONTENEUR"
        value = azurerm_storage_container.coffre.name
      }
      env {
        name  = "AZURE_CLIENT_ID" # identité managée utilisée par l'application (pas un secret)
        value = azurerm_user_assigned_identity.coffre.client_id
      }
      env {
        name  = "AGENTS_SHA256"
        value = jsonencode(var.agents_sha256)
      }

      liveness_probe {
        transport = "HTTP"
        path      = "/health"
        port      = 8000
      }
    }
  }

  ingress {
    external_enabled           = true
    target_port                = 8000
    allow_insecure_connections = false # R1 : HTTPS uniquement
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  depends_on = [azurerm_role_assignment.coffre_blob]
}

# --- E6 : détection d'une attaque et alerte -----------------------------------------------------

resource "azurerm_monitor_action_group" "astreinte" {
  name                = "ag-${local.prefixe}-astreinte"
  resource_group_name = data.azurerm_resource_group.rg.name
  short_name          = "coffreg6"

  email_receiver {
    # Nom changé pour qu'Azure renvoie l'email de vérification (l'adresse doit être confirmée pour recevoir les alertes)
    name                    = "astreinte-luka"
    email_address           = var.alerte_email
    use_common_alert_schema = true
  }

  email_receiver {
    name                    = "astreinte-esteban"
    email_address           = var.alerte_email_2
    use_common_alert_schema = true
  }
}

# Un pic de réponses 4xx (401 : jetons d'agent essayés, 404 : liens de dépôt ou dossiers devinés)
# signale un balayage ou une attaque par force brute. Usage normal : quelques 4xx par heure.
resource "azurerm_monitor_metric_alert" "attaque" {
  name                = "alerte-${local.prefixe}-pic-4xx"
  resource_group_name = data.azurerm_resource_group.rg.name
  scopes              = [azurerm_container_app.coffre.id]
  description         = "Plus de 20 réponses 4xx en 5 minutes sur le coffre : balayage ou force brute probable (E6)."
  severity            = 1
  frequency           = "PT1M"
  window_size         = "PT5M"

  criteria {
    metric_namespace = "Microsoft.App/containerapps"
    metric_name      = "Requests"
    aggregation      = "Total"
    operator         = "GreaterThan"
    threshold        = 20

    dimension {
      name     = "statusCodeCategory"
      operator = "Include"
      values   = ["4xx"]
    }
  }

  action {
    action_group_id = azurerm_monitor_action_group.astreinte.id
  }
}
