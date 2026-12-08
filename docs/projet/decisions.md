# Décisions

Les runs cités sont dans l'onglet **Actions** du dépôt, les commits dans l'historique de `main`.

## 1. Ce qui bloque la mise en production (E1, E4)

### Contexte

Quatre développeurs, dont un d'une ESN, livrent plusieurs fois par semaine. Personne ne doit pouvoir mettre seul du code en production (E1). Une faille critique doit être corrigée en moins de 72 h, même le week-end (E4). Si un contrôle bloque trop souvent pour rien, l'équipe finit par le désactiver.

### Options étudiées

- **Qui valide ?** Une relecture de PR seule, ou une relecture **plus** une approbation du déploiement, ou un déploiement à la main par un « ops ».
- **Quelles failles bloquent ?** Toutes les HIGH et CRITICAL, ou seulement les CRITICAL qui ont un correctif, ou aucune.
- **Les scanners d'infra (Checkov, Trivy) bloquent-ils ?** Oui, ou non (rapport seulement), avec nos propres règles Rego qui, elles, bloquent.

### Choix

- **Deux personnes différentes doivent dire oui** :
  1. un autre membre relit et approuve la PR (règle sur `main`, sans exception) ;
  2. une autre personne que celle qui a lancé le pipeline approuve le déploiement (environnement `production`).
- **Ce qui bloque** : un secret dans le code, un test raté, une faille critique qui a un correctif, une règle Rego non respectée.
- **Ce qui ne bloque pas** : les rapports complets (Trivy, SBOM, Checkov). On les lit, ils ne bloquent pas.
- **Pour les 72 h** : Dependabot propose les mises à jour chaque jour, et l'image en production est scannée chaque jour (une issue s'ouvre si une faille critique apparaît).

### Options écartées et pourquoi

- **Relecture seule** : celui qui fusionne déclenche aussi le déploiement. Un second « oui » juste avant la prod est plus sûr.
- **Déploiement à la main** : interdit par l'énoncé, et l'« ops » aurait un accès permanent à la prod.
- **Bloquer les HIGH** : trop de bruit, l'équipe contournerait le contrôle.
- **Bloquer les failles sans correctif** : on ne pourrait plus rien livrer, sans pouvoir corriger.
- **Checkov et Trivy bloquants** : ils signalent des choses qu'on accepte volontairement (voir `chaine.md`). Nos règles Rego disent exactement ce qu'on refuse.

### Risque accepté

- **Le week-end**, il faut deux personnes disponibles pour corriger et approuver en 72 h.
- **Le scan est quotidien** : une nouvelle faille peut rester jusqu'à 24 h sans être vue.
- **En classe, tout le monde est admin du dépôt** et pourrait changer les règles. En vrai, le développeur ESN aurait seulement le droit d'écrire. Un contrôle quotidien vérifie que les règles sont toujours là.

### Trace (commit ou run)

- Déploiement protégé par l'environnement `production` : commit `88d4f08`.
- Contrôles quotidiens : commit `c92bfb6`, run `exploitation #4` (48129760304).
- Deux personnes : `ci #18` (run 48080784822), PR fusionnée par Mitseww, déploiement approuvé par Ferout.
- Déploiement inutile refusé : `ci #22` (run 48127437558).
- Plan bloqué par les règles puis corrigé : PR #5 (runs 48040544488 puis 48041537772).

## 2. Accès du pipeline à Azure et secrets (E2)

### Contexte

Le pipeline doit lire Azure sur les PR et le modifier au déploiement. L'application doit lire et écrire les documents. Aucun secret de production ne doit être dans le dépôt ou connu d'un développeur (E2). La fuite d'origine venait d'une boîte mail piratée : un secret qui circule finit par fuir.

### Options étudiées

- **Le pipeline se connecte à Azure** avec un mot de passe stocké dans GitHub, ou avec OIDC (pas de mot de passe du tout).
- **Une seule identité Azure pour tout**, ou une en lecture pour les PR et une autre pour déployer.
- **L'application accède au stockage** avec une clé, ou avec sa propre identité Azure.
- **Les agents se connectent** avec le SSO de l'entreprise, ou avec un jeton dont on ne garde que l'empreinte (hash).

### Choix

- **OIDC, deux identités** : `PLAN` (lecture seule) pour les PR, `DEPLOY` (écriture) seulement pour le job `production`.
- **L'application utilise sa propre identité**, avec accès au seul conteneur des documents.
- **Les clés du stockage sont désactivées** : personne ne peut en obtenir une, même un admin.
- **Les jetons des agents ne sont jamais stockés**, seulement leur hash.
- **Gitleaks bloque** toute PR qui contient un secret.

### Options écartées et pourquoi

- **Mot de passe dans GitHub** : il dure des mois et peut fuiter. Avec OIDC, le jeton dure quelques minutes.
- **Une seule identité** : n'importe quelle PR, y compris celle de l'ESN, pourrait modifier la prod.
- **Clé de stockage** : c'est le genre de secret qu'on finit par copier quelque part.
- **SSO** : c'est la bonne solution, mais il faut l'annuaire de Portelune, qu'on n'a pas.

### Risque accepté

- **Les jetons des agents de démo** sont connus de celui qui les a créés. Acceptable avec des documents de test ; en vrai, on passerait au SSO.
- **Les identités Azure sont fournies par le formateur** : on dépend de leurs droits.

### Trace (commit ou run)

- Connexion OIDC : commit `7a4b9c1`.
- Identité de l'application, clés désactivées, règle R4 : commit `88d4f08`.
- Plan des PR sans lecture des secrets : commit `86e4a3f` (PR #8), après l'échec `exploitation #1` (run 48049923459).

## 3. Prouver ce qui tourne en production (E3)

### Contexte

Après un incident, Portelune doit pouvoir dire quel code, quelles dépendances et quel pipeline ont produit la version en production (E3). Un nom d'image comme `latest` peut être réutilisé, et une image peut être remplacée.

### Options étudiées

- **Désigner l'image** par son nom (tag) ou par son empreinte unique (digest `sha256:…`).
- **Prouver d'où elle vient** en faisant confiance au registre, ou en la **signant**.
- **Lister ses dépendances** avec `requirements.txt`, ou avec un **SBOM** (la liste complète, générée depuis l'image).

### Choix

- **On déploie par digest**, jamais par `latest`. La règle R5 refuse le reste.
- **L'image est signée** (Cosign, sans clé à garder) et son SBOM y est attaché.
- **Avant de déployer**, le pipeline vérifie que l'image vient bien de **notre** pipeline, sur **ce** commit.
- **Chaque déploiement affiche** l'image, le commit et le pipeline dans son résumé.

### Options écartées et pourquoi

- **Le nom seul** : rien ne prouve que l'image derrière est celle qu'on a testée.
- **Signer avec une clé** : il faudrait cacher cette clé, ce qui contredit E2.
- **`requirements.txt`** : il oublie le système de l'image et les dépendances des dépendances.

### Risque accepté

- **Si le service de signature (Sigstore) est en panne**, on ne peut plus déployer. On préfère ne pas déployer qu'envoyer une image non prouvée.
- **La signature prouve d'où vient le code, pas qu'il est sans bug** : ça, c'est le rôle de la relecture et des tests.

### Trace (commit ou run)

- Signature et SBOM : commit `2b258a9`, première image signée `ci #2` (run 48037585714).
- Vérification avant déploiement, règle R5 : commit `88d4f08`.
- Résumé image + commit + pipeline : `ci #18` (run 48080784822).

## 4. Choix de la plateforme : GitHub et Azure (libre)

### Contexte

La plateforme est libre mais doit être justifiée. Il faut un endroit pour le code et le pipeline, un registre d'images, un hébergement et un stockage. Le formateur fournit un abonnement Azure.

### Options étudiées

- **Pipeline** : GitHub Actions, GitLab CI ou Azure DevOps.
- **Registre d'images** : celui de GitHub (GHCR) ou celui d'Azure (ACR).
- **Hébergement** : Azure Container Apps, une machine virtuelle, ou Kubernetes (AKS).

### Choix

- **GitHub Actions et GHCR**, au même endroit que le code.
- **Azure Container Apps**, qui s'éteint quand personne ne l'utilise (0 instance).
- **Terraform** pour décrire toute l'infra dans le dépôt.

### Options écartées et pourquoi

- **GitLab, Azure DevOps** : rien de plus pour nous, et on perdrait les règles de PR, les environnements et Dependabot de GitHub.
- **ACR** : payant, et une identité de plus à gérer.
- **Machine virtuelle** : il faudrait la mettre à jour nous-mêmes et ouvrir un accès SSH. Plus de travail et plus de risques.
- **Kubernetes** : beaucoup trop lourd et cher pour une seule API.

### Risque accepté

- **Si GitHub ou Azure tombe**, on ne peut plus livrer.
- **Le premier appel est lent** (quelques secondes) quand l'application se réveille. Acceptable pour un dépôt de documents.

### Trace (commit ou run)

- Connexion à Azure : commit `7a4b9c1`.
- Infrastructure Terraform : commit `88d4f08`.
- Premier déploiement : run 48042815922.

## 5. Détecter une attaque et prévenir quelqu'un (E6) (libre)

### Contexte

Les attaques les plus probables : essayer des faux jetons d'agent, ou deviner des liens de dépôt. L'API répond alors par des refus (erreurs 401 ou 404). Il faut qu'une personne soit **vraiment** prévenue.

### Options étudiées

- **Détecter** avec une alerte sur le nombre d'erreurs, ou en analysant les journaux (Log Analytics, Sentinel).
- **Prévenir** par email, par une issue GitHub, ou par Teams/Slack.
- **Vérifier que ça marche** en attendant une vraie attaque, ou en la **simulant**.

### Choix

- **Une alerte Azure** : plus de 20 refus en 5 minutes → email à l'astreinte.
- **Un workflow `simulation-attaque`** qui envoie 80 requêtes refusées, pour tester l'alerte.

### Options écartées et pourquoi

- **Log Analytics, Sentinel** : payants et longs à mettre en place. Compter les refus suffit pour voir un balayage.
- **Issue GitHub seule** : il faudrait interroger Azure en boucle, ce qui est plus lent.
- **Attendre une vraie attaque** : on ne saurait jamais si l'alerte marche. **La simulation nous a justement montré qu'elle ne marchait pas au début** : Azure n'envoie qu'à une adresse vérifiée, et la vérification avait expiré. On a changé d'adresse, vérifié, et ça marche.

### Risque accepté

- **Une attaque lente**, ou faite **avec un vrai jeton volé**, ne déclenche pas l'alerte.
- **Une seule personne** reçoit l'email. En vrai, il faudrait un tour d'astreinte.

### Trace (commit ou run)

- Alerte et simulation : commits `88d4f08` et `c92bfb6`.
- Problème trouvé : `simulation-attaque #1` et `#2` (runs 48078439639 et 48082975883), aucun email reçu.
- Corrigé : nouvelle adresse puis redéploiement (`ci #18`, deuxième tentative).
- Preuve : `simulation-attaque #3` (run 48123342771), alerte reçue à 17:55 UTC, capture dans `docs/projet/` (commit `c12e185`).
