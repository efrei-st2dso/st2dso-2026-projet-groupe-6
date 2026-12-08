# Projet ST2DSO – coffre de documents Portelune (groupe 6)

Portelune veut un coffre en ligne : un **agent** crée un dossier pour un **candidat**, le candidat dépose ses pièces par un lien, l'agent les consulte puis décide (retenu / non retenu). Les documents sont supprimés 30 jours après la décision.

Ce qui est évalué, ce n'est pas l'application, c'est **la chaîne DevSecOps** autour : quels contrôles, à quelle étape, bloquants ou non, et pourquoi.

- Énoncé : [`enonces/Projet - Chaîne DevSecOps.pdf`](enonces/)
- Livrables : [`docs/projet/`](docs/projet/) — à rendre **avant 9 h 10 le jeudi 10/12**

## Le dépôt en un coup d'œil

| Dossier / fichier | Ce qu'il contient |
|---|---|
| `app/` | L'API du coffre (Python, FastAPI), ses tests (`app/tests/`) et son `Dockerfile` |
| `infra/` | L'infrastructure Azure en Terraform : stockage des documents, application, identité, alerte |
| `policy/` | Règles Rego R1 à R5 : ce qu'on refuse de déployer (HTTP, stockage public, clé partagée…) et leurs tests |
| `.github/workflows/ci.yml` | Le pipeline : contrôles sur chaque PR, puis publication signée et déploiement depuis `main` |
| `.github/workflows/exploitation.yml` | Contrôles quotidiens de la production (E1, E4, E5) — ouvrent une issue si quelque chose ne va pas |
| `.github/workflows/simulation-attaque.yml` | Lancé à la main : simule un balayage de l'API pour vérifier que l'alerte E6 part |
| `.github/dependabot.yml` | Mises à jour automatiques des dépendances (Python, image Docker, actions) |
| `docs/projet/` | Les livrables : `menaces.md`, `chaine.md`, `decisions.md`, preuves, présentation |
| `AZURE.md` | Les règles du formateur pour Azure (identités, noms, groupe de ressources) |

## Comment une modification arrive en production

1. On crée une **branche** et on ouvre une **pull request** vers `main` (impossible de pousser directement sur `main`).
2. Le pipeline `ci` tourne sur la PR : recherche de secrets, tests, construction et scan de l'image, plan Terraform contrôlé par les règles. S'il est rouge, on ne fusionne pas.
3. **Un autre membre** relit et approuve la PR (on ne peut pas approuver la sienne).
4. Après la fusion, `ci` publie l'image, la **signe**, puis le job de déploiement **attend l'accord d'une autre personne** dans l'environnement `production`.
5. Une fois approuvé, le déploiement vérifie la signature, applique le plan Terraform et teste `/health`.

Une PR qui ne touche que la documentation (`docs/`, fichiers `.md`, `enonces/`) passe les contrôles de PR mais **ne redéploie pas** la production après la fusion.

## Les exigences et où les trouver

| Exigence | En deux mots | Où c'est fait |
|---|---|---|
| E1 | Personne ne met seul en prod | Règles de la branche `main` + environnement `production` (réglages GitHub), vérifiés chaque jour par `exploitation` |
| E2 | Aucun secret de prod connu d'un dev | Connexion à Azure par OIDC (pas de mot de passe), identité propre à l'application, Gitleaks dans `ci` |
| E3 | Savoir ce qui tourne en prod | Image signée + SBOM attesté (Cosign), déploiement par digest — voir le résumé de chaque run `ci` |
| E4 | Faille critique corrigée en < 72 h | Trivy dans `ci`, Dependabot quotidien, scan de l'image en prod par `exploitation` |
| E5 | Pas de config dangereuse, dérive repérée | Règles `policy/` sur le plan (bloquant) + contrôle de dérive dans `exploitation` |
| E6 | Attaque détectée, quelqu'un prévenu | Alerte Azure sur un pic d'erreurs 4xx → email à l'astreinte ; testée par `simulation-attaque` |

Le détail et les justifications sont dans `docs/projet/chaine.md` et `docs/projet/decisions.md`.
