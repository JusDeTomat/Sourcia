# DocPME

Assistant documentaire pour PME : les salariés posent leurs questions en français et obtiennent une réponse
tirée **uniquement** des documents internes de l'entreprise, avec la source de chaque information
(document, page, extrait, lien d'ouverture). Si l'information n'est pas dans les documents, l'assistant le dit.

- **Données en Europe** : hébergement UE, modèle de langage européen ou local, rien n'est utilisé pour entraîner un modèle.
- **Vérifiable** : chaque réponse cite ses passages ; un clic ouvre le document à la bonne page.
- **Simple** : une interface épurée, utilisable sans formation, sur ordinateur et mobile.

## Fonctionnalités (MVP)

| | Fonction | |
|---|---|---|
| F01 | Connexion e-mail + mot de passe (Argon2), double authentification TOTP, réinitialisation | ✅ |
| F02 | Rôles administrateur / utilisateur | ✅ |
| F03 | Import par glisser-déposer de fichiers et dossiers (PDF, DOCX, XLSX, TXT, MD), 50 Mo max | ✅ |
| F04 | Extraction, découpage en passages, indexation automatique ; statut visible | ✅ |
| F05 | Remplacement / suppression, index mis à jour immédiatement | ✅ |
| F06 | Questions avec réponse affichée en flux | ✅ |
| F07 | Citations : document, page ou feuille, extrait, lien d'ouverture | ✅ |
| F08 | Refus de répondre sans source pertinente | ✅ |
| F09 | Historique des conversations, questions de suivi | ✅ |
| F10 | Notation utile / pas utile + commentaire | ✅ |
| F11 | Tableau de bord : questions, taux de réponse, satisfaction, utilisateurs actifs, questions sans réponse, documents cités | ✅ |
| F12 | Mention visible « réponses générées par une IA » | ✅ |
| F13 | Export CSV des questions et des questions sans réponse | ✅ |

## Logiciel de bureau

DocPME existe aussi en **logiciel à installer** (macOS, Windows, Linux) : une fenêtre native, sans
navigateur ni serveur à administrer. Tout reste sur l'ordinateur — documents, index et historique — dans :

| Système | Dossier des données |
|---|---|
| macOS | `~/Library/Application Support/DocPME` |
| Windows | `%APPDATA%\DocPME` |
| Linux | `~/.local/share/DocPME` |

Différences avec la version web : pas de compte ni de mot de passe (un seul utilisateur, l'ordinateur
fait foi), import par les boîtes de dialogue du système, documents ouverts dans Aperçu, Word ou Excel,
et page **Réglages** pour choisir le service d'IA (Mistral, Scaleway, Ollama en local…) sans fichier de
configuration. La clé API y est stockée chiffrée.

Lancer depuis les sources :

```bash
backend/.venv/bin/pip install pywebview
backend/.venv/bin/python desktop/docpme_desktop.py
```

Construire l'application à distribuer (Python 3.12 et Node requis) :

```bash
./desktop/build.sh          # macOS → dist/DocPME.app, Linux → dist/DocPME/
```

Sous Windows : `powershell desktop\build.ps1` → `dist\DocPME\DocPME.exe`. Chaque système se construit
sur lui-même. L'application n'est pas signée : au premier lancement sur macOS, faites clic droit → Ouvrir.

Sécurité : le serveur interne n'écoute que sur `127.0.0.1`, sur un port tiré au hasard ; la fenêtre
s'authentifie par un jeton généré à chaque lancement, et toute requête adressée à un autre nom d'hôte
est refusée.

## Démarrage en local (version web)

Prérequis : Python 3.12, Node 20+.

```bash
cd backend
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cd ../frontend && npm install && npm run build      # compile l'interface dans backend/static
cd ../backend && .venv/bin/uvicorn app.main:app --port 8000
```

Ouvrez http://localhost:8000 : le premier écran crée le compte administrateur. Les données (base SQLite,
fichiers chiffrés, clés) sont dans `backend/data/`.

Pour développer l'interface avec rechargement à chaud : `npm run dev` dans `frontend/` (http://localhost:5173,
les appels `/api` sont redirigés vers le port 8000).

Sans configuration, DocPME fonctionne en **mode recherche** : il affiche les passages les plus pertinents,
sans IA générative. Pour activer les réponses rédigées, configurez un modèle de langage (ci-dessous) dans
`backend/.env`.

## Modèle de langage

DocPME parle à toute API compatible OpenAI. Exemples dans [.env.example](.env.example) :

- **Mistral AI** (France) : `DOCPME_LLM_BASE_URL=https://api.mistral.ai/v1`, `DOCPME_EMBEDDING_MODEL=mistral-embed`
- **Scaleway** ou **OVHcloud AI Endpoints** (hébergement français)
- **Ollama / vLLM** en local : aucune donnée ne quitte le serveur

`DOCPME_EMBEDDING_MODEL` active la recherche sémantique en plus de la recherche par mots-clés. Après un
changement de modèle d'embeddings, réindexez : `python -m app.cli reindex`.

## Déploiement chez un client

Une instance par client, sur un VPS européen (OVHcloud, Scaleway…) avec Docker :

```bash
cp .env.example .env      # renseigner domaine, mot de passe PostgreSQL, clés, LLM
docker compose up -d
```

Le `docker-compose.yml` lance l'application, PostgreSQL, Caddy (HTTPS automatique) et une sauvegarde
quotidienne (base + fichiers) conservée 30 jours dans `./backups`. **Conservez `DOCPME_ENCRYPTION_KEY` en lieu
sûr** : sans elle, les fichiers sauvegardés sont illisibles.

## Qualité des réponses

Le jeu de test (50 questions par client) se rejoue en ligne de commande :

```bash
cd backend
.venv/bin/python -m app.cli ask "Quelle est la procédure de retour ?"
.venv/bin/python -m app.cli eval jeu-de-test.csv
```

`jeu-de-test.csv` (séparateur `;`) contient les colonnes `question` et `attendu` : des mots-clés séparés
par `|` qui doivent figurer dans la réponse, ou `REFUS` si l'assistant doit répondre qu'il n'a pas trouvé.

Tests automatisés : `cd backend && .venv/bin/python -m pytest`.

## Architecture

```
backend/app
├── main.py            application FastAPI, protection CSRF, en-têtes de sécurité
├── security.py        Argon2, sessions (cookie httpOnly), chiffrement des fichiers, journal d'accès
├── ingest/            extraction (PyMuPDF, python-docx, openpyxl), découpage, tâche d'indexation
├── search.py          recherche hybride : BM25 + similarité vectorielle, fusion RRF, reclassement
├── rag.py             reformulation des questions de suivi, recherche, génération sourcée, refus
├── llm.py             client pour API compatible OpenAI (flux, embeddings)
└── routers/           auth, users, documents, chat, stats, settings, desktop
frontend/src           React + Tailwind (partagé par la version web et le logiciel)
desktop/               lanceur du logiciel (pywebview) et empaquetage (PyInstaller)
```

Choix pour le MVP, à revoir si le volume l'exige :

- **Index de recherche en mémoire** (reconstruit au démarrage depuis la base) plutôt que pgvector : avec une
  instance par client et 5 000 documents maximum, c'est rapide et la base reste un simple PostgreSQL.
- **Tâche d'indexation dans un fil d'exécution** dont l'état est stocké en base, plutôt que Celery + Redis :
  un service de moins à installer et superviser. L'application tourne donc en un seul processus.
- **Reclassement léger** (couverture des termes de la question, diversité des sources) plutôt qu'un modèle
  de reranking : à ajouter si le jeu de test le justifie.

## Sécurité et RGPD

- Fichiers chiffrés au repos (Fernet/AES), TLS en transit via Caddy, cookies `httpOnly` + `SameSite`.
- Mots de passe hachés avec Argon2, limitation des tentatives de connexion, MFA disponible pour tous.
- Journal des accès (connexions, imports, ouvertures de documents) dans la table `audit_logs`.
- Les conversations ne sont visibles que par leur auteur.
- Aucune ressource externe chargée par l'interface (pas de police ni de script tiers).
- Suppression complète après résiliation : `docker compose down -v` puis suppression des sauvegardes.
