# Menaces

**Périmètre.** Le service : le coffre de Portelune (un agent crée un dossier et un lien de dépôt, le candidat dépose ses pièces sans compte, l'agent décide, suppression 30 jours après). Les données sont sensibles (identité, revenus). La chaîne : le dépôt GitHub, le pipeline GitHub Actions, le registre GHCR et la plateforme Azure. Acteurs : 3 développeurs Portelune, 1 développeur d'ESN (sans accès à la production), les agents, les candidats, un attaquant externe.

**Méthode (TP 1).** STRIDE sur les composants et les flux. Priorité = probabilité (1 à 3) × impact (1 à 3) : **haute de 6 à 9**, moyenne de 3 à 4. Contrôles détaillés dans `chaine.md`.

| Menace (STRIDE) | Cible | Exigence | Priorité | Contrôle |
|------------------|---------|-------|-----|------------------|
| **M1** Un agent lit le dossier d'un autre en changeant l'identifiant dans l'URL (I) | Service : API | Besoin du service | **Haute (9)** | Contrôle d'accès par agent + tests bloquants |
| **M2** Un lien de dépôt est deviné ou réutilisé (S) | Service : dépôt | Besoin du service | **Haute (6)** | Jeton aléatoire, expirant, stocké seulement en hash |
| **M3** Un fichier piégé ou énorme est déposé (T, D) | Service : dépôt | Besoin du service | Moyenne (4) | Types autorisés (PDF, PNG, JPEG), taille maximale |
| **M4** Les documents restent après 30 jours (I) | Service : stockage | Besoin du service | Moyenne (4) | Règle de cycle de vie du stockage (Terraform) |
| **M5** Un développeur met seul du code en prod (E) | Chaîne : dépôt | **E1** | **Haute (6)** | Relecture obligatoire + approbation du déploiement par une autre personne |
| **M6** Une PR modifie un workflow pour obtenir l'accès en écriture à Azure (E) | Chaîne : pipeline | **E1**, **E2** | **Haute (6)** | Identité PLAN (lecture) pour les PR, DEPLOY seulement via `production` |
| **M7** Un secret de prod est commité ou connu d'un développeur (I) | Chaîne : dépôt, plateforme | **E2** | **Haute (6)** | Aucun secret (OIDC, identité de l'appli, clés désactivées) + Gitleaks bloquant |
| **M8** L'image en prod n'est pas celle construite par le pipeline (T) | Chaîne : registre | **E3** | **Haute (6)** | Image signée + SBOM, vérification avant déploiement, déploiement par digest |
| **M9** Une action, un outil ou l'image de base est compromis en amont (T) | Chaîne : pipeline | **E3** | Moyenne (3) | Versions figées par SHA ou digest, Dependabot |
| **M10** Une faille critique est publiée dans une dépendance déjà en prod (E) | Chaîne : production | **E4** | **Haute (9)** | Scan quotidien de l'image en prod + Dependabot, correction par le chemin normal |
| **M11** Une configuration dangereuse est déployée (stockage public, HTTP) (I) | Chaîne : infra | **E5** | **Haute (6)** | Règles Rego bloquantes sur le plan Terraform |
| **M12** Quelqu'un modifie l'infra à la main dans Azure (T) | Chaîne : plateforme | **E5** | Moyenne (4) | Contrôle de dérive quotidien, qui ouvre une issue |
| **M13** Une attaque sur l'API (balayage, force brute) passe inaperçue (S, I) | Service en prod | **E6** | **Haute (6)** | Alerte Azure sur un pic d'erreurs 4xx, email à l'astreinte |

**Priorités.** D'abord **M1** et **M10** (9), puis les menaces sur la chaîne de livraison (**M5** à **M8**) : un seul compte ou une seule étape compromise y exposerait tous les dossiers d'un coup, comme lors de la fuite de l'an dernier.
