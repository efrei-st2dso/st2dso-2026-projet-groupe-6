"""Configuration lue dans l'environnement. Aucun secret ici (exigence E2)."""
import json
import os

# Stockage : "local" (tests, poste de dev) ou "azure" (production, identité managée).
STOCKAGE = os.environ.get("STOCKAGE", "local")
DOSSIER_LOCAL = os.environ.get("DOSSIER_LOCAL", "/tmp/coffre")
STORAGE_ACCOUNT_URL = os.environ.get("STORAGE_ACCOUNT_URL", "")
CONTENEUR = os.environ.get("CONTENEUR", "coffre")

# URL publique du service, pour fabriquer le lien de dépôt envoyé au candidat.
# Vide : on reprend l'adresse par laquelle l'agent a appelé l'API (derrière le proxy HTTPS d'Azure).
URL_PUBLIQUE = os.environ.get("URL_PUBLIQUE", "").rstrip("/")

# Agents : identifiant -> empreinte SHA-256 de leur jeton. Seules les empreintes sont
# connues de l'application : le jeton lui-même n'est jamais stocké (ni dans le dépôt, ni en base).
AGENTS = json.loads(os.environ.get("AGENTS_SHA256", "{}"))

# Règles du dépôt de documents (menace M3).
TAILLE_MAX = int(os.environ.get("TAILLE_MAX", str(10 * 1024 * 1024)))  # 10 Mo par fichier
DOCUMENTS_MAX = 20  # par dossier
VALIDITE_LIEN_JOURS = 14
