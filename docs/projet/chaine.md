# Chaîne DevSecOps

## Architecture de l'infrastructure en production

![Architecture de l'infrastructure en production](architecture.svg)

En résumé :

- Les **agents** et les **candidats** passent uniquement par l'API, en HTTPS.
- L'**API** lit et écrit les documents avec **sa propre identité Azure** : aucune clé ni mot de passe.
- Le **stockage** est privé et chiffré. Les clés partagées sont désactivées. Les documents décidés sont supprimés automatiquement après 30 jours.
- Une **alerte** prévient l'astreinte par email en cas de pic d'erreurs (balayage, force brute).
- Le **pipeline** se connecte à Azure par OIDC, avec deux identités : `PLAN` (lecture, pour les PR) et `DEPLOY` (écriture, seulement pour le job `production`).

## Chaîne, du commit à l'exploitation

![Chaîne du commit à l'exploitation](chaine.svg)

Durées mesurées : environ **1 minute** pour les contrôles d'une PR, environ **3 minutes** pour publier et déployer (hors attente de l'approbation), moins d'**1 minute** pour les contrôles quotidiens. Une modification qui ne touche que la documentation ne relance ni construction ni déploiement après la fusion.

### Contrôles

| Contrôle | Étape | Ce qu'il détecte | Bloque, alerte ou périodique | Pourquoi |
|---|---|---|---|---|
| Gitleaks | 2. Contrôles de la PR | Un secret dans le code ou l'historique du commit | Bloque | Un secret publié est compromis, même effacé ensuite (E2) |
| Tests de l'API (12 tests) | 2. Contrôles de la PR | Une régression, en particulier un agent qui lit le dossier d'un autre | Bloque | C'est notre menace n°1 (M1 dans `menaces.md`) |
| Trivy sur l'image | 2. Contrôles de la PR | Une faille **critique qui a un correctif** | Bloque | On ne bloque que ce qu'on peut corriger (E4). Le reste est dans le rapport |
| Démarrage de l'image | 2. Contrôles de la PR | Une image qui tourne en root ou ne répond pas sur `/health` | Bloque | Inutile de publier une image cassée ou trop privilégiée |
| SBOM | 2. Contrôles de la PR | La liste des dépendances de l'image | Rapport | Sert de preuve (E3), rien à bloquer |
| Checkov et Trivy (infra) | 2. Contrôles de la PR | Les mauvaises pratiques connues sur Terraform | Rapport | Ils signalent des choix qu'on accepte (voir Résultats) |
| Règles Rego R1 à R5 | 2. Contrôles de la PR et 6. Déployer | API en HTTP, stockage non chiffré, accès public, clé partagée, image sans digest | Bloque | Ce sont **nos** règles : ce qu'on refuse vraiment (E5) |
| Relecture | 3. Relecture | Du code que personne d'autre n'a lu | Bloque | Personne ne livre seul (E1) |
| Signature et SBOM attesté | 4. Publier | Rien : produit la preuve | — | Permet de vérifier l'origine au déploiement (E3) |
| Approbation | 5. Approbation prod | Un déploiement non voulu | Bloque | Un second « oui » juste avant la prod (E1) |
| Vérification de la signature | 6. Déployer | Une image qui ne vient pas de notre pipeline, sur ce commit | Bloque | On ne déploie que ce qu'on a construit et testé (E3) |
| Test `/health` | 6. Déployer | Un déploiement qui casse le service | Bloque (job en échec) | On le voit tout de suite |
| Scan de l'image en prod | 7a. Chaque jour | Une faille critique publiée **après** le déploiement | Périodique, ouvre une issue | Le scan de la PR ne voit pas les failles futures (E4) |
| Contrôle de dérive | 7a. Chaque jour | Une modification faite à la main dans Azure | Périodique, ouvre une issue | Repérer ce qui n'est pas passé par le pipeline (E5) |
| Protections du dépôt | 7a. Chaque jour | Une règle de PR ou d'approbation retirée | Périodique, ouvre une issue | Les admins pourraient les modifier (E1) |
| Dependabot | 7c. Chaque jour | Une dépendance, l'image de base ou une action obsolète | Périodique, ouvre une PR | Pour corriger vite une faille (E4) |
| Alerte 4xx | 7b. En continu | Plus de 20 refus en 5 minutes (balayage, force brute) | Alerte, email à l'astreinte | Une personne est prévenue (E6) |

### Résultats

| Résultat | Contrôle | Corrigé ou accepté | Justification | Lien |
|---|---|---|---|---|
| Le premier plan échouait : aucune image encore déployée | Plan de la PR | Corrigé | Le plan utilise une image vide de référence tant que rien n'est déployé | PR #5 : run rouge 48040544488, commit `932e8b7`, run vert 48041537772 |
| Un PDF de test committé par erreur | Relecture | Corrigé | Retiré du dépôt ; aucun vrai document personnel ne doit y être | Commit `3cc5129` (PR #8) |
| Fausse alerte de dérive : l'identité de lecture ne peut pas lire les secrets | Contrôle de dérive | Corrigé | La dérive est vérifiée en lisant Azure directement, sans lire les secrets | `exploitation #1` (48049923459), issue #7, commit `86e4a3f` |
| Fausse alerte de dérive : Azure renvoie `30.0` au lieu de `30` | Contrôle de dérive | Corrigé | Comparaison en nombre | `exploitation #2` (48076605631), issue #9, commit `d92c5f8` |
| L'alerte ne prévenait personne : adresse email non vérifiée | Simulation d'attaque | Corrigé | Nouvelle adresse vérifiée ; l'alerte arrive en environ 3 minutes | `simulation-attaque #1` et `#2` sans email, puis `#3` (48123342771), [capture](1796752565981_image.png) |
| Déploiements lancés pour un simple changement de doc | Approbation prod | Corrigé | Déploiements refusés, puis le pipeline ignore la doc seule | `ci #22` refusé (48127437558), commit `a291636` |
| Stockage accessible depuis Internet, sans point de terminaison privé (Checkov `CKV_AZURE_59`, `CKV2_AZURE_33`, Trivy `AZU-0012`) | Checkov / Trivy infra | Accepté | L'environnement Container Apps est partagé, sans réseau privé à nous. L'accès exige une identité Azure : pas de clé, pas d'accès anonyme | Rapports du job « Infra » de la PR #5 (48041537772) |
| Pas de suppression douce (`CKV2_AZURE_38`) | Checkov | Accepté | Elle garderait les documents **après** les 30 jours, contraire à l'exigence de suppression | Idem |
| Pas de clé de chiffrement gérée par nous (`CKV2_AZURE_1`) | Checkov | Accepté | Chiffrement Azure plus double chiffrement activé ; une clé à nous demanderait un coffre de clés à gérer | Idem |
| Réplication locale seulement (`CKV_AZURE_206`) | Checkov | Accepté | Documents temporaires (30 jours) ; la réplication géographique coûte plus cher | Idem |
| Pas de journaux du stockage (`CKV_AZURE_33`, `CKV2_AZURE_21`) | Checkov | Accepté | Les journaux demandent Log Analytics (payant) ; l'alerte 4xx couvre la détection (décision 5) | Idem |
| 3 mises à jour majeures d'actions GitHub en attente | Dependabot | Accepté pour l'instant | Pas de faille de sécurité ; une version majeure peut casser la publication. Revue prévue après la soutenance. Une faille critique serait traitée sous 72 h | PR #2, #3 et #4 |
| Aucune faille critique corrigeable dans l'image en production | Trivy, scan quotidien | — | Les failles moins graves ou sans correctif restent dans le rapport | `exploitation #4` (48129760304) |
