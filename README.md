# DocPME

Logiciel de bureau qui répond aux questions des salariés d'une PME à partir des documents internes de
l'entreprise, en citant toujours ses sources. Tout reste sur l'ordinateur : documents, index et historique.

- **Vérifiable** : chaque réponse cite ses passages ; un clic montre le passage surligné dans le document.
- **Honnête** : si l'information n'est pas dans les documents, DocPME le dit au lieu d'inventer.
- **Privé** : rien n'est envoyé ailleurs, sauf les passages utiles au service d'IA choisi (européen ou local),
  et aucun en mode recherche.

## Fonctionnalités

- **Dossiers synchronisés** : suivez un dossier de l'ordinateur (ou un dossier partagé monté) ; les fichiers
  ajoutés, modifiés ou supprimés sont pris en compte automatiquement.
- **Import ponctuel** : boîte de dialogue ou glisser-déposer ; une copie chiffrée est gardée.
- **Questions en français** avec réponse en flux, citations `[n]` cliquables et refus sans source.
- **Filtre de sources** : limiter une question à des dossiers ou documents précis.
- **Aperçu intégré** : page PDF avec le passage cité surligné, texte des autres formats.
- **Recherche plein texte** instantanée, sans IA, avec mots surlignés.
- **Historique** : conversations épinglées, renommées, filtrées ; questions de suivi.
- **Export** d'une conversation en PDF ou Markdown, copie d'une réponse avec ses sources.
- **Statistiques** : questions, taux de réponse, avis, questions sans réponse, documents les plus cités, export CSV.
- **Confort** : palette de commandes `⌘K`, raccourcis, thème clair / sombre / système, menu natif,
  fenêtre mémorisée.

Formats pris en charge : PDF (texte), DOCX, XLSX, TXT, Markdown — 50 Mo maximum par fichier.

### Raccourcis

| Raccourci | Action |
|---|---|
| `⌘K` | Aller à… (question, document, conversation, action) |
| `⌘N` | Nouvelle question |
| `⌘F` | Recherche dans les documents |
| `⌘D` | Documents |
| `⌘,` | Réglages |

Sous Windows et Linux, remplacez `⌘` par `Ctrl`.

## Intelligence artificielle

Dans **Réglages**, choisissez :

- **Aucun — mode recherche** : DocPME affiche les passages pertinents, rien ne sort de l'ordinateur.
- **Mistral AI** (France) ou **Scaleway** (Paris) : clé API à coller, stockée chiffrée.
- **Ollama** : modèle exécuté sur l'ordinateur (`ollama pull mistral-small3.2` et `ollama pull bge-m3`).
- **Autre service compatible OpenAI**.

Le bouton **Tester la connexion** vérifie la clé et les modèles. Le modèle d'embeddings (facultatif) ajoute
la recherche par le sens à la recherche par mots-clés ; le changer relance l'indexation.

## Installer et construire

Prérequis : Python 3.12 et Node 20 (ou `uv`).

```bash
./desktop/build.sh            # macOS → dist/DocPME.app, Linux → dist/DocPME/
```

Sous Windows : `powershell desktop\build.ps1` → `dist\DocPME\DocPME.exe`. Chaque système se construit sur
lui-même. L'application n'est pas signée : au premier lancement sur macOS, faites clic droit → Ouvrir.

Les données sont dans :

| Système | Dossier |
|---|---|
| macOS | `~/Library/Application Support/DocPME` |
| Windows | `%APPDATA%\DocPME` |
| Linux | `~/.local/share/DocPME` |

Réglages → À propos → **Afficher le dossier des données** l'ouvre directement. Pour sauvegarder DocPME,
copiez ce dossier (il contient la clé de chiffrement des copies importées).

## Développer

```bash
cd backend && python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cd ../frontend && npm install && npm run build      # interface compilée dans backend/static
cd .. && backend/.venv/bin/python desktop/docpme_desktop.py
```

Tests : `cd backend && .venv/bin/python -m pytest`.

Pour travailler l'interface dans un navigateur : lancez le serveur avec un jeton fixe, ouvrez
`http://127.0.0.1:8000/api/open?token=dev`, et `npm run dev` dans `frontend/` pour le rechargement à chaud.

```bash
cd backend && DOCPME_DESKTOP_TOKEN=dev DOCPME_DATA_DIR=./data .venv/bin/uvicorn app.main:app --host 127.0.0.1
```

Jeu de test de qualité (colonnes `question;attendu`, mots-clés séparés par `|` ou `REFUS`) :

```bash
cd backend && DOCPME_DATA_DIR=~/Library/Application\ Support/DocPME .venv/bin/python -m app.cli eval jeu-de-test.csv
```

## Architecture

```
desktop/docpme_desktop.py   lanceur : serveur local + fenêtre native (pywebview), menu, boîtes de dialogue
backend/app
├── main.py                 application FastAPI, protections (hôte local, en-tête anti-CSRF)
├── sync.py                 synchronisation des dossiers suivis
├── storage.py              lecture des documents (copie chiffrée ou fichier d'origine)
├── ingest/                 extraction (PyMuPDF, python-docx, openpyxl), découpage, indexation en tâche de fond
├── search.py               recherche hybride BM25 + vecteurs, fusion RRF, surlignage
├── rag.py                  reformulation, recherche, génération sourcée, refus
├── export.py               export PDF / Markdown
└── routers/                documents, dossiers, recherche, aperçu, conversations, statistiques, réglages
frontend/src                React + Tailwind
```

Sécurité : le serveur n'écoute que sur `127.0.0.1`, sur un port aléatoire ; la fenêtre s'ouvre avec un jeton
généré à chaque lancement ; toute requête adressée à un autre nom d'hôte est refusée ; les copies importées et
la clé API sont chiffrées.
