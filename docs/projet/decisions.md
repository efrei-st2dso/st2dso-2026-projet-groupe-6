# Décisions

Liens utiles : dépôt `efrei-st2dso/st2dso-2026-projet-groupe-6`. Les runs cités sont dans l'onglet Actions, les commits dans l'historique de `main`.

## 1. Ce qui bloque la mise en production (E1, E4)

### Contexte

Quatre développeurs, dont un d'une ESN en mission, livrent plusieurs fois par semaine. Personne ne doit pouvoir mettre seul du code en production (E1), et une faille critique doit être corrigée en production en moins de 72 heures, week-end compris (E4). Un contrôle qui bloque trop souvent sans raison finit désactivé : il faut bloquer peu, mais sur ce qui compte.

### Options étudiées

- **Qui valide** : (a) relecture de PR seule ; (b) relecture de PR **et** approbation séparée du déploiement ; (c) déploiement manuel par une personne « ops ».
- **Quelles failles bloquent** : (a) toute faille HIGH et CRITICAL ; (b) CRITICAL seulement, et seulement si un correctif existe ; (c) rien de bloquant, un simple rapport.
- **Scanners d'infrastructure** (Checkov, Trivy config) : (a) bloquants ; (b) en rapport, et nos propres règles Rego bloquantes.

### Choix

- **Deux validations humaines distinctes** :
  - un ruleset sur `main`, sans contournement : PR obligatoire, 1 approbation, la dernière modification doit être approuvée par quelqu'un d'autre que son auteur, approbation annulée si on pousse de nouveaux commits ;
  - un environnement GitHub `production`, avec relecteurs obligatoires, interdiction de s'auto-approuver et seule la branche `main` autorisée.
- **Seule l'identité Azure de déploiement peut écrire en production**, et Azure ne la délivre qu'aux jobs qui déclarent `environment: production` (décision 2). Le développeur ESN contribue par PR ; en réel, il ne ferait pas partie des relecteurs de l'environnement `production`, donc il ne pourrait jamais déclencher l'accès à la production.
- **Bloquant à la construction** : secret détecté (Gitleaks), test en échec, faille **CRITICAL avec correctif disponible** dans l'image (Trivy `--severity CRITICAL --ignore-unfixed`), règles Rego R1 à R5 violées par le plan Terraform.
- **Non bloquant** : rapports Trivy complets, SBOM, Checkov et Trivy config (rapports).
- **Pour tenir les 72 h** :
  - Dependabot tous les jours (pip, image de base, actions) ;
  - un scan quotidien de l'image **réellement en production**, qui ouvre une issue en cas de faille critique ;
  - un contrôle quotidien que les protections E1 sont toujours en place.

### Options écartées et pourquoi

- **Relecture de PR seule** : celui qui fusionne déclenche le déploiement, donc une seule personne complice ou distraite suffit. L'approbation séparée du déploiement ajoute un second regard au dernier moment.
- **Déploiement manuel par un « ops »** : contraire à la contrainte « déployé par le pipeline, jamais à la main », et cette personne aurait des droits permanents sur la production.
- **Bloquer sur HIGH** : beaucoup de bruit sur l'image de base, sans action possible. L'équipe finirait par contourner le contrôle.
- **Bloquer les failles sans correctif** : on bloquerait toutes les livraisons sans rien pouvoir corriger, y compris la livraison qui corrige autre chose.
- **Checkov et Trivy config bloquants** : ils signalent des points qu'on accepte (point de terminaison privé, clé gérée par le client, réplication géographique ; voir `chaine.md`). Nos règles Rego encodent précisément ce qu'on refuse, avec des tests.

### Risque accepté

- **Les approbateurs le week-end** : pour tenir les 72 h, il faut deux personnes disponibles (l'auteur du correctif et une autre personne pour relire et approuver le déploiement). Sans astreinte organisée, le délai peut être dépassé.
- **La fenêtre de détection** : le scan de la production est quotidien, donc une faille peut rester jusqu'à 24 h avant qu'on la voie.
- **Les failles critiques sans correctif** passent le contrôle : on les voit dans le rapport, mais on ne peut pas les corriger nous-mêmes.
- **Les rôles en classe** : les membres sont administrateurs du dépôt, donc pourraient modifier les règles. En réel, le développeur ESN aurait le rôle « Write ». La modification des règles est repérée par le contrôle quotidien, mais seulement le lendemain.

### Trace (commit ou run)

- Déploiement derrière l'environnement `production` : commit `88d4f08`.
- Contrôles quotidiens E4 et E1 : commit `c92bfb6`, run vert `exploitation #4` (48129760304).
- Déploiement approuvé par une autre personne que celle qui a fusionné : `ci #18` (run 48080784822), PR fusionnée par Mitseww, déploiement approuvé par Ferout.
- Déploiement refusé quand il était inutile : `ci #22` (run 48127437558).
- Plan bloqué par les règles : PR #5, run rouge 48040544488, puis vert 48041537772.

## 2. Accès du pipeline à la plateforme et secrets (E2)

### Contexte

Le pipeline doit lire l'infrastructure sur les PR et la modifier au déploiement. L'application doit lire et écrire les documents des candidats. Aucun secret de production ne doit être dans le dépôt ni connu d'un développeur (E2). La fuite à l'origine du projet venait d'une boîte mail compromise : un secret qui circule est un secret qui fuit.

### Options étudiées

- **Pipeline vers Azure** : (a) un secret de principal de service stocké dans les secrets GitHub ; (b) une identité fédérée par OIDC, sans aucun secret stocké.
- **Nombre d'identités** : (a) une seule identité pour tout ; (b) une identité en **lecture** pour les PR et `main`, une identité de **déploiement** réservée à l'environnement `production`.
- **Application vers le stockage** : (a) une chaîne de connexion ou une clé de compte en variable d'environnement ; (b) une identité managée de l'application avec un rôle limité au conteneur.
- **Authentification des agents** : (a) SSO de l'entreprise (Entra ID) ; (b) des jetons d'agent dont seul le hash SHA-256 est déployé.

### Choix

- **OIDC avec deux identités** : `PLAN`, en lecture seule, pour les PR et `main` ; `DEPLOY` (Contributor sur le resource group), accordée par Azure seulement au sujet `environment:production`.
- **Le plan des PR ne lit pas les secrets** (`-refresh=false`) : l'identité de lecture n'a même pas besoin de lire les secrets de l'application.
- **L'application utilise son identité managée** `id-projet-g6-coffre`, avec le rôle Storage Blob Data Contributor **sur le seul conteneur** `coffre`.
- **Les clés partagées du stockage sont désactivées** (`shared_access_key_enabled = false`) : même un administrateur ne peut pas obtenir de clé. La règle Rego R4 l'impose, et le contrôle quotidien vérifie qu'elle n'a pas été réactivée.
- **Les jetons d'agent ne sont jamais stockés** : seul leur hash SHA-256 est dans `infra/agents.auto.tfvars.json`, comparé en temps constant.
- **Gitleaks bloque toute PR** qui contient un secret.

### Options écartées et pourquoi

- **Secret de principal de service** : un secret valable des mois, lisible par tout workflow qui y a accès, et à faire tourner à la main. Avec OIDC, le jeton dure quelques minutes et n'existe que pendant le job.
- **Une seule identité** : une PR modifiée par n'importe quel contributeur, ESN compris, pourrait alors écrire en production.
- **Clé ou chaîne de connexion pour le stockage** : c'est exactement le type de secret qui finit copié dans un fichier ou un message. L'identité managée n'a rien à copier.
- **SSO Entra ID pour les agents** : c'est la bonne cible, mais il faut l'annuaire de Portelune, hors de portée du projet.

### Risque accepté

- **Les jetons d'agent de démonstration** : celui qui les a générés les connaît, et ils ne sont pas renouvelés automatiquement. C'est acceptable pour des comptes de démonstration et des documents de test. En production réelle, on passerait au SSO.
- **Les identités sont fournies par le formateur** : on dépend de la justesse de leurs droits (vérifiée en lisant `AZURE.md` et en observant les refus, voir `exploitation #1`).
- **Les variables du dépôt sont lisibles** (identifiants d'identités, adresse d'alerte) : ce ne sont pas des secrets, elles ne permettent rien sans le jeton OIDC.

### Trace (commit ou run)

- Accès OIDC : commit `7a4b9c1`.
- Identité managée, clé partagée désactivée, règle R4 : commit `88d4f08`.
- Plan des PR sans lecture des secrets : commit `86e4a3f` (PR #8), après l'échec `exploitation #1` (run 48049923459, issue #7).
- Gitleaks à chaque run `ci`, par exemple `ci #18` (run 48080784822).

## 3. Preuve de ce qui tourne en production (E3)

### Contexte

Après un incident, Portelune doit pouvoir répondre : quel code, quelles dépendances et quel pipeline ont produit la version en production (E3) ? Un tag comme `latest` ou `v1` peut être déplacé, et une image peut être remplacée dans le registre.

### Options étudiées

- **Référencer l'image** : (a) par tag ; (b) par **digest** (`sha256:…`), qui ne change pas si le contenu ne change pas.
- **Prouver l'origine** : (a) se fier au registre ; (b) **signer** l'image avec Cosign, sans clé (identité du workflow GitHub), et **vérifier** la signature avant de déployer.
- **Lister les dépendances** : (a) `requirements.txt` ; (b) un **SBOM CycloneDX** généré depuis l'image et **attesté** (signé et attaché à l'image).

### Choix

- **Le tag de l'image est le SHA du commit, jamais `latest`.** Le déploiement se fait **par digest**, et la règle R5 refuse toute image qui n'est pas `ghcr.io/…@sha256:…`.
- **Signature et attestation SBOM avec Cosign**, sans clé, sur `main` uniquement.
- **Juste avant l'apply**, le job de déploiement vérifie la signature avec `--certificate-github-workflow-sha` : l'image doit venir de **ce** workflow, sur **ce** commit.
- **Tout est figé** : versions des dépendances, image de base par digest, actions par SHA. Le SBOM reflète donc exactement ce qui a été construit.
- **Chaque run affiche dans son résumé** l'image, le commit et le pipeline. Le contrôle quotidien vérifie que l'image en prod est bien celle déployée par Terraform.

### Options écartées et pourquoi

- **Tag seul** : on ne peut pas prouver que l'image derrière le tag est celle qui a été testée.
- **Signature avec une clé** : il faudrait stocker et protéger une clé privée, ce qui contredit E2. Le mode sans clé lie la signature à l'identité du workflow.
- **`requirements.txt` comme inventaire** : il ne couvre ni le système de l'image de base ni les dépendances transitives.

### Risque accepté

- **Dépendance à Sigstore** (Fulcio, Rekor) : s'il est indisponible, on ne peut ni signer ni vérifier, donc ni déployer. Nous préférons bloquer que déployer une image non prouvée.
- **La provenance ne prouve pas que le code est sain** : elle prouve d'où il vient. La qualité du code repose sur la relecture et les tests (décision 1).
- **Le SBOM liste ce que l'outil sait détecter** dans l'image, pas forcément tout.

### Trace (commit ou run)

- Image signée et SBOM attesté : commit `2b258a9`, premier run signé `ci #2` (48037585714).
- Vérification avant déploiement et règle R5 : commit `88d4f08`.
- Résumé « image, commit, pipeline » en production : `ci #18` (run 48080784822).
- Image en prod égale à l'image déployée : `exploitation #4` (48129760304).

## 4. Choix de la plateforme : GitHub Actions, GHCR et Azure Container Apps (libre)

### Contexte

La plateforme est libre, mais le choix doit être justifié. Il faut un endroit pour le code et le pipeline, un registre d'images, un hébergement pour l'API et un stockage pour les documents. Le coût doit rester faible, et le formateur fournit un abonnement Azure avec des identités préparées (`AZURE.md`).

### Options étudiées

- **CI/CD** : (a) GitHub Actions ; (b) GitLab CI ; (c) Azure DevOps.
- **Registre** : (a) GitHub Container Registry (GHCR) ; (b) Azure Container Registry.
- **Hébergement** : (a) Azure Container Apps ; (b) une VM ; (c) Kubernetes (AKS) ; (d) un hébergeur PaaS hors Azure.

### Choix

- **GitHub Actions et GHCR**, au même endroit que le code : identité OIDC native, rulesets, environnements avec approbation, Dependabot.
- **Azure Container Apps** dans l'environnement partagé, **mis à l'échelle à 0** au repos. Stockage Blob privé. Alerte Azure Monitor.
- **Terraform** avec l'état dans un stockage Azure, accédé par l'identité (pas de clé).

### Options écartées et pourquoi

- **GitLab CI, Azure DevOps** : rien de plus pour nos exigences, et on perdrait l'intégration avec le dépôt (PR, rulesets, environnements) et Dependabot.
- **Azure Container Registry** : payant, et une autre identité à gérer. GHCR est lié au dépôt et accepte les signatures Cosign.
- **VM** : il faudrait patcher l'OS nous-mêmes, ouvrir des accès (SSH), et payer en permanence. C'est plus de surface d'attaque, à l'opposé de E4.
- **AKS** : trop lourd et trop cher pour une API, interdit par les contraintes de coût.
- **PaaS hors Azure** : on perdrait les identités managées et l'abonnement fourni.

### Risque accepté

- **Dépendance à deux fournisseurs** (GitHub et Microsoft) : une panne de l'un bloque les livraisons.
- **Démarrage à froid** : la mise à l'échelle à 0 fait attendre le premier appel quelques secondes. C'est acceptable pour l'usage (des dépôts de documents, pas du temps réel).
- **Environnement Container Apps partagé** avec d'autres groupes : on ne contrôle pas ses réglages réseau.

### Trace (commit ou run)

- Accès Azure : commit `7a4b9c1`.
- Infrastructure Terraform (Container Apps, stockage, alerte) : commit `88d4f08`.
- Premier déploiement : run 48042815922.

## 5. Détecter une attaque et prévenir une personne (E6) (libre)

### Contexte

Les attaques les plus probables sur ce service sont : essayer des jetons d'agent (réponses 401), deviner des liens de dépôt ou des identifiants de dossiers (404). L'API journalise déjà ces refus (événement `acces_dossier_refuse`). Il faut que quelqu'un soit **réellement** prévenu, pas seulement que l'information existe quelque part.

### Options étudiées

- **Détection** : (a) une alerte sur la **métrique** de requêtes de Container Apps, filtrée sur les réponses 4xx ; (b) envoyer les journaux dans Log Analytics et écrire une requête ; (c) un SIEM (Microsoft Sentinel).
- **Notification** : (a) un email via un groupe d'action Azure ; (b) une issue GitHub ; (c) une messagerie d'équipe (Teams, Slack).
- **Preuve** : (a) attendre une vraie attaque ; (b) un workflow qui **simule** un balayage à la demande.

### Choix

- **Alerte sur métrique** : plus de 20 réponses 4xx en 5 minutes sur `projet-g6-coffre`, gravité 1, avec un email au groupe d'action `ag-projet-g6-astreinte`.
- **Un workflow `simulation-attaque`** : 40 faux jetons et 40 faux liens de dépôt, pour tester la chaîne de bout en bout.
- **L'adresse d'alerte passe par une variable** (`ALERTE_EMAIL`) et une adresse dédiée `luka.gomez+alerte@efrei.net`, vérifiée.

### Options écartées et pourquoi

- **Log Analytics et Sentinel** : ingestion payante, et un espace de travail à créer, hors budget. La métrique suffit à repérer un balayage.
- **Une issue GitHub comme seul canal** : il faudrait qu'un workflow interroge Azure régulièrement, ce qui ajoute du délai et des minutes. Ce serait un second canal possible.
- **Attendre une vraie attaque** : on ne saurait pas si l'alerte marche. **C'est la simulation qui nous a montré qu'elle ne marchait pas** : Azure n'envoie qu'aux adresses vérifiées, et le code de vérification avait expiré. Les simulations #1 et #2 n'ont prévenu personne.

### Risque accepté

- **Une attaque lente** (moins de 20 essais par 5 minutes) ou **avec un vrai jeton volé** (réponses 200) n'est pas détectée par cette alerte.
- **Une seule personne** reçoit l'email. En réel, il faudrait une rotation d'astreinte.
- **Faux positifs** : un client mal configuré qui envoie beaucoup de requêtes refusées déclencherait l'alerte. C'est acceptable, l'alerte se résout seule quand le pic retombe.

### Trace (commit ou run)

- Alerte et simulation : commits `88d4f08` et `c92bfb6`.
- Défaut trouvé : `simulation-attaque #1` (run 48078439639) et `#2` (48082975883), sans email reçu ; tentative avec la PR #11 (commit `06fa73d`).
- Corrigé : changement de `ALERTE_EMAIL` puis redéploiement (`ci #18`, deuxième tentative), adresse vérifiée.
- Preuve : `simulation-attaque #3` (run 48123342771), alerte « Fired » à 17:55 UTC, capture dans `docs/projet/` (commit `c12e185`).
