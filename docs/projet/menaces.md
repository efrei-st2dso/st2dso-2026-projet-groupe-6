# Menaces

## Périmètre

**Le service** : le coffre de documents de Portelune. Un agent crée une demande de dossier et obtient un lien de dépôt, qu'il envoie au candidat. Le candidat dépose ses pièces par ce lien, sans compte. L'agent consulte les documents de ses dossiers et décide (retenu ou non retenu). Les documents sont supprimés 30 jours après la décision. Ce sont des données personnelles sensibles (identité, revenus, avis d'imposition) : c'est leur fuite qui a motivé le projet.

**La chaîne** : le dépôt GitHub (code, infrastructure Terraform, workflows), le pipeline GitHub Actions, le registre d'images GHCR et la plateforme Azure (Container Apps, stockage Blob, identités). Acteurs : 3 développeurs Portelune, 1 développeur d'ESN (contribue au code, aucun accès à la production), les agents, les candidats, un attaquant externe.

**Méthode** (TP 1) : STRIDE sur les flux et les composants, priorité = probabilité (1 à 3) × impact (1 à 3). **6 à 9 : haute**, 3 à 4 : moyenne, 1 à 2 : basse. Chaque menace est reliée à une exigence (E1 à E6) ou au besoin du service, et au contrôle de la chaîne qui la couvre (détaillé dans `chaine.md`).

## Menaces retenues

| Menace | Cible (service ou chaîne) | Exigence concernée | Priorité | Contrôle qui la couvre |
|---|---|---|---|---|
| **M1** – Un agent lit les documents d'un dossier qui n'est pas le sien en changeant l'identifiant dans l'URL (IDOR). *Information disclosure* | Service : API agent | Besoin « seul l'agent en charge » | **Haute** (3 × 3 = 9) | Contrôle d'accès par agent dans le code + **tests d'autorisation bloquants** dans le pipeline |
| **M2** – Le lien de dépôt est deviné ou réutilisé : un tiers dépose des fichiers dans le dossier d'un candidat. *Spoofing* | Service : lien de dépôt | Besoin « dépôt sans compte » | **Haute** (2 × 3 = 6) | Jeton aléatoire de 256 bits, expirant, valable pour un seul dossier, jamais en clair en base + test bloquant |
| **M3** – Un fichier piégé ou énorme est déposé (exécutable, HTML, saturation du stockage). *Tampering / DoS* | Service : dépôt | Besoin « dépôt sans compte » | Moyenne (2 × 2 = 4) | Liste blanche de types (PDF, JPEG, PNG), taille maximale, `Content-Disposition: attachment` |
| **M4** – Les documents restent après les 30 jours prévus (exposition prolongée en cas de fuite, non-conformité RGPD). *Information disclosure* | Service : stockage | Besoin « suppression à 30 jours » | Moyenne (2 × 2 = 4) | Suppression planifiée + règle de cycle de vie du stockage définie en Terraform |
| **M5** – Un développeur (dont celui de l'ESN) fait arriver seul du code en production : push direct sur `main`, auto-approbation, contournement par un administrateur. *Elevation of privilege* | Chaîne : dépôt | **E1** | **Haute** (2 × 3 = 6) | Ruleset sur `main` (PR obligatoire, 1 approbation d'une autre personne, checks verts, sans contournement) + environnement `production` avec approbation |
| **M6** – Une pull request modifie un workflow pour utiliser l'identité de déploiement ou exfiltrer un jeton (« pwn request »). *Elevation of privilege* | Chaîne : pipeline | **E1**, **E2** | **Haute** (2 × 3 = 6) | Deux identités Azure : **PLAN** (lecture) pour les PR, **DEPLOY** réservée au déploiement depuis `main`, via l'environnement `production` |
| **M7** – Un secret de production (clé de stockage, mot de passe) est commité ou connu d'un développeur, puis fuit. *Information disclosure* | Chaîne : dépôt et plateforme | **E2** | **Haute** (2 × 3 = 6) | Aucun secret : OIDC pour le pipeline, identité managée pour l'application, accès par clé partagée désactivé. **Gitleaks** bloquant sur tout l'historique |
| **M8** – L'image en production n'est pas celle construite par le pipeline (tag `latest` déplacé dans le registre, image poussée à la main). *Tampering* | Chaîne : registre | **E3** | **Haute** (2 × 3 = 6) | Image **signée** (Cosign, sans clé) avec **SBOM attesté** ; signature vérifiée avant déploiement ; déploiement **par digest** |
| **M9** – Une action GitHub, un outil ou une image de base est compromis en amont et exécuté par le pipeline (cas `tj-actions`, Trivy 2026). *Tampering* | Chaîne : pipeline | **E3** | Moyenne (1 × 3 = 3) | Épinglage par SHA ou digest, sommes SHA-256 des outils, Dependabot pour les mises à jour |
| **M10** – Une vulnérabilité critique est publiée dans une dépendance de l'image déjà en production, et personne ne le voit avant des semaines. *Elevation of privilege* | Chaîne : production | **E4** | **Haute** (3 × 3 = 9) | **Scan quotidien** (Trivy) du digest en production + Dependabot + alerte ; chemin de correction court (PR, approbation, déploiement) |
| **M11** – Une configuration dangereuse est déployée (stockage public, HTTP accepté, TLS ancien). *Information disclosure* | Chaîne : infrastructure | **E5** | **Haute** (2 × 3 = 6) | Checkov et Trivy config (signalement) + **règles Rego bloquantes** sur le plan Terraform |
| **M12** – Quelqu'un modifie l'infrastructure à la main dans le portail Azure (ouvre le stockage, change l'image), sans que ce soit vu. *Tampering* | Chaîne : plateforme | **E5** | Moyenne (2 × 2 = 4) | **Détection de dérive** : `terraform plan` planifié avec l'identité PLAN, alerte si l'état réel diffère du code |
| **M13** – Une attaque en production (essais de jetons de dépôt, balayage d'identifiants de dossiers) passe inaperçue. *Spoofing / Information disclosure* | Service en production | **E6** | **Haute** (2 × 3 = 6) | Journaux de l'API centralisés + **règle d'alerte** (pics de 401/403/404) qui prévient une personne par e-mail |

## Priorités

Les menaces hautes guident la chaîne : **M1** et **M10** (9) en premier, puis celles qui touchent la chaîne de livraison (**M5**, **M6**, **M7**, **M8**). C'est par là qu'une seule erreur ou un seul compte compromis exposerait tous les dossiers d'un coup, comme lors de la fuite de l'an dernier.
